"""Repeated build, batch lookup, sampled latency, and allocation measurements."""

import argparse
import gc
import hashlib
import importlib.metadata
import json
import math
import os
import platform
import random
import subprocess
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path

from rnis import RNIS, Node
from rnis.experimental import AdaptiveRNIS, ModelNode

from .algorithms import algorithms
from .datasets import DEFAULT_TIMESTAMPS, DISTRIBUTIONS, dataset, digest, workloads
from .structure import occupancy_statistics

ROOT = Path(__file__).resolve().parents[1]


def git_output(*args):
    try:
        return subprocess.check_output(
            ["git", *args], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def percentiles(samples):
    if not samples:
        return None
    ordered = sorted(samples)
    return {
        f"p{p}": ordered[max(0, math.ceil(len(ordered) * p / 100) - 1)]
        for p in (50, 95, 99)
    }


def environment():
    sources = sorted((ROOT / "benchmarks").glob("*.py")) + sorted(
        (ROOT / "src/rnis").glob("*.py")
    )
    fingerprint = hashlib.sha256()
    for path in sources:
        fingerprint.update(str(path.relative_to(ROOT)).encode())
        fingerprint.update(path.read_bytes())
    processor = platform.processor()
    if platform.system() == "Darwin":
        processor = subprocess.check_output(
            ["sysctl", "-n", "machdep.cpu.brand_string"], text=True
        ).strip()
    try:
        memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (ValueError, OSError, AttributeError):
        memory = None
    return dict(
        recorded_at_utc=datetime.now(timezone.utc).isoformat(),
        commit=git_output("rev-parse", "HEAD"),
        dirty=bool(git_output("status", "--porcelain")),
        source_sha256=fingerprint.hexdigest(),
        python=platform.python_version(),
        implementation=platform.python_implementation(),
        platform=platform.platform(),
        machine=platform.machine(),
        processor=processor,
        logical_cpus=os.cpu_count(),
        physical_memory_bytes=memory,
        package_versions={
            name: importlib.metadata.version(name) for name in ["rnis-experiment"]
        },
        clock=vars(time.get_clock_info("perf_counter")),
    )


def allocation_measurement(algorithm, values):
    """Measure additional Python allocations; input was allocated before tracing."""
    gc.collect()
    tracemalloc.start()
    try:
        baseline, _ = tracemalloc.get_traced_memory()
        index = algorithm.build(values)
        # Retain the index, but remove build garbage and clear freed-object caches.
        # Peak includes this cleanup; tracing never overlaps timed measurements.
        gc.collect()
        retained, peak = tracemalloc.get_traced_memory()
        del index
        return dict(retained_bytes=retained - baseline, peak_bytes=peak - baseline)
    finally:
        tracemalloc.stop()


def measure_trial(algorithm, values, queries, rng):
    gc.collect()
    gc_was_enabled = gc.isenabled()
    gc.disable()
    try:
        start = time.perf_counter_ns()
        index = algorithm.build(values)
        build_ns = time.perf_counter_ns() - start
        lookup_rows = {}
        kinds = list(queries)
        rng.shuffle(kinds)
        for kind in kinds:
            keys = queries[kind]
            if not keys:
                lookup_rows[kind] = dict(
                    skipped="no absent integer inside dataset bounds"
                )
                continue
            expected_hits = len(keys) if kind == "hits" else 0
            # Validate every result outside the timed region, not just the total.
            if any(algorithm.lookup(index, key) != (kind == "hits") for key in keys):
                raise AssertionError(f"{algorithm.name}: incorrect {kind} result")
            start = time.perf_counter_ns()
            hits = sum(algorithm.lookup(index, key) for key in keys)
            batch_ns = time.perf_counter_ns() - start
            if hits != expected_hits:
                raise AssertionError(f"{algorithm.name}: incorrect hit count")
            latencies = []
            for key in keys:
                start = time.perf_counter_ns()
                algorithm.lookup(index, key)
                latencies.append(time.perf_counter_ns() - start)
            lookup_rows[kind] = dict(
                queries=len(keys),
                hits=hits,
                batch_ns=batch_ns,
                batch_ns_per_query=batch_ns / len(keys),
                latency_ns=percentiles(latencies),
                latency_samples_ns=latencies,
            )
        stats = index.stats() if isinstance(index, RNIS) else None
        if stats is not None:
            stats.update(occupancy_statistics(index))
        return dict(build_ns=build_ns, lookups=lookup_rows, stats=stats)
    finally:
        if gc_was_enabled:
            gc.enable()


def run(config):
    if (
        min(config["n"], config["queries"], config["trials"]) < 1
        or config["warmup"] < 1
    ):
        raise ValueError("sizes, trials, and warmup must be positive")
    implementations = algorithms(
        config["alpha"],
        config["max_depth"],
        config["max_buckets"],
        experimental=config.get("experimental", False),
        segments=config.get("segments", 8),
    )
    # Validate RNIS config even if dataset loading would otherwise fail first.
    implementations[0].build([])
    values, data_meta = dataset(
        config["n"], config["distribution"], config["seed"], config["timestamps"]
    )
    queries = workloads(values, config["queries"], config["seed"] + 1)
    rng = random.Random(config["seed"] + 2)
    order = list(implementations)
    rng.shuffle(order)
    for algorithm in order:
        for _ in range(config["warmup"]):
            index = algorithm.build(values)
            for keys in queries.values():
                for key in keys:
                    algorithm.lookup(index, key)
            del index
    rows = []
    for trial in range(config["trials"]):
        rng.shuffle(order)
        for position, algorithm in enumerate(order):
            row = measure_trial(algorithm, values, queries, rng)
            row.update(
                trial=trial,
                position=position,
                name=algorithm.name,
                implementation=algorithm.implementation,
            )
            rows.append(row)
    memory = {}
    rng.shuffle(order)
    for algorithm in order:
        memory[algorithm.name] = [
            allocation_measurement(algorithm, values) for _ in range(config["trials"])
        ]
    overhead = []
    for _ in range(1000):
        start = time.perf_counter_ns()
        overhead.append(time.perf_counter_ns() - start)
    return dict(
        schema_version=1,
        config=config,
        environment=environment(),
        dataset=data_meta,
        workloads={
            kind: dict(count=len(keys), sha256=digest(keys))
            for kind, keys in queries.items()
        },
        timing_overhead_ns=percentiles(overhead),
        trials=rows,
        allocations=memory,
        mapping_diagnostics={
            algorithm.name: [
                mapping_diagnostic(algorithm, values, config)
                for _ in range(config["trials"])
            ]
            for algorithm in implementations
            if algorithm.name.startswith("rnis")
        }
        if config.get("experimental", False)
        else {},
    )


def mapping_diagnostic(algorithm, values, config):
    """Separate instrumented build and root-only model evaluation; not lookup timing."""
    start = time.perf_counter_ns()
    if algorithm.name == "rnis":
        index = algorithm.build(values)
    else:
        index = AdaptiveRNIS(
            values,
            config["alpha"],
            config["max_depth"],
            config["max_buckets"],
            policy=algorithm.name.removeprefix("rnis_"),
            segments=config.get("segments", 8),
            profile=True,
        )
    profiled_build_ns = time.perf_counter_ns() - start
    root = index.root
    if not isinstance(root, Node):
        return dict(
            profiled_build_ns=profiled_build_ns,
            stats=index.stats(),
            skipped="root has no partition model",
        )
    if isinstance(root, ModelNode):
        evaluate = root.model.bucket
    else:

        def evaluate(key):
            return RNIS.index(key, root.lo, root.hi, len(root.buckets))

    samples = []
    checksum = 0
    for key in values:
        start = time.perf_counter_ns()
        slot = evaluate(key)
        samples.append(time.perf_counter_ns() - start)
        checksum += slot
    return dict(
        profiled_build_ns=profiled_build_ns,
        stats=index.stats(),
        root_model_latency_ns=percentiles(samples),
        root_model_samples_ns=samples,
        root_model_checksum=checksum,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n", type=int, default=10000)
    parser.add_argument(
        "--queries", type=int, default=1000, help="queries per hit/miss workload"
    )
    parser.add_argument("--trials", type=int, default=5)
    parser.add_argument("--warmup", type=int, default=1)
    parser.add_argument("--alpha", type=float, default=1)
    parser.add_argument("--max-depth", type=int, default=32)
    parser.add_argument("--max-buckets", type=int, default=65536)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--experimental",
        action="store_true",
        help="include mapping variants and recursive distribution sort",
    )
    parser.add_argument(
        "--segments", type=int, default=8, help="maximum piecewise segment count"
    )
    parser.add_argument("--distribution", choices=DISTRIBUTIONS, default="uniform")
    parser.add_argument("--timestamps", default=str(DEFAULT_TIMESTAMPS))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    config = {k: v for k, v in vars(args).items() if k != "output"}
    try:
        result = run(config)
    except (ValueError, OSError, KeyError) as error:
        parser.error(str(error))
    payload = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload)
        print(f"Wrote {args.output}")
    else:
        print(payload, end="")
