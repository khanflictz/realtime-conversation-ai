# Call Helper

**Live captions for a call, who is talking, and an idea for what to say next. Every AI model runs on your Mac.**

You're on a support call. You're listening, typing, looking something up, and suddenly it's your turn to talk. Call Helper writes down both sides as they happen and shows one short line you could say, usually in under a second.

![A demo call: captions on the left, a suggested line on the right](docs/images/call.png)

*Every picture here shows the demo call. Both voices are computer voices, and nobody real is in it.*

## What it does

| | |
|---|---|
| **Listens** | Turns speech into text while people are still talking, 160 ms at a time. |
| **Knows who is who** | Learns your voice in 32 seconds, then labels each turn: you, them, or not sure. |
| **Suggests a line** | Starts writing at the first short silence. Four styles: clear, warm, question, brief. |
| **Checks the line** | Looks for numbers, days and promises nobody made, and rewrites the line if it finds one. |
| **Sums up** | A summary and to-dos after the call. |
| **Forgets** | No sound and no words are saved. If somebody says "stop recording", it stops listening. |

![Summary and to-dos after the demo call](docs/images/after.png)

## How fast is it?

On an M3 Pro, with another AI app running at the same time:

| Step | Median |
|---|---|
| Turn 160 ms of sound into text | 75 ms |
| First word of a line, once asked for | 401 ms |
| First word of the line, after the other person's last sound | 579 ms |

This is one 36-second demo call, so take it as a first look and not a promise. The method, the slower cases and the mistakes it made are in [docs/BENCHMARKS.md](docs/BENCHMARKS.md).

## How it fits together

```mermaid
flowchart LR
  M["Mic or demo call"] --> P["Page in Chrome<br/>cuts sound into 160 ms"]
  subgraph Mac["Your Mac"]
    P <-- "HTTP on 127.0.0.1<br/>header + Host check" --> S["Python service"]
    S -- "pipe" --> E["Parakeet<br/>speech to text"]
    S -- "pipe" --> V["WeSpeaker<br/>voiceprints"]
    S -- "private Unix socket" --> L["llama.cpp + Qwen3.5-4B<br/>slot 0: live lines<br/>slot 1: notes"]
  end
```

Speech and voice run through Core ML in a small Swift program. The step-by-step version is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Technology

Python 3.12, standard library only · Swift with Core ML and [FluidAudio](https://github.com/FluidInference/FluidAudio) · llama.cpp · plain JavaScript and Web Audio · GitHub Actions

## Install

You need an Apple silicon Mac with macOS 14 or newer, Xcode, Chrome, and about 3 GB of disk for the models.

```bash
brew install python@3.12 llama.cpp
```

```bash
swift build -c release --package-path speech
```

```bash
python3.12 scripts/fetch_models.py
```

```bash
python3.12 scripts/make_demo.py
```

```bash
python3.12 engine/server.py
```

Open http://localhost:8790 and press **Play the demo call**. No microphone is needed.

For a real call, put the other person on speaker, press **Learn my voice** once, tick the box, and press **Start listening**.

## Please ask first

In many places everybody on a call has to agree before it is recorded or transcribed. This app keeps no recording, but it does write down what people say while they talk. Tell them, and wait for a yes. The app won't start until you tick the box that says you did.

## Tests and checks

```bash
pip install -r requirements-dev.txt
```

```bash
python -m unittest tests/test_calls.py
```

The 25 tests use small stand-ins for the AI models, so they take about a second. They cover turn-taking, voice checks, line checks, notes, privacy requests and the web service. The real models are tried by the benchmark, which runs on a Mac and not in CI.

CI runs Ruff, Bandit, pip-audit, Gitleaks and a script that refuses models, recordings and personal paths. Actions are pinned to commits. CodeQL scans the code, and a macOS job builds the speech helper.

## Choices worth explaining

- **Draft early, throw away often.** Waiting until somebody has clearly finished costs 0.8 seconds. Drafting at the first pause hides most of that wait.
- **One prompt for every style.** The shared part stays in the model's cache, so only the new words are read.
- **Two lanes in the language model.** Notes are useful, but a live line can't wait for them, so it is allowed to interrupt.
- **"Not sure" is an answer.** Putting words in the wrong person's mouth is worse than leaving the name off.
- **Plain checks after the model.** A few lines of ordinary code catch an invented price or date without another model call.

## What it can't do yet

- English only, and the captions have no punctuation.
- It mishears spoken numbers. In the demo it gets the order number wrong.
- It hears the room through one microphone. It does not connect to phone or meeting apps.
- Two people talking at the same time are not separated.
- Two similar voices may be mixed up. This was only measured with two very different computer voices.
- The page uses `ScriptProcessorNode`, an older browser feature. `AudioWorklet` should replace it.
- Tested in Chromium on one Mac, with its own build of llama.cpp. The Homebrew version and Safari were not tried.

## About this version

This is a demo made from a private app I use myself. The speech, voice and timing parts come from there. Personal settings and saved contacts are left out.

## License

[MIT](LICENSE). The models and libraries have their own terms, listed in [THIRD_PARTY.md](THIRD_PARTY.md).
