# RNIS — recursive normalized index search
Experimental static integer index. No novelty or performance superiority is claimed.

## Run locally
```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
python demo.py --alpha 2 --target 5
python -m unittest discover -s tests -v
python benchmarks/run.py --n 10000 --distribution exponential
```
Alternatively use `PYTHONPATH=src` with Python commands without installing dependencies.

Read AGENTS.md for Codex handoff and docs/design.md for algorithm details. Benchmark output is JSON; the baseline measures membership, not count or range queries. It is a smoke benchmark, not publication-quality evidence.
