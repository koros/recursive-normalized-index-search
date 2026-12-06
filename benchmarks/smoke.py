"""Run a small archived validation sweep; timings are not research conclusions."""

import json
from pathlib import Path

from .harness import run


def main():
    destination = Path("benchmarks/results/smoke")
    destination.mkdir(parents=True, exist_ok=True)
    for distribution in ["uniform", "adversarial", "timestamps"]:
        for n in [100, 300]:
            config = dict(
                n=n,
                queries=100,
                trials=3,
                warmup=1,
                seed=42,
                alpha=1.0,
                max_depth=32,
                max_buckets=65536,
                distribution=distribution,
                timestamps="benchmarks/data/usgs-2024-01-01.geojson",
            )
            result = run(config)
            path = destination / f"{distribution}-{n}.json"
            path.write_text(json.dumps(result, indent=2) + "\n")
            print(f"Wrote {path}")


if __name__ == "__main__":
    main()
