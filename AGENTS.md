# Guide for AI coding agents

People should start with [README.md](README.md). This page is the short version for an AI helper working in this repository.

## What this is

Call Helper: live captions for a call, who is talking, and one suggested line. A web page sends sound to a local Python service, which runs two speech models (Core ML, through a Swift program) and one language model (llama.cpp). A demo call with computer voices is included as a script.

## Where things are

| Path | What |
|---|---|
| `web/` | The page: microphone or demo sound, captions, timing. Plain JavaScript |
| `engine/server.py` | Local web service on 127.0.0.1:8790 |
| `engine/turn.py`, `engine/voice.py` | Turns, and who is talking |
| `engine/lines.py`, `engine/call.py` | Suggested lines, their checks, notes and summary |
| `engine/helpers.py` | Starts the speech and language programs |
| `speech/` | Swift package that runs the Core ML models |
| `scripts/` | Model download, demo call, benchmark, publish check |
| `tests/test_calls.py` | All unit tests, with stand-ins for the models |

The design is explained in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), the threats in [SECURITY.md](SECURITY.md).

## Set up

Needs an Apple silicon Mac. Run from the project folder.

```bash
brew install python@3.12 llama.cpp    # Apple's command line tools must be there already
swift build -c release --package-path speech
python3.12 scripts/fetch_models.py    # downloads about 3 GB; ask first
python3.12 scripts/make_demo.py
```

## Run

```bash
python3.12 engine/server.py           # stays running; open http://localhost:8790
python3.12 scripts/benchmark.py       # plays the demo call at real speed, needs the models
```

## Check your work

Run all of these before you say a change is done. They need no AI model unless a comment says so.

```bash
pip install -r requirements-dev.txt   # in a virtual environment with Python 3.12
ruff check . && ruff format --check .
bandit -q -c bandit.yaml -r engine scripts
python -m unittest tests/test_calls.py
scripts/check_publish.sh
```

CI runs the same checks: [.github/workflows/ci.yml](.github/workflows/ci.yml).

## Settings and data

| Name | Meaning |
|---|---|
| `~/Library/Application Support/RealtimeConversationAI` | The voiceprint, if somebody made one |
| `RTC_DATA`, `RTC_MODELS`, `RTC_SPEECH` | Other places for the data, the models and the speech helper |
| `LLAMA_SERVER` | Path of another llama-server |

## Good to know

- Python uses the standard library only. The page has no build step and no packages.
- The page has a strict Content Security Policy: no inline scripts or styles.
- POST requests need the header `X-Live: 1`, and `Host` must be localhost or 127.0.0.1.
- In a reply stream, `\r` means "start the line over".
- All styles share the same start of the prompt, so the model can reuse it. Changing that part per request makes every line slower.
- Run the benchmark before and after a change that can affect speed.

## Rules

- **Never commit** recordings, transcripts, voiceprints or model files. `scripts/check_publish.sh` refuses most of them.
- **Ask the person first** before a big download, installing software, or deleting anything outside the project folder.
- **Keep it local.** Don't add accounts, telemetry, cloud calls or a server that listens beyond this Mac.
- **Only claim what was measured.** Numbers in the docs need the machine and the method.
- Start helper programs with argument lists, never through a shell.
- Keep the consent box, the "stop recording" check, and the rule that sound is never saved.
