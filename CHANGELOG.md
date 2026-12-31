# Changelog

Based on [Keep a Changelog](https://keepachangelog.com). Versions follow [Semantic Versioning](https://semver.org).

## 1.0.0 - 2026-12-31

First public demo version, made from a private app. The speech, voice, turn-taking and streaming code comes from that app. The prompts, the notes, the demo call and the tests were written for this version.

### Added
- Live captions, speaker recognition, suggested lines, and a summary with to-dos.
- A demo call with two computer voices.
- A benchmark that plays that call at real speed.
- A private Unix socket for the language model, where the private app used a local network port.
- CI with linting, security scans, a secret scan and a publish check.
