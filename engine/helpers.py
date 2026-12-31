"""The three programs that do the heavy work. Each keeps its model loaded, so nothing is loaded during a call."""

import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import tempfile
import threading
import time


class Pipe:
    """The Swift helper, driven over stdin and stdout. One command, one answer."""

    def __init__(self, program, job, model):
        self.lock = threading.Lock()
        self.p = subprocess.Popen([str(program), job, str(model)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self._read()

    def _read(self):
        while raw := self.p.stdout.readline():
            if raw.startswith(b"@@"):  # the libraries may print lines of their own
                d = json.loads(raw[2:])
                if "error" in d:
                    raise RuntimeError(d["error"])
                return d
        raise RuntimeError("The speech helper stopped")

    def ask(self, command, pcm=b""):
        with self.lock:
            self.p.stdin.write(command + len(pcm).to_bytes(4, "big") + pcm)
            self.p.stdin.flush()
            return self._read()

    def close(self):
        if self.p.poll() is None:
            self.p.terminate()
            self.p.wait(5)
        self.p.stdin.close()
        self.p.stdout.close()


class Ears(Pipe):
    """Streaming speech to text."""

    def __init__(self, program, model):
        super().__init__(program, "listen", model)
        for _ in range(8):  # the first pieces are slow otherwise
            self.chunk(bytes(5120))
        self.reset()

    def chunk(self, pcm):
        return self.ask(b"A", pcm)["text"]

    def finish(self):
        return self.ask(b"F")["text"]

    def reset(self):
        self.ask(b"R")


HOST = {"Host": "localhost"}  # llama-server refuses a socket path as a host name


class Local(http.client.HTTPConnection):
    """HTTP over a socket file."""

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.host)


def cut(connection):
    """Stops a request that is under way. llama-server frees the slot as soon as the reader is gone."""
    if connection and connection.sock:
        try:
            connection.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass


class Writer:
    """llama-server on a private socket file. Slot 0 is for live lines, slot 1 for notes."""

    def __init__(self, model, program=None):
        program = program or os.environ.get("LLAMA_SERVER") or shutil.which("llama-server")
        if not program:
            raise SystemExit("llama-server is missing. Run: brew install llama.cpp")
        # mkdtemp makes a folder only this user can open. It sits in /tmp because a socket path may be at most 104 characters.
        self.dir = tempfile.mkdtemp(prefix="rtc-", dir="/tmp")  # nosec B108 # noqa: S108
        self.path = self.dir + "/s.sock"
        self.slow = None  # a notes or warm-up request that a live line may cut off
        self.p = subprocess.Popen(
            [program, "-m", str(model), "--host", self.path, "--offline", "--no-webui", "--reasoning", "off"]
            # Two slots of 4,096 tokens. The store of old prompts is off: it can grow to gigabytes, and each slot keeps its own prompt.
            + ["-c", "8192", "-np", "2", "-b", "256", "-ub", "256", "--cache-ram", "0", "--log-verbosity", "1"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=(log := open(self.dir + "/log", "w+")),
        )
        self.log = log
        end = time.time() + 90
        while not self._up():
            if self.p.poll() is not None or time.time() > end:
                log.seek(0)
                why = log.read()[-300:]
                self.close()
                raise SystemExit("The language model could not be loaded. " + why)
            time.sleep(0.2)

    def _up(self):
        c = Local(self.path, timeout=5)
        try:
            c.request("GET", "/health", headers=HOST)
            return c.getresponse().status == 200
        except OSError:
            return False
        finally:
            c.close()

    def _ask(self, body, timeout, slow):
        c = Local(self.path, timeout=timeout)
        if slow:
            self.slow = c
        c.request("POST", "/v1/chat/completions", json.dumps(body), {**HOST, "Content-Type": "application/json"})
        return c

    def stream(self, messages, limit=40, temperature=0.6, slow=False):
        """Yields one spoken sentence, piece by piece."""
        body = dict(messages=messages, max_tokens=limit, temperature=temperature, stream=True, id_slot=0)
        c = self._ask(body, 30, slow)
        sent = ""
        try:
            for raw in c.getresponse():
                if not raw.startswith(b"data: ") or b"[DONE]" in raw:
                    continue
                choices = json.loads(raw[6:]).get("choices")
                piece = choices and choices[0].get("delta", {}).get("content")
                if not piece:
                    continue
                piece = re.sub(r'["\u2600-\u27bf\U0001f000-\U0001faff\ufe0f]', "", piece).replace("\u2019", "'")
                whole = sent + (piece if sent else piece.lstrip())
                stop = re.search(r"[.?!](?=\s)|\n", whole[22:])  # one sentence, or two tiny ones
                if stop:
                    whole = whole[: 22 + stop.end()].rstrip()
                yield whole[len(sent) :]
                sent = whole
                if stop:
                    break
        finally:
            if slow:
                self.slow = None
            c.close()

    def shaped(self, system, text, shape, limit):
        """An answer that must follow a JSON schema. Gives way to live lines."""
        body = dict(
            messages=[dict(role="system", content=system), dict(role="user", content=text)],
            max_tokens=limit,
            temperature=0.2,
            id_slot=1,
            response_format=dict(type="json_schema", json_schema=dict(name="out", schema=shape)),
        )
        c = self._ask(body, 60, True)
        try:
            return json.loads(json.loads(c.getresponse().read())["choices"][0]["message"]["content"])
        finally:
            self.slow = None
            c.close()

    def make_room(self):
        cut(self.slow)

    def close(self):
        if self.p.poll() is None:
            self.p.terminate()
            try:
                self.p.wait(20)
            except subprocess.TimeoutExpired:
                self.p.kill()
                self.p.wait()
        self.log.close()
        shutil.rmtree(self.dir, ignore_errors=True)
