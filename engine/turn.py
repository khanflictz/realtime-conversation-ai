"""One stretch of talking. Works out who it is, and splits it if the other person cuts in."""

from concurrent.futures import ThreadPoolExecutor

OTHER = {"me": "them", "them": "me"}


class Turn:
    def __init__(self, ears, voice, call):
        self.ears, self.voice, self.call = ears, voice, call
        self.pool = ThreadPoolExecutor(1)
        self.clear()

    def clear(self):
        self.parts, self.who, self.doubt = [], None, 0  # parts: (audio, text so far)
        self.votes = {"me": 0, "them": 0, "unsure": 0}

    def reset(self):
        self.clear()
        self.ears.reset()

    def audio(self, last):
        return b"".join(a for a, _ in self.parts[-last:])

    def chunk(self, pcm, forced=False):
        """160 ms of sound. Transcription and the voice check run side by side."""
        checking = None
        if not forced and self.voice.me and len(self.parts) >= 3:
            checking = self.pool.submit(self.voice.who, self.audio(8 if self.who is None else 5) + pcm)
        text = self.ears.chunk(pcm)
        self.parts.append((pcm, text))
        out = {"text": text}
        if forced:
            self.who = "me"
        elif not self.voice.me:
            self.who = "them"
        elif checking:
            now = checking.result()[0]
            self.votes[now] += 1
            if self.who is None and now != "unsure":
                self.who = now
            elif now in OTHER and now != self.who:
                self.doubt += 1
                if self.doubt == 2 and (closed := self.split(now)):
                    out = {"text": self.parts[-1][1], "closed": closed}
            elif now == self.who:
                self.doubt = 0
        out["who"] = self.who
        return out

    def split(self, now):
        """The voice changed about a second ago: close the old turn there and restart the text from that point."""
        cut, was = len(self.parts) - 6, self.who
        self.who, self.doubt = now, 0
        self.votes = {"me": 0, "them": 0, "unsure": 0, now: 2}
        if cut < 3:
            return None
        old, keep = self.parts[cut - 1][1], [a for a, _ in self.parts[cut:]]
        self.ears.reset()
        self.ears.chunk(bytes(5120))  # a little silence first, or the first word gets lost
        self.parts = [(a, self.ears.chunk(a)) for a in keep]
        if not old:
            return None
        self.call.add(was, old)
        return {"who": was, "text": old}

    def end(self, forced=False):
        checking = None
        if not forced and self.voice.me and self.parts:
            checking = self.pool.submit(self.voice.who, self.audio(20))
        text, who = self.ears.finish(), self.who
        if forced:
            who = "me"
        elif not self.voice.me:
            who = "them"
        elif checking:
            now, print_ = checking.result()
            if now == "unsure":  # fall back on the checks made along the way, if they agreed
                top = max(OTHER, key=self.votes.get)
                who = top if self.votes[top] >= 2 and not self.votes[OTHER[top]] else "unsure"
            else:
                against = self.votes[OTHER[now]]
                who = "unsure" if against >= 2 and against >= self.votes[now] else now
            if who == now == "them" and len(self.parts) >= 7 and not self.votes["me"]:
                self.voice.learn_them(print_)
        self.clear()
        self.call.add(who or "unsure", text)
        return {"text": text, "who": who or "unsure"}
