"""Plays the demo call at real speed through the real server and times each step. Takes about a minute after loading.

python3 scripts/make_demo.py && python3 scripts/benchmark.py            prints a Markdown table
python3 scripts/benchmark.py --json results.json                        also saves every number
"""

import argparse
import array
import http.client
import json
import math
import re
import statistics
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORT, CHUNK, GATE = 8791, 5120, 0.015  # 160 ms of 16-bit audio, and the page's default mic cutoff


def post(path, body=b"{}", read=True):
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=60)
    c.request("POST", path, body, {"X-Live": "1", "Host": f"localhost:{PORT}"})
    r = c.getresponse()
    if r.status != 200:
        raise RuntimeError(f"{path} answered {r.status}: {r.read()[:200]}")
    return json.loads(r.read()) if read else r


def loud(pcm):
    a = array.array("h", pcm)
    return math.sqrt(sum(x * x for x in a) / max(1, len(a))) / 32768


def errors(want, got):
    """Words changed, missing or added, by edit distance."""
    a, b = (re.findall(r"[a-z0-9']+", t.lower()) for t in (want, got))
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (x != y))
    return row[-1], len(a)


class Player:
    """The same steps as web/app.js: draft on the first quiet piece, settle after 0.8 seconds of quiet."""

    def __init__(self):
        self.hear, self.settle, self.first, self.wait, self.turns = [], [], [], [], []
        self.jobs = []

    def reply(self, said, since):
        t0 = time.perf_counter()
        r = post("/reply", json.dumps(dict(said=said)).encode(), read=False)
        head = r.read(1)
        now = time.perf_counter()
        self.first.append((now - t0) * 1000)
        line = (head + r.read()).decode()
        self.lines.append((said, line.split("\r")[-1]))
        self.shown[said] = (now - since) * 1000

    def play(self, pcm):
        self.lines, self.shown = [], {}
        post("/call/start", json.dumps(dict(demo=True)).encode())
        before, speaking, quiet, partial, drafted, who, spoke = [], False, 0, "", "", None, 0.0
        begin = time.perf_counter()
        for n, at in enumerate(range(0, len(pcm) - CHUNK + 1, CHUNK)):
            piece = pcm[at : at + CHUNK]
            time.sleep(max(0, begin + (n + 1) * 0.16 - time.perf_counter()))  # a piece exists only once it has been spoken
            voiced = loud(piece) > GATE
            if not speaking:
                if not voiced:
                    before = (before + [piece])[-2:]
                    continue
                speaking, quiet, partial, drafted, who = True, 0, "", "", None
                queue, before = [*before, piece], []
            else:
                queue = [piece]
            for q in queue:
                t0 = time.perf_counter()
                d = post("/chunk", q)
                self.hear.append((time.perf_counter() - t0) * 1000)
                partial, who = d["text"] or partial, d["who"]
            if voiced:
                quiet, spoke = 0, time.perf_counter()
            else:
                quiet += 1
                if partial and who == "them" and partial != drafted:
                    drafted = partial
                    self.jobs.append(threading.Thread(target=self.reply, args=(partial, spoke)))
                    self.jobs[-1].start()
            if quiet >= 5:
                t0 = time.perf_counter()
                d = post("/end", b"")
                self.settle.append((time.perf_counter() - t0) * 1000)
                speaking = False
                self.turns.append((d["who"], d["text"]))
                if d["who"] == "them" and d["text"]:
                    if d["text"] != drafted:
                        self.jobs.append(threading.Thread(target=self.reply, args=(d["text"], spoke)))
                        self.jobs[-1].start()
                        self.jobs[-1].join()
                    else:
                        [j.join() for j in self.jobs]
                    self.wait.append(self.shown[d["text"]])
        [j.join() for j in self.jobs]


def ms(values):
    s = sorted(values)
    return f"{statistics.median(s):.0f} ms | {s[max(0, math.ceil(len(s) * 0.95) - 1)]:.0f} ms | {len(s)}"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--json")
    a = p.parse_args()
    plan = json.loads((ROOT / "assets/demo/call.json").read_text())
    with wave.open(str(ROOT / "assets/demo/call.wav")) as w:
        pcm = w.readframes(w.getnframes())
    t0 = time.perf_counter()
    server = subprocess.Popen([sys.executable, str(ROOT / "engine/server.py"), "--port", str(PORT)], stdout=subprocess.PIPE, text=True)
    try:
        while "Ready" not in (line := server.stdout.readline()):
            if not line:
                sys.exit("The server did not start")
        load = time.perf_counter() - t0
        run = Player()
        run.play(pcm)
        t0 = time.perf_counter()
        end = post("/call/end")
        wrap = time.perf_counter() - t0
    finally:
        server.terminate()
        server.wait(30)
    wrong = sum(errors(w["text"], t)[0] for w, (_, t) in zip(plan, run.turns))
    total = sum(errors(w["text"], "")[1] for w in plan)
    known = sum(w["who"] == who for w, (who, _) in zip(plan, run.turns))
    unsure = sum(who == "unsure" for who, _ in run.turns)
    print("| Step | Median | 95th percentile | Samples |\n|---|---|---|---|")
    print(f"| Turn 160 ms of sound into text, with the voice check | {ms(run.hear)} |")
    print(f"| Finish the text when somebody stops | {ms(run.settle)} |")
    print(f"| First word of a line, once asked for | {ms(run.first)} |")
    print(f"| First word of the line for the final text, after their last sound | {ms(run.wait)} |")
    print(f"\nLoading: {load:.1f} s. Summary and notes after the call: {wrap:.1f} s.")
    print(f"Turns found: {len(run.turns)} of {len(plan)}. Speaker right: {known}, unsure: {unsure}. Words wrong: {wrong} of {total}.")
    if a.json:
        out = dict(hear=run.hear, settle=run.settle, first=run.first, wait=run.wait, load=load, wrap=wrap)
        Path(a.json).write_text(json.dumps(dict(out, turns=run.turns, lines=run.lines, end=end), indent=1))


if __name__ == "__main__":
    main()
