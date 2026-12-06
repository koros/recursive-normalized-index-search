"""CLI supporting both python benchmarks/run.py and python -m benchmarks.run."""

if __package__:
    from .harness import main
else:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from benchmarks.harness import main

if __name__ == "__main__":
    main()
