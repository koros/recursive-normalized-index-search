"""Bounded, isolated sorting trials with explicit reference/production tracks."""

import argparse
import gc
import json
import random
import subprocess
import sys
import time
import tracemalloc
from dataclasses import asdict
from pathlib import Path

from rnis.sorting import SortConfig, SortLimitError, SortMetrics, rnis_sort
from rnis.sorting_flat import rnis_sort_flat

from .datasets import DEFAULT_TIMESTAMPS, DISTRIBUTIONS, dataset, digest
from .harness import environment
from .sorting_references import ALL_REFERENCES, REFERENCES, ReferenceLimitError

PROTOCOL = "isolated-sorting-v1; copy time separate; validation untimed; separate tracemalloc pass; diagnostics separately timed"

RNIS_SORTERS = {
    "rnis_baseline": (rnis_sort, "baseline"),
    "rnis_hybrid": (rnis_sort, "hybrid"),
    "rnis_flat_baseline": (rnis_sort_flat, "baseline"),
    "rnis_flat_hybrid": (rnis_sort_flat, "hybrid"),
}

BENCHMARK_REFERENCES = ALL_REFERENCES

ALGORITHMS = ("rnis_baseline", "rnis_hybrid", *REFERENCES)
ORDERS = (
    "random",
    "ascending",
    "descending",
    "nearly_sorted",
    "sorted_blocks",
    "alternating",
)


def sorting_dataset(n, distribution, seed, order="random"):
    if type(n) is not int or not 1 <= n <= 100000:
        raise ValueError("Sorting quick runner supports 1..100000 records")
    if order not in ORDERS:
        raise ValueError("Unsupported input ordering")
    values, meta = dataset(n, distribution, seed, DEFAULT_TIMESTAMPS)
    if order != "random":
        values.sort()
        if order == "descending":
            values.reverse()
        elif order == "nearly_sorted":
            rng = random.Random(seed + 32)
            for _ in range(len(values) // 20):
                a, b = rng.randrange(len(values)), rng.randrange(len(values))
                values[a], values[b] = values[b], values[a]
        elif order == "sorted_blocks":
            random.Random(seed + 32).shuffle(values)
            values = [
                x
                for start in range(0, len(values), 128)
                for x in sorted(values[start : start + 128])
            ]
        elif order == "alternating":
            values = [
                values[i // 2] if i % 2 == 0 else values[-1 - i // 2]
                for i in range(len(values))
            ]
    if "source_file" in meta:
        meta["source_file"] = "benchmarks/data/" + DEFAULT_TIMESTAMPS.name
    parameters = {
        "uniform": dict(low=0, high_exclusive=n * 10),
        "gaussian": dict(mean=0, standard_deviation=n / 10, rounding="int toward zero"),
        "exponential": dict(rate=1 / n, rounding="int toward zero"),
        "clustered": dict(centers=[0, n * 100], integer_offsets=[0, 99]),
        "duplicates": dict(integer_support=[0, 9]),
        "adversarial": dict(dense_keys=n - 1, outlier=10**100),
        "sequential": dict(start=0, step=1),
        "timestamps": dict(unit="epoch milliseconds", sampling="without replacement"),
    }
    meta["distribution_parameters"] = parameters[distribution]
    meta.update(
        input_order=order,
        seed=seed,
        key_type="arbitrary-precision Python int",
        minimum=min(values),
        maximum=max(values),
        duplicate_ratio=1 - len(set(values)) / len(values),
        values_sha256=digest(values),
        generator="benchmarks.datasets.dataset + sorting_dataset ordering",
    )
    return values, meta


def worker(request):
    values, name = request["values"], request["name"]
    config = SortConfig(
        variant=RNIS_SORTERS[name][1] if name in RNIS_SORTERS else "hybrid",
        **request["sort_config"],
    )
    sort = (
        (lambda xs: RNIS_SORTERS[name][0](xs, config=config))
        if name in RNIS_SORTERS
        else BENCHMARK_REFERENCES[name]
    )
    expected = sorted(values)
    try:
        for _ in range(request["warmup"]):
            assert sort(list(values)) == expected
        start = time.perf_counter_ns()
        working = list(values)
        copy_ns = time.perf_counter_ns() - start
        gc.collect()
        enabled = gc.isenabled()
        gc.disable()
        try:
            start = time.perf_counter_ns()
            result = sort(working)
            elapsed = time.perf_counter_ns() - start
        finally:
            if enabled:
                gc.enable()
        if result != expected or working != values:
            raise AssertionError("Incorrect output or unexpected input mutation")
        del result
        gc.collect()
        tracemalloc.start()
        try:
            result = sort(working)
            gc.collect()
            retained, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        assert result == expected and working == values
        metrics, diagnostic_ns = None, None
        if name in RNIS_SORTERS:
            observed = SortMetrics()
            start = time.perf_counter_ns()
            instrumented = RNIS_SORTERS[name][0](
                working, config=config, metrics=observed
            )
            diagnostic_ns = time.perf_counter_ns() - start
            assert instrumented == expected
            metrics = asdict(observed)
        return dict(
            status="ok",
            correctness=True,
            execution_ns=elapsed,
            copy_ns=copy_ns,
            throughput_elements_per_second=len(values) * 1e9 / elapsed
            if elapsed
            else None,
            retained_bytes=retained,
            peak_bytes=peak,
            output_sha256=digest(result),
            instrumentation_ns=diagnostic_ns,
            metrics=metrics,
            failure_reason=None,
        )
    except (SortLimitError, ReferenceLimitError) as error:
        return dict(
            status="skipped",
            correctness=None,
            execution_ns=None,
            failure_reason=str(error),
        )


def run(config):
    if min(config["trials"], config["warmup"]) < 1 or not 0 < config["timeout"] <= 300:
        raise ValueError(
            "Positive repetitions/warmup and timeout <=300 seconds required"
        )
    selected = config.get("algorithms", ALGORITHMS)
    if (
        not isinstance(selected, (list, tuple))
        or not selected
        or any(
            type(name) is not str or name not in (*RNIS_SORTERS, *BENCHMARK_REFERENCES)
            for name in selected
        )
        or len(set(selected)) != len(selected)
    ):
        raise ValueError("Select unique supported sorting algorithms")
    values, metadata = sorting_dataset(
        config["n"], config["distribution"], config["seed"], config["order"]
    )
    sort_config = dict(
        alpha=config["alpha"],
        max_depth=config["max_depth"],
        min_partition_size=32,
        max_buckets=65536,
        max_bucket_slots=1000000,
        max_items=100000,
        fallback="timsort",
    )
    SortConfig(**sort_config)
    rows, rng = [], random.Random(config["seed"] + 11)
    for trial in range(config["trials"]):
        order = list(selected)
        rng.shuffle(order)
        for position, name in enumerate(order):
            request = dict(
                values=values,
                name=name,
                sort_config=sort_config,
                warmup=config["warmup"],
            )
            try:
                process = subprocess.run(
                    [sys.executable, "-m", "benchmarks.sorting_bench", "--worker"],
                    input=json.dumps(request),
                    text=True,
                    capture_output=True,
                    timeout=config["timeout"],
                    check=True,
                )
                row = json.loads(process.stdout)
            except subprocess.TimeoutExpired:
                row = dict(
                    status="timeout",
                    correctness=None,
                    execution_ns=None,
                    failure_reason="Worker timeout; no timing ranked",
                )
            except subprocess.CalledProcessError as error:
                row = dict(
                    status="error",
                    correctness=False,
                    execution_ns=None,
                    failure_reason=error.stderr[-2000:],
                )
            row.update(
                name=name,
                trial=trial,
                position=position,
                track="production"
                if name == "sorted_builtin"
                else "educational Python",
                implementation="Python built-in sorted"
                if name == "sorted_builtin"
                else "Python flat-buffer RNIS"
                if name.startswith("rnis_flat_")
                else "Python reference",
                in_place=False,
                stability="stable records tested"
                if name.startswith("rnis_")
                else "integer-only API; record stability unmeasured",
                comparison_count=None,
                allocation_count=None,
                cpu_cache_misses=None,
            )
            rows.append(row)
    return dict(
        schema_version=1,
        operation="sorting",
        config=config,
        sort_config=sort_config,
        environment=environment(),
        dataset=metadata,
        expected_output_sha256=digest(sorted(values)),
        protocol=PROTOCOL,
        memory_protocol="traced Python allocations excluding pre-existing input; not RSS or allocator overhead",
        trials=rows,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--n", type=int, default=1000)
    parser.add_argument("--distribution", choices=DISTRIBUTIONS, default="uniform")
    parser.add_argument("--order", choices=ORDERS, default="random")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--trials", type=int, default=3)
    parser.add_argument("--warmup", type=int, default=1)
    parser.add_argument("--timeout", type=float, default=20)
    parser.add_argument("--alpha", type=float, default=1)
    parser.add_argument("--max-depth", type=int, default=32)
    parser.add_argument(
        "--algorithms",
        nargs="+",
        choices=tuple(dict.fromkeys((*RNIS_SORTERS, *BENCHMARK_REFERENCES))),
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.worker:
        print(json.dumps(worker(json.load(sys.stdin))))
        return
    if args.output is None:
        parser.error("--output is required")
    config = {
        k: v
        for k, v in vars(args).items()
        if k not in ("worker", "output") and v is not None
    }
    result = run(config)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(f"Wrote {args.output}")
    if any(r["status"] == "error" for r in result["trials"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
