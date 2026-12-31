"""Tells your voice from the other person's. Keeps numbers, never recordings."""

import array
import json
import math
import os

RATE = 16000
CHUNK = 5120  # 160 ms of 16-bit audio


def unit(v):
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def loudness(pcm):
    a = array.array("h", pcm)
    return math.sqrt(sum(x * x for x in a) / max(1, len(a))) / 32768


def voiced(pcm):
    """Drops the quiet 160 ms pieces, which only blur the voiceprint."""
    parts = [pcm[i : i + CHUNK] for i in range(0, len(pcm), CHUNK)]
    levels = [loudness(p) for p in parts]
    top = max(levels, default=0)
    return b"".join(p for p, level in zip(parts, levels) if level > 0.25 * top)


def best(clips, e, n):
    """Mean likeness to the n closest clips."""
    return sum(sorted((dot(p, e) for p in clips), reverse=True)[:n]) / n


class Voice:
    def __init__(self, helper, path):
        self.helper, self.path = helper, path
        self.me, self.sure_me, self.sure_them = [], 0.36, 0.2
        self.them = []  # the other person's voice: this call only, never saved
        self.load()

    def load(self):
        self.me = []
        try:
            self.me = json.loads(self.path.read_text())
            self.calibrate()
        except (OSError, ValueError):
            pass

    def embed(self, pcm):
        return unit(self.helper.ask(b"V", pcm)["voice"])

    def enroll(self, pcm, keep=True):
        """Long pieces for sentences, short ones for "yes" and "okay", which look different to the model."""
        long, short = self.windows(pcm, 2.0, 1.0), self.windows(pcm, 0.8, 0.8)
        if len(long) < 8:
            raise ValueError("I didn't hear enough talking. Try again a little closer to the mic.")
        middle = unit([sum(c) for c in zip(*long)])
        long = [p for p in long if dot(p, middle) > 0.3]  # drop coughs and noise
        short = [p for p in short if dot(p, middle) > 0.2]
        if len(long) < 6:
            raise ValueError("That sounded like more than one person. Try again somewhere quiet.")
        self.me = [[round(x, 4) for x in p] for p in long + short]
        self.calibrate()
        if keep:
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                json.dump(self.me, f)
        return len(self.me)

    def windows(self, pcm, size, hop):
        size, hop = int(RATE * size) * 2, int(RATE * hop) * 2
        cuts = [pcm[i : i + size] for i in range(0, len(pcm) - size + 1, hop)]
        return [self.embed(voiced(c)) for c in cuts if loudness(c) > 0.003]

    def calibrate(self):
        """Sets the cutoffs from how much your own voice varies between the parts of the recording."""
        same = []
        for i, p in enumerate(self.me):
            far = [dot(p, q) for j, q in enumerate(self.me) if abs(i - j) > 3]
            if len(far) >= 3:
                same.append(sum(sorted(far)[-3:]) / 3)
        typical = sorted(same)[len(same) // 4] if same else 0.5
        self.sure_me = min(0.45, max(0.36, typical * 0.75))
        self.sure_them = min(0.28, max(0.20, typical * 0.45))

    def forget(self):
        self.me = []
        self.path.unlink(missing_ok=True)

    def who(self, pcm):
        """Returns (me | them | unsure, voiceprint). A wrong name is worse than no name."""
        if not self.me:
            return "them", None
        pcm = voiced(pcm)
        if len(pcm) < CHUNK * 2:
            return "unsure", None
        e = self.embed(pcm)
        me = best(self.me, e, 3)
        if len(self.them) >= 2:
            gap = me - best(self.them, e, 2)
            if gap > 0.05 and me > self.sure_them:
                return "me", e
            if gap < -0.05 and me < self.sure_me:
                return "them", e
            return "unsure", e
        return ("me" if me > self.sure_me else "them" if me < self.sure_them else "unsure"), e

    def learn_them(self, e):
        # Only from clips that are clearly not you, or one wrong guess would snowball. Your own print never changes during a call.
        if best(self.me, e, 3) < self.sure_them:
            self.them = (self.them + [e])[-12:]

    def new_call(self):
        self.them = []
