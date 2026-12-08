"""Separate cProfile, phase-allocation, memory and plain timing passes for RNIS."""

import argparse
import cProfile
import gc
import inspect
import json
import pstats
import sys
import time
import tracemalloc
from dataclasses import asdict
from pathlib import Path

from rnis.sorting import SortConfig, SortMetrics, rnis_sort

from .harness import environment
from .report import ROOT, sha256, verify_source
from .sorting_bench import sorting_dataset

DIRECTORY = ROOT / "benchmarks/results/rnis-sort-profile"


def source_name(filename):
    path = Path(filename)
    return str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else filename


def phase_allocations(values, config):
    """First encounter of each source phase; tracing overhead is never timed."""
    if sys.gettrace() is not None:
        raise RuntimeError(
            "Phase tracing requires an isolated process without another tracer"
        )
    lines, start = inspect.getsourcelines(rnis_sort)
    expected = {
        "stack = [(decorated, 0)]": "decorated",
        "for item in part:": "bucket_headers",
        "slots += buckets": "scattered",
        "return output": "finished",
    }
    markers = {
        start + i: expected[line.strip()]
        for i, line in enumerate(lines)
        if line.strip() in expected
    }
    if set(markers.values()) != set(expected.values()):
        raise ValueError(
            "Baseline source phases changed; update the explicit profiling adapter"
        )
    snapshots, seen = [], set()

    def trace(frame, event, arg):
        if (
            frame.f_code is rnis_sort.__code__
            and event == "line"
            and frame.f_lineno in markers
            and frame.f_lineno not in seen
        ):
            seen.add(frame.f_lineno)
            snapshot = tracemalloc.take_snapshot().filter_traces(
                [tracemalloc.Filter(True, rnis_sort.__code__.co_filename)]
            )
            sites = [
                dict(line=s.traceback[0].lineno, bytes=s.size, blocks=s.count)
                for s in snapshot.statistics("lineno")
            ]
            snapshots.append(
                dict(
                    phase=markers[frame.f_lineno],
                    filtered_bytes=sum(s["bytes"] for s in sites),
                    sites=sites,
                )
            )
        return trace

    gc.collect()
    tracemalloc.start()
    try:
        sys.settrace(trace)
        try:
            result = rnis_sort(values, config=config)
        finally:
            sys.settrace(None)
    finally:
        tracemalloc.stop()
    if result != sorted(values):
        raise ValueError("Phase-profile sort mismatch")
    return snapshots


def case(n, distribution, variant):
    values, metadata = sorting_dataset(n, distribution, 42)
    original = list(values)
    expected = sorted(values)
    config = SortConfig(variant=variant)
    assert rnis_sort(values, config=config) == expected
    timings = []
    for _ in range(3):
        gc.collect()
        enabled = gc.isenabled()
        gc.disable()
        try:
            start = time.perf_counter_ns()
            result = rnis_sort(values, config=config)
            timings.append(time.perf_counter_ns() - start)
        finally:
            if enabled:
                gc.enable()
        if result != expected or values != original:
            raise ValueError("Plain sort mismatch/mutation")
    profile = cProfile.Profile()
    result = profile.runcall(rnis_sort, values, config=config)
    if result != expected:
        raise ValueError("cProfile sort mismatch")
    stats = pstats.Stats(profile)
    functions = []
    for (filename, line, name), (
        primitive,
        calls,
        own,
        cumulative,
        callers,
    ) in stats.stats.items():
        functions.append(
            dict(
                file=source_name(filename),
                line=line,
                function=name,
                primitive_calls=primitive,
                calls=calls,
                own_ns=round(own * 1e9),
                cumulative_ns=round(cumulative * 1e9),
                callers=[
                    dict(
                        file=source_name(k[0]),
                        line=k[1],
                        function=k[2],
                        stats=list(v) if isinstance(v, tuple) else v,
                    )
                    for k, v in sorted(callers.items())
                ],
            )
        )
    gc.collect()
    tracemalloc.start()
    try:
        result = rnis_sort(values, config=config)
        gc.collect()
        retained, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    if result != expected:
        raise ValueError("Memory sort mismatch")
    metrics = SortMetrics()
    result = rnis_sort(values, config=config, metrics=metrics)
    assert result == expected
    return dict(
        config=dict(n=n, distribution=distribution, seed=42, variant=variant),
        dataset=metadata,
        sort_config=asdict(config),
        execution_samples_ns=timings,
        retained_bytes=retained,
        peak_bytes=peak,
        metrics=asdict(metrics),
        profile=dict(
            total_calls=stats.total_calls,
            primitive_calls=stats.prim_calls,
            total_ns=round(stats.total_tt * 1e9),
            functions=sorted(functions, key=lambda r: -r["own_ns"]),
        ),
        phases=phase_allocations(values, config),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n", type=int, default=10000)
    parser.add_argument("--output-dir", type=Path, default=DIRECTORY)
    args = parser.parse_args()
    if not 1 <= args.n <= 100000:
        parser.error("n must be in 1..100000")
    if args.output_dir.exists() and any(args.output_dir.iterdir()):
        raise FileExistsError("Profile destination is nonempty")
    rows = [
        case(args.n, d, v)
        for d in ("uniform", "duplicates", "adversarial")
        for v in ("baseline", "hybrid")
    ]
    record = dict(
        schema_version=1,
        environment=environment(),
        baseline_file="src/rnis/sorting.py",
        baseline_sha256=sha256((ROOT / "src/rnis/sorting.py").read_bytes()),
        protocol="Separate plain time (three samples), cProfile, ordinary tracemalloc, metrics and line-traced allocation snapshots. Phase bytes filter to baseline source; not whole-process memory. Instrumented times are not benchmark speedups.",
        cases=rows,
    )
    verify_source(record)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "profile.json").write_text(json.dumps(record, indent=2) + "\n")
    print(f"Recorded {len(rows)} validated baseline/hybrid profiles")


if __name__ == "__main__":
    main()
