"""Small resumable six-distribution sorting study; no large routine runs."""

import argparse
import json
from pathlib import Path

from .harness import environment
from .report import verify_source
from .sorting_bench import run

DISTRIBUTIONS = (
    "uniform",
    "gaussian",
    "exponential",
    "clustered",
    "duplicates",
    "adversarial",
)


def sweep(directory, resume=False):
    directory = Path(directory)
    if directory.exists() and any(directory.iterdir()) and not resume:
        raise FileExistsError(
            "Nonempty output directory; choose another or use --resume"
        )
    directory.mkdir(parents=True, exist_ok=True)
    current = environment()
    for distribution in DISTRIBUTIONS:
        for n in (100, 1000):
            config = dict(
                n=n,
                distribution=distribution,
                order="random",
                seed=42,
                trials=3,
                warmup=1,
                timeout=20,
                alpha=1.0,
                max_depth=32,
            )
            path = directory / f"{distribution}-{n}.json"
            if path.exists():
                record = json.loads(path.read_text())
                verify_source(record)
                if record["config"] != config or any(
                    record["environment"][key] != current[key]
                    for key in ("source_sha256", "python", "platform", "processor")
                ):
                    raise ValueError(
                        "Resume would mix configurations, sources or environments"
                    )
                print(f"Kept {path}", flush=True)
                continue
            record = run(config)
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps(record, indent=2) + "\n")
            temporary.replace(path)
            print(f"Wrote {path}", flush=True)
            if any(r["status"] == "error" for r in record["trials"]):
                raise RuntimeError(f"Incorrect/failed algorithm in {path}; not ranked")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir", type=Path, default=Path("benchmarks/results/sorting")
    )
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    sweep(args.output_dir, args.resume)


if __name__ == "__main__":
    main()
