# Security

## Reporting a problem

Please use **Security > Report a vulnerability** on GitHub, not a public issue. Only the latest release gets fixes.

## What is protected, and how

| Risk | Answer |
|---|---|
| Another device reaches the app | It listens on 127.0.0.1 only |
| A website calls it from your browser | Every request needs a header that other sites can't send without permission, and none is given |
| DNS rebinding | Requests with a `Host` other than 127.0.0.1 or localhost are refused |
| Injected scripts in the page | A Content Security Policy allows the app's own files only, and heard text is always added as plain text |
| The model server is reachable | It uses a Unix socket inside a folder only you can open |
| Somebody's words try to steer the model | They are marked as information. The model has no tools, so the worst result is a bad suggestion on your screen |
| A changed download | SHA-256 values are written in `scripts/fetch_models.py`; a mismatch is deleted. The speech library is pinned to one commit |
| Command injection | Helper programs are started with argument lists, never through a shell |

## What is kept

- Sound: never written to disk. Pieces live in memory until the turn ends.
- Words, notes and the summary: in memory until the call is cleared or the app quits.
- Your voiceprint, only if you record one: a list of numbers in `~/Library/Application Support/RealtimeConversationAI`, readable by you alone. **Forget my voice** deletes it. It is biometric data, so treat it with care.

## What is not protected

- A program already running on your Mac, under any account, can call the local service while it is open.
- The consent box is a reminder. It cannot check that people really agreed.
- Homebrew's llama.cpp is not pinned by this project.
