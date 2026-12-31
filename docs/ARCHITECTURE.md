# Architecture

## One turn, step by step

```mermaid
sequenceDiagram
  participant P as Page
  participant S as Python service
  participant E as Speech to text
  participant V as Voiceprint
  participant L as Language model
  loop every 160 ms of talking
    P->>S: sound
    par side by side
      S->>E: sound
      S->>V: the last second or so
    end
    S-->>P: words so far, and who it is
  end
  Note over P: first quiet piece
  P->>S: suggest a line for the words so far
  S->>L: shared start + this turn
  L-->>P: line, word by word
  Note over P: 0.8 s of quiet
  P->>S: finish the turn
  S-->>P: final words, and who it was
  Note over P: same words? keep the line. Changed? ask again.
```

## The parts

| Part | Job |
|---|---|
| `web/app.js` | Mic or demo sound, loudness gate, drafts, captions, timing |
| `engine/server.py` | Local web service, one call at a time |
| `engine/turn.py` | One stretch of talking: words, speaker votes, splitting when somebody cuts in |
| `engine/voice.py` | Compares voiceprints. Three answers: you, them, not sure |
| `engine/lines.py` | Prompt, checks on each line, notes, summary |
| `engine/call.py` | The memory of this call, and the test that notes are based on real words |
| `engine/helpers.py` | Starts and talks to the three helper programs |
| `speech/` | Swift program that runs the two Core ML models, over stdin and stdout |

## Where the time goes, and what was done about it

1. **Everything is loaded and warmed up before the call.** The first run of each model is slow, so it happens during startup.
2. **Drafting starts early.** The page asks for a line at the first quiet 160 ms, and does not wait until the turn is over. If the person goes on talking, the draft is dropped and its request closed, which also frees the model.
3. **One shared start.** All four styles use the same instructions and examples, about 440 tokens. They stay in the model's cache, so only the new part (22 to 113 tokens in a six-turn check) is read for each line. Changing the style costs nothing extra.
4. **Two lanes.** The language model has one slot for live lines and one for notes. A live line closes the notes request that is running; the notes are tried again later.
5. **Voice check and transcription run at the same time**, in two processes.

## Who is talking

Each voiceprint is a list of numbers. The app compares the last second or so with your print, and later also with the other person's voice in this call. It may answer "not sure", because a wrong name is worse than no name.

If two checks in a row point to the other person, the turn is cut about a second back. The part before is closed under the first speaker, and the rest is transcribed again under the second.

The other person's voice is learned only from clips that are clearly not yours. It is forgotten when the call ends.

## Checks on a line

A small model makes things up. Before a line may stay, the service looks for:

- numbers and weekdays nobody mentioned
- promises, such as refunds
- a copy of one of the examples in the prompt
- something that was already said or suggested

A line that fails is written once more, with the reason. If that fails too, a plain question takes its place. The first try can be visible for a moment, because lines are shown while they are written.

Notes are kept only when at least half of their main words, and every number written in digits, were really said. These are word checks. They catch many mistakes and not all.
