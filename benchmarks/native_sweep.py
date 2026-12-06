"""Small native validation sweep, with a separate small-fallback SIMD case."""

import json
from pathlib import Path

from .native import run


def main():
    experiments = [
        (d, n, 32, 65536, "default")
        for d in ["uniform", "duplicates", "adversarial64"]
        for n in [1000, 10000]
    ]
    experiments += [("timestamps", n, 32, 65536, "default") for n in [300, 471]]
    experiments += [("sequential", n, 1, 2, "small-fallback") for n in [16, 32]]
    for distribution, n, depth, buckets, suite in experiments:
        config = dict(
            n=n,
            queries=100,
            trials=3,
            warmup=1,
            seed=42,
            alpha=1.0,
            max_depth=depth,
            max_buckets=buckets,
            distribution=distribution,
            timestamps="benchmarks/data/usgs-2024-01-01.geojson",
        )
        result, payload = run(config)
        directory = Path("benchmarks/results/native") / suite
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{distribution}-{n}.json"
        path.with_suffix(".input").write_text(payload)
        path.write_text(json.dumps(result, indent=2) + "\n")
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
