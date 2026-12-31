# Contributing

1. Set up the project as in the README, then `pip install -r requirements-dev.txt`.
2. Before a pull request, run `ruff check . && ruff format --check .`, `bandit -q -c bandit.yaml -r engine scripts`, `python -m unittest tests/test_calls.py` and `scripts/check_publish.sh`.
3. Never add a recording, transcript or voiceprint of a real person, or a model file. The demo call uses computer voices.
4. If a change can affect speed, run `python scripts/benchmark.py` before and after, and name the machine.
