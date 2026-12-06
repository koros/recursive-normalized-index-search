"""Deterministic input and independent hit/miss workload generation."""

import hashlib
import json
import random
from pathlib import Path

DISTRIBUTIONS = (
    "uniform",
    "sequential",
    "gaussian",
    "exponential",
    "clustered",
    "duplicates",
    "adversarial",
    "timestamps",
)
DEFAULT_TIMESTAMPS = Path(__file__).parent / "data" / "usgs-2024-01-01.geojson"


def digest(values):
    return hashlib.sha256(
        json.dumps(values, separators=(",", ":")).encode()
    ).hexdigest()


def dataset(n, distribution, seed, timestamps=DEFAULT_TIMESTAMPS):
    if n < 1:
        raise ValueError("n must be positive")
    rng = random.Random(seed)
    metadata = {"distribution": distribution, "requested_n": n}
    if distribution == "timestamps":
        path = Path(timestamps)
        raw = path.read_bytes()
        data = json.loads(raw)
        values = [feature["properties"]["time"] for feature in data["features"]]
        if not values or any(type(value) is not int for value in values):
            raise ValueError(
                "timestamp snapshot must contain integer epoch milliseconds"
            )
        values = rng.sample(values, min(n, len(values)))
        metadata.update(
            source_file=str(path),
            source_sha256=hashlib.sha256(raw).hexdigest(),
            available_n=len(data["features"]),
            unit="epoch milliseconds",
        )
    elif distribution == "sequential":
        values = list(range(n))
    elif distribution == "adversarial":
        values = list(range(n - 1)) + [10**100]
    else:
        generators = {
            "uniform": lambda: rng.randrange(n * 10),
            "gaussian": lambda: int(rng.gauss(0, n / 10)),
            "exponential": lambda: int(rng.expovariate(1 / n)),
            "clustered": lambda: rng.choice([0, n * 100]) + rng.randrange(100),
            "duplicates": lambda: rng.randrange(10),
        }
        if distribution not in generators:
            raise ValueError(f"unknown distribution: {distribution}")
        values = [generators[distribution]() for _ in range(n)]
    rng.shuffle(values)
    metadata.update(
        n=len(values), distinct_n=len(set(values)), values_sha256=digest(values)
    )
    return values, metadata


def workloads(values, count, seed):
    if not values or count < 1:
        raise ValueError("nonempty values and positive query count required")
    rng = random.Random(seed)
    keys = sorted(set(values))
    gaps = [(a + 1, b - 1) for a, b in zip(keys, keys[1:]) if b - a > 1]
    result = {
        "hits": [rng.choice(values) for _ in range(count)],
        "out_of_range_misses": [
            keys[0] - rng.randint(1, count)
            if i % 2
            else keys[-1] + rng.randint(1, count)
            for i in range(count)
        ],
    }
    if gaps:
        result["in_range_misses"] = [
            rng.randint(*rng.choice(gaps)) for _ in range(count)
        ]
    else:
        result["in_range_misses"] = []
    return result
