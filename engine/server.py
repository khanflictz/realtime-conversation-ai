"""Live call helper. Runs only on this Mac, and saves no sound and no words."""

import argparse
import atexit
import json
import os
import signal
import sys
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from call import PRIVACY, Call
from helpers import Ears, Pipe, Writer
from lines import STYLES, Lines
from turn import Turn
from voice import Voice

ROOT = Path(__file__).resolve().parents[1]
MODELS = Path(os.environ.get("RTC_MODELS", ROOT / "models"))
DATA = Path(os.environ.get("RTC_DATA", Path.home() / "Library/Application Support/RealtimeConversationAI"))
SPEECH = Path(os.environ.get("RTC_SPEECH", ROOT / "speech/.build/release/speech"))
DEMO = ROOT / "assets/demo"
PAGE = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}


def sound(path):
    with wave.open(str(path)) as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (16000, 1, 2):
            raise ValueError("The demo sound has the wrong format")
        return w.readframes(w.getnframes())


class Session:
    """One call at a time."""

    def __init__(self, ears, voice, writer):
        self.voice, self.lines = voice, Lines(writer)
        self.call, self.turn = None, None
        self.ears, self.lock = ears, threading.Lock()  # sound has to stay in order
        self.start()

    def start(self, demo=False):
        with self.lock:
            self.voice.load()  # undoes the voice the demo borrowed
            if demo:
                self.voice.enroll(sound(DEMO / "me.wav"), keep=False)
            self.voice.new_call()
            self.call = Call()
            self.turn = Turn(self.ears, self.voice, self.call)
            self.turn.reset()

    def end_turn(self, mine):
        d = self.turn.end(mine)
        if d["text"]:
            threading.Thread(target=self.lines.take_notes, args=(self.call,), daemon=True).start()
        return dict(d, stop=d["who"] != "me" and bool(PRIVACY.search(d["text"].replace("\u2019", "'"))))

    def act(self, path, d):
        """Requests that carry JSON. None means there is no such address."""
        if path == "/status":
            return dict(voice=bool(self.voice.me), demo=(DEMO / "call.wav").exists(), styles=STYLES)
        if path == "/call/start":
            self.start(bool(d.get("demo")))
            return {}
        if path == "/call/end":
            return self.lines.wrap_up(self.call)
        if path == "/call/clear":
            self.lines.writer.make_room()
            self.start()
            return {}
        if path == "/typed":
            self.call.add("them", str(d["text"]))
            return {}
        if path == "/swap":
            return dict(who=self.call.swap(d["who"]))
        if path == "/voice/forget":
            self.voice.forget()
            return {}


class Handler(BaseHTTPRequestHandler):
    session = None

    def log_message(self, *args):
        pass

    def headers_for(self, kind, size=None):
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")
        self.send_header("X-Content-Type-Options", "nosniff")
        if size is not None:
            self.send_header("Content-Length", str(size))
        self.end_headers()

    def answer(self, code, body, kind="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.headers_for(kind, len(data))
        self.wfile.write(data)

    def local(self):
        """Refuses other names for this address, which blocks DNS rebinding."""
        port = self.server.server_address[1]
        return self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def do_GET(self):
        if self.local() and self.path in PAGE:
            name, kind = PAGE[self.path]
            return self.answer(200, (ROOT / "web" / name).read_bytes(), kind)
        if self.local() and self.path == "/demo.wav" and (DEMO / "call.wav").exists():
            return self.answer(200, (DEMO / "call.wav").read_bytes(), "audio/wav")
        self.answer(404, {})

    def do_POST(self):
        # Another website can't add this header without a permission this server never gives.
        if not self.local() or self.headers.get("X-Live") != "1":
            return self.answer(403, {})
        try:
            size = int(self.headers.get("Content-Length", 0))
        except ValueError:
            return self.answer(400, {})
        if not 0 <= size <= (2_000_000 if self.path == "/voice/learn" else 200_000):
            return self.answer(413, {})
        body, s, started = self.rfile.read(size), self.session, False
        mine = self.headers.get("X-Me") == "1"  # Space is held
        try:
            if self.path == "/chunk":
                with s.lock:
                    return self.answer(200, s.turn.chunk(body, mine))
            if self.path == "/end":
                with s.lock:
                    return self.answer(200, s.end_turn(mine))
            if self.path == "/reset":
                with s.lock:
                    s.turn.reset()
                return self.answer(200, {})
            if self.path == "/voice/learn":
                with s.lock:
                    return self.answer(200, dict(clips=s.voice.enroll(body)))
            d = json.loads(body)
            if self.path == "/reply":
                said, style = " ".join(str(d["said"]).split())[:600], d.get("style", "clear")
                if not said or style not in STYLES:
                    return self.answer(400, {})
                for piece in s.lines.reply(s.call, said, style, str(d.get("avoid", ""))):
                    if not started:
                        self.send_response(200)
                        self.headers_for("text/plain; charset=utf-8")
                        started = True
                    self.wfile.write(piece.encode())
                    self.wfile.flush()
                return
            result = s.act(self.path, d)
            self.answer(404 if result is None else 200, result or {})
        except (BrokenPipeError, ConnectionResetError):
            pass  # the page moved on to a newer line
        except (KeyError, TypeError, json.JSONDecodeError):
            if not started:
                self.answer(400, {})
        except Exception as e:
            if not started:
                self.answer(500, dict(error=str(e)[:200]))


def load():
    """Starts the helpers. They are stopped again when this program ends."""
    ears, print_, llm = MODELS / "parakeet-eou-160ms", MODELS / "wespeaker_v2.mlmodelc", MODELS / "Qwen3.5-4B-Q4_K_M.gguf"
    if missing := [str(p) for p in (SPEECH, ears, print_, llm) if not p.exists()]:
        raise SystemExit("Missing: " + ", ".join(missing) + "\nSee Install in the README.")
    parts = []
    atexit.register(lambda: [p.close() for p in parts])
    parts.append(Ears(SPEECH, ears))
    parts.append(Pipe(SPEECH, "voice", print_))
    parts.append(Writer(llm))
    voice = Voice(parts[1], DATA / "voiceprint.json")
    voice.embed(bytes(32000))  # the first one is slow
    s = Session(parts[0], voice, parts[2])
    s.lines.warm()
    return s


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, default=8790)
    a = p.parse_args()
    for sig in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, lambda *_: sys.exit(0))
    try:
        server = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    except OSError:
        raise SystemExit(f"Port {a.port} is in use. Pick another one with --port.") from None
    print("Loading the models...", flush=True)
    Handler.session = load()
    print(f"Ready. Open http://localhost:{a.port} in Chrome. Press Ctrl+C to quit.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
