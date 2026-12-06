"""Adapted pinned PGM/ALEX comparisons with a common bounded multiset protocol."""

import argparse
import hashlib
import json
import random
import subprocess
from pathlib import Path

from .datasets import DEFAULT_TIMESTAMPS, DISTRIBUTIONS, dataset, digest, workloads
from .harness import environment
from .learned_build import build_targets

MIN_KEY, MAX_KEY = -(2**52), 2**52
ALGORITHMS = (
    "rnis_counts",
    "pgm16_adapted",
    "pgm64_adapted",
    "alex_portable",
    "sorted_counts",
    "hash_counts",
)
KINDS = ("hits", "out_of_range_misses", "in_range_misses")

SETTINGS = dict(
    pgm_epsilons=[16, 64],
    pgm_epsilon_recursive=4,
    pgm_floating="float",
    pgm_openmp=False,
    alex_expected_insert_frac=0.0,
    alex_max_node_size=2**24,
    alex_approximate_model=True,
    alex_approximate_cost=False,
    singleton_alex="insert",
    threads=1,
)


def fixed_width_dataset(n, distribution, seed, timestamps=DEFAULT_TIMESTAMPS):
    if distribution == "outlier52":
        if not 1 <= n <= MAX_KEY:
            raise ValueError("invalid size")
        values = list(range(n - 1)) + [MAX_KEY]
        random.Random(seed).shuffle(values)
        metadata = dict(
            distribution=distribution,
            requested_n=n,
            n=n,
            distinct_n=n,
            values_sha256=digest(values),
        )
    else:
        values, metadata = dataset(n, distribution, seed, timestamps)
    if any(type(key) is not int or not MIN_KEY <= key <= MAX_KEY for key in values):
        raise ValueError("learned cohort requires exact keys within [-2^52,2^52]")
    return values, metadata


def fixed_width_workloads(values, count, seed):
    result = workloads(values, count, seed)
    lo, hi = min(values), max(values)
    choices = []
    if lo > MIN_KEY:
        choices.append((max(MIN_KEY, lo - count), lo - 1))
    if hi < MAX_KEY:
        choices.append((hi + 1, min(MAX_KEY, hi + count)))
    rng = random.Random(seed + 100)
    result["out_of_range_misses"] = (
        [rng.randint(*choices[i % len(choices)]) for i in range(count)]
        if choices
        else []
    )
    return result


def encode_input(values, queries):
    sequences = [values, *(queries[kind] for kind in KINDS)]
    if any(
        type(key) is not int or not MIN_KEY <= key <= MAX_KEY
        for keys in sequences
        for key in keys
    ):
        raise ValueError("learned input/query is outside [-2^52,2^52]")
    return (
        "\n".join(
            str(len(keys)) + "\n" + " ".join(map(str, keys)) for keys in sequences
        )
        + "\n"
    )


def run(config):
    if min(config["n"], config["queries"], config["trials"], config["warmup"]) < 1:
        raise ValueError("sizes, trials and warmup must be positive")
    if (
        not 0 <= config["max_depth"] <= 128
        or not 2 <= config["max_buckets"] <= 2**32 - 1
    ):
        raise ValueError("invalid native depth/bucket limit")
    build = build_targets(("learned_bench", "learned_memory"))
    values, data = fixed_width_dataset(
        config["n"], config["distribution"], config["seed"], config["timestamps"]
    )
    queries = fixed_width_workloads(values, config["queries"], config["seed"] + 1)
    payload = encode_input(values, queries)
    rng = random.Random(config["seed"] + 2)
    rows, allocations = [], {name: [] for name in ALGORITHMS}
    for trial in range(config["trials"]):
        order = list(ALGORITHMS)
        rng.shuffle(order)
        for position, name in enumerate(order):
            query_order = rng.sample(range(3), 3)
            args = [
                name,
                str(config["alpha"]),
                str(config["max_depth"]),
                str(config["max_buckets"]),
                str(config["warmup"]),
                "".join(map(str, query_order)),
            ]
            row = json.loads(
                subprocess.check_output(
                    [build["binaries"]["learned_bench"]["path"], *args],
                    input=payload,
                    text=True,
                    timeout=60,
                )
            )
            row.update(
                name=name,
                trial=trial,
                position=position,
                implementation="C++17; same compiler flags",
                workload_order=[KINDS[i] for i in query_order],
            )
            rows.append(row)
        rng.shuffle(order)
        for name in order:
            args = [
                name,
                str(config["alpha"]),
                str(config["max_depth"]),
                str(config["max_buckets"]),
                str(config["warmup"]),
                "012",
            ]
            allocation = json.loads(
                subprocess.check_output(
                    [build["binaries"]["learned_memory"]["path"], *args],
                    input=payload,
                    text=True,
                    timeout=60,
                )
            )
            allocations[name].append(allocation)
    env = environment()
    env["implementation"] = "C++17"
    env["python_host_clock"] = env.pop("clock")
    env["native_clock"] = rows[0]["native_clock"]
    env["source_sha256"] = hashlib.sha256(
        (
            env["source_sha256"]
            + build["native_source_sha256"]
            + json.dumps(build["flags"])
            + build["compiler"]
            + json.dumps(build["command"])
            + json.dumps(build["dependencies"], sort_keys=True)
        ).encode()
    ).hexdigest()
    return dict(
        schema_version=1,
        protocol="bounded-counts-v1; common actual-min/max guard on every comparator",
        learned_settings=SETTINGS,
        config=config,
        environment=env,
        native_build=build,
        dataset=data,
        workloads={
            kind: dict(count=len(keys), sha256=digest(keys))
            for kind, keys in queries.items()
        },
        input_sha256=hashlib.sha256(payload.encode()).hexdigest(),
        memory_protocol="separate binary: requested live/peak C++ allocation payload bytes; excludes allocator overhead",
        trials=rows,
        allocations=allocations,
    ), payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n", type=int, default=10000)
    parser.add_argument("--queries", type=int, default=1000)
    parser.add_argument("--trials", type=int, default=5)
    parser.add_argument("--warmup", type=int, default=1)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--alpha", type=float, default=1)
    parser.add_argument("--max-depth", type=int, default=32)
    parser.add_argument("--max-buckets", type=int, default=65536)
    parser.add_argument(
        "--distribution",
        choices=tuple(d for d in DISTRIBUTIONS if d != "adversarial") + ("outlier52",),
        default="uniform",
    )
    parser.add_argument("--timestamps", default=str(DEFAULT_TIMESTAMPS))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    config = {k: v for k, v in vars(args).items() if k != "output"}
    try:
        result, payload = run(config)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.with_suffix(".input").write_text(payload)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(f"Wrote {args.output} and archived input")


if __name__ == "__main__":
    main()
