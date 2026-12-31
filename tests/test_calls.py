"""Everything that can be checked without AI models. Fake helpers stand in for them."""

import array
import http.client
import json
import math
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
import server  # noqa: E402
from call import PRIVACY, Call  # noqa: E402
from lines import SHOTS, Lines, problem  # noqa: E402
from turn import Turn  # noqa: E402
from voice import CHUNK, Voice, voiced  # noqa: E402


def tone(level, n=CHUNK):
    return array.array("h", [int(level * math.sin(i / 4)) for i in range(n // 2)]).tobytes()


ME, THEM, QUIET = tone(9000), tone(5000), bytes(CHUNK)


class FakeEars:
    """Every piece becomes one word."""

    def __init__(self):
        self.said, self.resets = [], 0

    def chunk(self, pcm):
        if any(pcm):
            self.said.append("mine" if pcm == ME else "theirs")
        return " ".join(self.said)

    def finish(self):
        text = " ".join(self.said)
        self.said = []
        return text

    def reset(self):
        self.said = []
        self.resets += 1


class FakeVoice:
    me = [[1.0]]

    def __init__(self):
        self.learned = 0

    def who(self, pcm):
        last = pcm[-CHUNK * 2 :]
        return ("me" if last == ME * 2 else "them" if last == THEM * 2 else "unsure"), [0.0]

    def learn_them(self, e):
        self.learned += 1

    def load(self):
        pass

    def new_call(self):
        pass

    def forget(self):
        pass


class FakePrint:
    """A voiceprint that depends only on loudness."""

    def ask(self, command, pcm):
        a = array.array("h", pcm)
        return dict(voice=[1.0, 0.05] if max(a, default=0) > 7000 else [0.05, 1.0])


class FakeWriter:
    def __init__(self, *lines):
        self.lines, self.asked, self.room = list(lines), [], 0

    def stream(self, messages, limit=40, temperature=0.6, slow=False):
        self.asked.append(messages)
        text = self.lines.pop(0) if self.lines else "Could you tell me more about that?"
        yield from (text[:5], text[5:])

    def shaped(self, system, text, shape, limit):
        if "summary" in shape["properties"]:
            return dict(summary="A short call.")
        return dict(
            notes=[dict(kind="fact", text="The parcel is stuck in the warehouse"), dict(kind="fact", text="They own a yellow helicopter")]
        )

    def make_room(self):
        self.room += 1


class Memory(unittest.TestCase):
    def test_a_made_up_note_is_dropped(self):
        c = Call()
        c.add("them", "The parcel is stuck in the warehouse since order 4179.")
        c.note(
            [
                dict(kind="fact", text="Parcel stuck in warehouse"),
                dict(kind="fact", text="Parcel 9999 stuck in warehouse"),
                dict(kind="fact", text="Customer owns a helicopter"),
                dict(kind="todo", text="You: call the warehouse"),
                dict(kind="gossip", text="Parcel stuck in warehouse again"),
            ]
        )
        self.assertEqual(c.notes, [("fact", "Parcel stuck in warehouse"), ("todo", "You call the warehouse")])

    def test_an_earlier_topic_comes_back(self):
        c = Call()
        c.add("them", "My garden fence fell over in the storm.")
        for i in range(5):
            c.add("me", f"Okay, part {i}.")
            c.add("them", f"Something else entirely, number {i}.")
        self.assertIn("garden fence", c.context("Will the fence be covered?"))
        self.assertNotIn("Earlier they said", c.context("Good morning."))

    def test_the_line_being_answered_is_not_context(self):
        c = Call()
        c.add("me", "How can I help?")
        c.add("them", "My lamp is broken.")
        self.assertEqual(c.context("My lamp is broken"), "So far - Me: How can I help?")

    def test_asking_for_privacy(self):
        for said in ("Please stop recording.", "Don't record this", "turn the microphone off"):
            self.assertTrue(PRIVACY.search(said), said)
        for said in ("I lost the recording.", "Stop by the shop", "Did you record the meeting?"):
            self.assertFalse(PRIVACY.search(said), said)

    def test_swap(self):
        c = Call()
        self.assertIsNone(c.swap("me"))
        c.add("them", "Hello there")
        self.assertEqual(c.swap("me"), "me")
        self.assertEqual(c.swap("nobody"), "me")


class Writing(unittest.TestCase):
    def test_what_is_refused(self):
        c = Call()
        c.add("them", "Order four one seven nine is late, I need it Friday.")
        said = "I need it Friday."
        for line, fine in [
            ("Friday is close, so let me look right now.", True),
            ("It will be there on Monday.", False),
            ("That will cost 20 dollars.", False),
            ("I promise it will get there.", False),
            ("I'll refund you today.", False),
            ("", False),
            (SHOTS[0][1], False),
        ]:
            self.assertEqual(problem(line, said, "", c) == "", fine, line)
        c.shown.append(("Something else", "Let me check that with the team."))
        self.assertTrue(problem("Let me check that with the team.", said, "", c))
        self.assertTrue(problem("What time suits you best?", said, "What time suits you best?", Call()))

    def test_a_bad_line_is_written_again(self):
        w, c = FakeWriter("It arrives on Monday.", "Let me check where it is."), Call()
        out = "".join(Lines(w).reply(c, "Where is my lamp?"))
        self.assertEqual(out.split("\r")[-1], "Let me check where it is.")
        self.assertIn("nobody mentioned", w.asked[1][-1]["content"])
        self.assertEqual(c.shown, [("Where is my lamp?", "Let me check where it is.")])

    def test_wrong_twice_falls_back(self):
        w = FakeWriter("It arrives on Monday.", "It arrives on Tuesday.")
        self.assertIn("say a bit more", "".join(Lines(w).reply(Call(), "Where is my lamp?")).split("\r")[-1])

    def test_every_style_shares_the_same_start(self):
        a, b = Lines(FakeWriter()).messages(Call(), "Hi", "clear"), Lines(FakeWriter()).messages(Call(), "Other words", "brief")
        self.assertEqual(a[:-1], b[:-1])
        self.assertNotEqual(a[-1], b[-1])

    def test_a_live_line_makes_room_first(self):
        w = FakeWriter()
        list(Lines(w).reply(Call(), "Hello."))
        self.assertEqual(w.room, 1)

    def test_notes_and_summary(self):
        c = Call()
        c.add("them", "The parcel is stuck in the warehouse.")
        d = Lines(FakeWriter()).wrap_up(c)
        self.assertEqual((d["summary"], d["notes"]), ("A short call.", [("fact", "The parcel is stuck in the warehouse")]))
        self.assertEqual(Lines(FakeWriter()).wrap_up(Call())["turns"], 0)


class Talking(unittest.TestCase):
    def setUp(self):
        self.call, self.ears, self.voice = Call(), FakeEars(), FakeVoice()
        self.turn = Turn(self.ears, self.voice, self.call)

    def play(self, *pieces):
        return [self.turn.chunk(p) for p in pieces]

    def test_one_speaker(self):
        self.assertEqual(self.play(*[THEM] * 8)[-1]["who"], "them")
        self.assertEqual(self.turn.end()["who"], "them")
        self.assertEqual(self.voice.learned, 1)

    def test_somebody_cuts_in(self):
        out = self.play(*[THEM] * 10, *[ME] * 6)
        closed = [d["closed"] for d in out if "closed" in d]
        self.assertEqual(len(closed), 1)
        self.assertEqual(closed[0]["who"], "them")
        self.assertEqual(self.turn.end()["who"], "me")
        self.assertEqual([w for w, _ in self.call.turns], ["them", "me"])
        self.assertEqual(self.voice.learned, 0)

    def test_holding_space_wins(self):
        for _ in range(6):
            self.turn.chunk(THEM, forced=True)
        self.assertEqual(self.turn.end(forced=True)["who"], "me")

    def test_without_a_voiceprint_everybody_is_them(self):
        self.voice.me = []
        self.play(THEM)
        self.assertEqual(self.turn.end()["who"], "them")

    def test_silence_adds_nothing(self):
        self.play(QUIET, QUIET)
        self.assertEqual(self.turn.end()["text"], "")
        self.assertEqual(self.call.turns, [])


class Voices(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "a/voiceprint.json"
        self.voice = Voice(FakePrint(), self.path)

    def test_learn_tell_apart_and_forget(self):
        self.assertEqual(self.voice.who(THEM * 4)[0], "them")
        self.voice.enroll(tone(9000, 32000 * 12))
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertEqual((self.voice.who(ME * 4)[0], self.voice.who(THEM * 4)[0]), ("me", "them"))
        self.assertEqual(self.voice.who(ME)[0], "unsure")
        self.assertTrue(Voice(FakePrint(), self.path).me)
        self.voice.forget()
        self.assertFalse(self.path.exists() or self.voice.me)

    def test_the_demo_voice_is_never_saved(self):
        self.voice.enroll(tone(9000, 32000 * 12), keep=False)
        self.assertFalse(self.path.exists())
        self.voice.load()
        self.assertEqual(self.voice.me, [])

    def test_too_little_talking(self):
        with self.assertRaises(ValueError):
            self.voice.enroll(bytes(32000 * 12))

    def test_quiet_parts_are_dropped(self):
        self.assertEqual(voiced(ME + QUIET + ME), ME + ME)


class Doors(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = server.Session(FakeEars(), FakeVoice(), FakeWriter())
        cls.http = ThreadingHTTPServer(("127.0.0.1", 0), type("H", (server.Handler,), dict(session=cls.session)))
        cls.port = cls.http.server_address[1]
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()

    def ask(self, method, path, body=b"{}", **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request(method, path, body, {"X-Live": "1", **{k.replace("_", "-"): v for k, v in headers.items()}})
        r = c.getresponse()
        out = r.status, r.read(), r.headers
        c.close()
        return out

    def test_strangers_are_refused(self):
        self.assertEqual(self.ask("POST", "/status", X_Live="0")[0], 403)
        self.assertEqual(self.ask("POST", "/status", Host="evil.example")[0], 403)
        self.assertEqual(self.ask("GET", "/", Host="evil.example")[0], 404)

    def test_only_the_page_is_served(self):
        code, body, headers = self.ask("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn("default-src 'self'", headers["Content-Security-Policy"])
        for path in ("/../engine/server.py", "/voiceprint.json", "/index.html"):
            self.assertEqual(self.ask("GET", path)[0], 404)

    def test_bad_requests(self):
        self.assertEqual(self.ask("POST", "/reply", b"not json")[0], 400)
        self.assertEqual(self.ask("POST", "/reply", b'{"said": "Hi", "style": "rude"}')[0], 400)
        self.assertEqual(self.ask("POST", "/reply", b"{}")[0], 400)
        self.assertEqual(self.ask("POST", "/nowhere")[0], 404)
        self.assertEqual(self.ask("POST", "/status", b"", Content_Length="900000")[0], 413)

    def test_a_whole_call(self):
        self.assertEqual(self.ask("POST", "/call/start")[0], 200)
        for _ in range(8):
            code, body, _ = self.ask("POST", "/chunk", THEM)
        self.assertEqual(json.loads(body)["who"], "them")
        self.assertFalse(json.loads(self.ask("POST", "/end", b"")[1])["stop"])
        self.assertIn(b"tell me more", self.ask("POST", "/reply", b'{"said": "My lamp is late"}')[1])
        self.assertEqual(json.loads(self.ask("POST", "/call/end")[1])["turns"], 1)
        self.ask("POST", "/call/clear")
        self.assertEqual(self.session.call.turns, [])

    def test_a_privacy_request_stops_the_call(self):
        self.ask("POST", "/call/start")
        self.session.ears.said = ["please", "stop", "recording"]
        self.assertTrue(json.loads(self.ask("POST", "/end", b"")[1])["stop"])


if __name__ == "__main__":
    unittest.main()
