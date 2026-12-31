"""Makes the demo call with two of the Mac's built-in voices. No real person and no real call.

assets/demo/call.wav   the call, 16 kHz mono
assets/demo/me.wav     a longer sample of the voice that plays you, so the app can tell the two apart
assets/demo/call.json  who says what, and when
"""

import json
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "assets/demo"
THEM, ME = "Samantha", "Daniel"
CALL = [
    ("them", "Hi, I ordered a desk lamp last week and it still hasn't arrived."),
    ("me", "I'm sorry about that. Do you have the order number?"),
    ("them", "Yes, it's four one seven nine. I need the lamp before Friday."),
    ("me", "Thank you. Let me look at where the parcel is."),
    ("them", "The tracking page says it is stuck in the warehouse."),
    ("me", "I can see that too. I will call the warehouse this afternoon."),
    ("them", "Could you send me an email when you know more?"),
]
ABOUT = (
    "This is a sample of my voice, so the app can learn how I sound. I talk about ordinary things, like the weather, the train to work, "
    "and what I had for lunch. Some sentences are short. Others are a little longer, because people rarely talk in one steady way. "
    "Yes. Okay. Of course. That makes sense. Let me check that for you, and then I will call you back when I know a little more."
)


def say(voice, text, folder):
    f = Path(folder) / "a.wav"
    subprocess.run(["say", "-v", voice, "--file-format=WAVE", "--data-format=LEI16@16000", "-o", str(f), text], check=True)
    with wave.open(str(f)) as w:
        return w.readframes(w.getnframes())


def save(path, pcm):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(pcm)


def main():
    voices = subprocess.run(["say", "-v", "?"], capture_output=True, text=True, check=True).stdout
    if missing := [v for v in (THEM, ME) if not any(line.startswith(v + " ") for line in voices.splitlines())]:
        sys.exit(f"This Mac does not have the voice {missing[0]}. Add it in System Settings > Accessibility > Spoken Content.")
    OUT.mkdir(parents=True, exist_ok=True)
    pcm, plan = bytes(32000), []
    with tempfile.TemporaryDirectory() as tmp:
        for who, text in CALL:
            clip = say(THEM if who == "them" else ME, text, tmp)
            plan.append(dict(who=who, text=text, start=len(pcm) / 32000, end=(len(pcm) + len(clip)) / 32000))
            pcm += clip + bytes(int(32000 * (2.4 if who == "them" else 1.2)) // 2 * 2)
        save(OUT / "me.wav", say(ME, ABOUT, tmp))
    save(OUT / "call.wav", pcm)
    (OUT / "call.json").write_text(json.dumps(plan, indent=1))
    print(f"Made a {len(pcm) / 32000:.0f} second call in {OUT.name}")


if __name__ == "__main__":
    main()
