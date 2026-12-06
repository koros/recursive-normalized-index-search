"""Small reproducible sweep of fixed/adaptive mappings and distribution sort."""

import argparse
import json
from pathlib import Path

from .harness import run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", type=int, nargs="+", default=[100, 300])
    parser.add_argument("--queries", type=int, default=100)
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument(
        "--output-dir", type=Path, default=Path("benchmarks/results/adaptive")
    )
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    for distribution in [
        "uniform",
        "exponential",
        "clustered",
        "adversarial",
        "timestamps",
    ]:
        for n in args.sizes:
            config = dict(
                n=n,
                queries=args.queries,
                trials=args.trials,
                warmup=1,
                seed=42,
                alpha=1.0,
                max_depth=32,
                max_buckets=65536,
                experimental=True,
                segments=8,
                distribution=distribution,
                timestamps="benchmarks/data/usgs-2024-01-01.geojson",
            )
            result = run(config)
            path = args.output_dir / f"{distribution}-{n}.json"
            path.write_text(json.dumps(result, indent=2) + "\n")
            print(f"Wrote {path}")


if __name__ == "__main__":
    main()
