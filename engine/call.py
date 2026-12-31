"""What has been said on this call. Held in memory only, and gone when the call is cleared."""

import re
import time
from collections import Counter

STOP = set(
    """a about after again all also am an and any are as at back be because been before but by call can could did do does doing done for
from get go going good got had has have he hello her here hi him his how i if in into is it its just know let like look made make me more my
need new no not now of off oh ok okay on one only or other our out over please really right said same say see she should so some sorry still sure
take talk tell than thank thanks that the their them then there these they thing think this those to too try up us very want was way we well
were what when where which while who why will with work would yeah yes yet you your""".split()
)
# Somebody asks not to be listened to. The app stops at once.
PRIVACY = re.compile(
    r"\b((?:stop|quit) (?:the )?(?:recording|transcribing|listening|taking notes)|don'?t (?:record|transcribe|take notes)|"
    r"turn (?:the )?(?:mic|microphone|transcription|recorder) off)\b",
    re.I,
)
KINDS = ("fact", "todo")


def words(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def alike(a, b):
    a, b = set(words(a)), set(words(b))
    return len(a & b) / max(1, len(a | b))


def stems(text):
    out = set()
    for w in re.findall(r"[a-z]+", re.sub(r"['’](s|re|m|ll|ve|d|t)\b", "", text.lower())):
        if len(w) > 2 and w not in STOP:
            for end in ("ies", "ing", "ed", "es", "s"):
                if w.endswith(end) and len(w) - len(end) >= 3:
                    w = w[: -len(end)] + ("y" if end == "ies" else "")
                    break
            out.add(w.rstrip("e"))
    return out


class Call:
    def __init__(self):
        self.started = time.time()
        self.turns = []  # (who, text)
        self.notes = []  # (kind, text), written in the background
        self.noted = 0  # turns already turned into notes
        self.shown = []  # (what they said, the line suggested)

    def add(self, who, text):
        text = " ".join(text.split())[:400]
        if text:
            self.turns.append((who, text))

    def swap(self, who):
        """The user corrects who said the last thing."""
        if self.turns and who in ("me", "them"):
            self.turns[-1] = (who, self.turns[-1][1])
        return self.turns[-1][0] if self.turns else None

    def before(self, said):
        """Turns before the one being answered."""
        for i in range(len(self.turns) - 1, max(-1, len(self.turns) - 4), -1):
            if self.turns[i][0] != "me" and alike(self.turns[i][1], said) > 0.6:
                return self.turns[:i]
        return self.turns

    def recall(self, said, limit=2):
        """Earlier things they said about the same topic. Rare words count more."""
        now = stems(said)
        pool = [t for who, t in self.before(said)[:-4] if who == "them" and len(words(t)) > 3]
        common = Counter(s for t in pool for s in stems(t))
        scored = [(sum(1 / common[h] for h in now & stems(t)), i, t) for i, t in enumerate(pool) if now & stems(t) and alike(t, said) < 0.7]
        return [t for _, _, t in sorted(scored, reverse=True)[:limit]]

    def context(self, said):
        name = {"me": "Me", "them": "They"}
        recent = [f"{name.get(w, 'Someone')}: {t[-90:]}" for w, t in self.before(said)[-6:]]
        out = ["So far - " + " / ".join(recent)] if recent else []
        if earlier := self.recall(said):
            out.append("Earlier they said - " + " / ".join(t[:90] for t in earlier))
        return "\n".join(out)

    def repeats(self, said, line):
        old = [a for s, a in self.shown[-8:] if s != said] + [t for w, t in self.turns[-12:] if w == "me"]
        return any(alike(line, o) > 0.65 for o in old)

    def transcript(self, start=0, end=None):
        return "\n".join({"me": "You: ", "them": "They: "}.get(w, "Unclear: ") + t for w, t in self.turns[start:end])

    def grounded(self, text):
        """True if a note is made of words that were really said."""
        want = stems(text)
        digits = set(re.findall(r"\d+", text)) - set(re.findall(r"\d+", self.transcript()))
        return bool(want) and not digits and len(want & stems(self.transcript())) >= max(1, len(want) * 0.5)

    def note(self, items):
        for item in items:
            kind, text = item.get("kind"), " ".join(str(item.get("text", "")).split())[:120]
            text = re.sub(r"^(You|They): *", r"\1 " if kind == "todo" else "", text)  # labels copied from the transcript
            if kind in KINDS and self.grounded(text) and all(alike(text, t) < 0.6 for _, t in self.notes):
                self.notes.append((kind, text))
        self.notes = self.notes[-40:]
