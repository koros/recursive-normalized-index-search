"""Reproducible stable-record C++ sorting study; no Python/native speed ratios."""

import argparse
import hashlib
import json
import math
import random
import subprocess
from pathlib import Path
from statistics import median

from .datasets import digest
from .harness import environment
from .native import fixed_width_dataset
from .native_build import ROOT, build_targets
from .report import verify_source

NAMES = (
    "rnis_baseline",
    "rnis_hybrid",
    "merge",
    "radix",
    "std_stable_sort",
    "std_sort",
)
DIRECTORY = ROOT / "benchmarks/results/native-sort"
REPORT = ROOT / "docs/native-sorting.md"
SOURCES = ("native/include/rnis_sort.hpp", "native/sort_bench.cpp", "native/alloc.hpp")
CONFIG = dict(
    alpha=1.0,
    max_depth=32,
    min_partition=32,
    max_buckets=65536,
    max_slots=1000000,
    max_items=1000000,
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(values, config=CONFIG):
    if len(values) > 1000000 or any(
        type(v) is not int or not -(2**63) <= v < 2**63 for v in values
    ):
        raise ValueError("native sort input must be at most one million int64 keys")
    return (
        f"{len(values)} "
        + " ".join(str(config[k]) for k in CONFIG)
        + "\n"
        + " ".join(map(str, values))
        + "\n"
    )


def plan():
    return [
        dict(n=n, distribution=d, seed=s, trials=5, warmup=1)
        for d in ("uniform", "duplicates", "adversarial64")
        for n in (10000, 100000)
        for s in (7, 19, 43)
    ]


def filename(c):
    return f"{c['distribution']}-{c['n']}-seed{c['seed']}.json"


def invoke(binary, name, payload, warmup, mode="measure"):
    result = subprocess.run(
        [binary, name, mode, str(warmup)],
        input=payload,
        text=True,
        capture_output=True,
        timeout=60,
    )
    if result.returncode:
        return dict(
            status="guard" if result.returncode == 3 else "error",
            reason=result.stderr.strip(),
            returncode=result.returncode,
        )
    if mode == "probe":
        first, *records = result.stdout.splitlines()
        return dict(
            status="ok",
            metrics=list(map(int, first.split())),
            records=[list(map(int, line.split())) for line in records],
        )
    elapsed, peak, retained = map(int, result.stdout.split())
    return dict(
        status="ok", execution_ns=elapsed, peak_bytes=peak, retained_bytes=retained
    )


def run(c, build):
    values, metadata = fixed_width_dataset(c["n"], c["distribution"], c["seed"])
    payload = encode(values)
    rows = []
    rng = random.Random(c["seed"] + 100)
    for trial in range(c["trials"]):
        order = list(NAMES)
        rng.shuffle(order)
        for position, name in enumerate(order):
            try:
                timed = invoke(
                    build["binaries"]["sort_bench"]["path"], name, payload, c["warmup"]
                )
                memory = invoke(
                    build["binaries"]["sort_memory"]["path"], name, payload, c["warmup"]
                )
                row = dict(
                    name=name,
                    trial=trial,
                    position=position,
                    timing=timed,
                    memory=memory,
                )
            except subprocess.TimeoutExpired:
                row = dict(
                    name=name,
                    trial=trial,
                    position=position,
                    timing=dict(status="timeout"),
                    memory=dict(status="unavailable"),
                )
            rows.append(row)
    env = environment()
    env["implementation"] = "C++17"
    env["python_host_clock"] = env.pop("clock")
    env["native_clock"] = "std::chrono::steady_clock"
    env["source_sha256"] = sha(
        (
            env["source_sha256"]
            + build["native_source_sha256"]
            + json.dumps(build["flags"])
            + build["compiler"]
            + json.dumps(build["command"])
        ).encode()
    )
    return dict(
        schema_version=1,
        config=c,
        sort_config=CONFIG,
        environment=env,
        native_build=build,
        sources={name: sha((ROOT / name).read_bytes()) for name in SOURCES},
        dataset=metadata,
        input_sha256=sha(payload.encode()),
        expected_key_sha256=digest(sorted(values)),
        trials=rows,
    )


def audit(record):
    verify_source(record)
    c = record["config"]
    if (
        c not in plan()
        or record["schema_version"] != 1
        or record["sort_config"] != CONFIG
    ):
        raise ValueError("changed native sorting protocol")
    values, metadata = fixed_width_dataset(c["n"], c["distribution"], c["seed"])
    if (
        record["dataset"] != metadata
        or record["input_sha256"] != sha(encode(values).encode())
        or record["expected_key_sha256"] != digest(sorted(values))
    ):
        raise ValueError("native sorting input fingerprint mismatch")
    if set(record["sources"]) != set(SOURCES):
        raise ValueError("missing native sorting sources")
    for name, expected in record["sources"].items():
        source = subprocess.check_output(
            ["git", "show", f"{record['environment']['commit']}:{name}"], cwd=ROOT
        )
        if sha(source) != expected:
            raise ValueError("native sorting source mismatch")
    binaries = record["native_build"]["binaries"]
    if set(binaries) != {"sort_bench", "sort_memory"}:
        raise ValueError("missing native binary metadata")
    for name, binary in binaries.items():
        expected_flags = record["native_build"]["flags"] + (
            ["-DRNIS_TRACK_ALLOCATIONS"] if name == "sort_memory" else []
        )
        if binary["flags"] != expected_flags:
            raise ValueError("native sorting binary flags differ from build protocol")
        if ("-DRNIS_TRACK_ALLOCATIONS" in binary["flags"]) != (name == "sort_memory"):
            raise ValueError("allocation instrumentation overlaps timing")
    if len(record["trials"]) != c["trials"] * len(NAMES):
        raise ValueError("missing native sorting trials")
    for trial in range(c["trials"]):
        rows = [r for r in record["trials"] if r["trial"] == trial]
        if {r["name"] for r in rows} != set(NAMES) or sorted(
            r["position"] for r in rows
        ) != list(range(len(NAMES))):
            raise ValueError("invalid native sorting trial order")
        for row in rows:
            for kind in ("timing", "memory"):
                sample = row[kind]
                if sample["status"] != "ok":
                    raise ValueError(
                        "incomplete native sorting case retained, excluded from ranking"
                    )
                for key in ("execution_ns", "peak_bytes", "retained_bytes"):
                    if (
                        type(sample[key]) is not int
                        or not math.isfinite(sample[key])
                        or sample[key] < 0
                    ):
                        raise ValueError("invalid native measurement")
                if (
                    sample["execution_ns"] <= 0
                    or sample["peak_bytes"] < sample["retained_bytes"]
                ):
                    raise ValueError("inconsistent native measurement")
            if row["timing"]["peak_bytes"] or row["timing"]["retained_bytes"]:
                raise ValueError("timing must not track allocations")
            if row["memory"]["retained_bytes"] != 16 * c["n"]:
                raise ValueError("native output allocation mismatch")


def collect(directory):
    paths = sorted(directory.glob("*.json"))
    if {p.name for p in paths} != {filename(c) for c in plan()}:
        raise ValueError("incomplete native study")
    records = []
    signatures = set()
    for p in paths:
        record = json.loads(p.read_text())
        audit(record)
        if p.name != filename(record["config"]):
            raise ValueError("native filename mismatch")
        signatures.add(
            json.dumps(
                [
                    record["sources"],
                    record["environment"]["source_sha256"],
                    record["environment"]["processor"],
                    record["environment"]["platform"],
                    record["native_build"]["compiler"],
                    record["native_build"]["flags"],
                ],
                sort_keys=True,
            )
        )
        records.append(record)
    if len(signatures) != 1:
        raise ValueError("mixed native study environments")
    rows = []
    for d in ("uniform", "duplicates", "adversarial64"):
        for n in (10000, 100000):
            cases = [
                r
                for r in records
                if r["config"]["distribution"] == d and r["config"]["n"] == n
            ]
            for name in NAMES:
                seeds = []
                for r in cases:
                    samples = [s for s in r["trials"] if s["name"] == name]
                    seeds.append(
                        dict(
                            seed=r["config"]["seed"],
                            ns=median(s["timing"]["execution_ns"] for s in samples),
                            peak=median(s["memory"]["peak_bytes"] for s in samples),
                        )
                    )
                rows.append(
                    dict(
                        distribution=d,
                        n=n,
                        name=name,
                        seeds=seeds,
                        ns=median(s["ns"] for s in seeds),
                        minimum_ns=min(s["ns"] for s in seeds),
                        maximum_ns=max(s["ns"] for s in seeds),
                        peak=median(s["peak"] for s in seeds),
                    )
                )
    return dict(
        environment=records[0]["environment"],
        native_build=records[0]["native_build"],
        sources={p.name: sha(p.read_bytes()) for p in paths},
        rows=rows,
        trials=sum(len(r["trials"]) for r in records),
    )


def markdown(data):
    lines = [
        "# Native RNIS sorting study",
        "",
        f"Host: {data['environment']['processor']}. Recorded revision: `{data['environment']['commit']}`. {data['trials']} timed algorithm trials, with separate allocation passes.",
        "",
        "All algorithms sort the same 16-byte records (signed int64 key, uint64 original identity), return a fresh vector, and include output copying and scratch allocation in timed work. Input parsing, oracle construction, validation and process startup are excluded. One in-process warmup precedes each measurement. Three seeds, five trials per seed, randomized algorithm order; cells are medians of seed medians. JSON retains observed ranges. Duplicate-heavy inputs have ten-key support; adversarial64 is a dense range plus INT64_MAX (seeds permute the same multiset).",
        "",
        "RNIS uses exact integer histogram/prefix/scatter routing, alpha=1, depth=32, small-partition threshold=32, maximum 65,536 buckets, cumulative one-million-slot budget. Pure mode raises on guards. Hybrid uses std::stable_sort locally, which differs from Python's Timsort fallback. Completed routing counters are checked against Python flat RNIS by property tests. Eight-pass 8-bit LSD radix and bottom-up merge are local reference implementations; std::stable_sort and std::sort are production references. std::sort does not promise stable ties and is labeled separately.",
        "",
        "Requested-allocation peaks include output and temporary buffers, exclude existing inputs/oracles, allocator headers and RSS, and come from a separate instrumented binary. All records are ordinarily aligned; no over-aligned allocation is used. Timings use steady_clock with instrumentation disabled. Native build records compiler, flags, source hashes and binary hashes; auto-vectorization is disabled consistently by the shared native build policy. No SIMD-specific sorting is implemented.",
        "",
        "![Native sort times](figures/native-sort/time.png)",
        "",
        "![Native allocation peaks](figures/native-sort/memory.png)",
        "",
        "| Input | n | RNIS pure ms | RNIS hybrid ms | Merge ms | Radix ms | std::stable_sort ms | std::sort ms (unstable) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for d in ("uniform", "duplicates", "adversarial64"):
        for n in (10000, 100000):
            by_name = {
                r["name"]: r
                for r in data["rows"]
                if r["distribution"] == d and r["n"] == n
            }
            lines.append(
                f"| {d} | {n} | "
                + " | ".join(f"{by_name[name]['ns'] / 1e6:.3f}" for name in NAMES)
                + " |"
            )
    lines += [
        "",
        "## Allocation peaks",
        "",
        "| Input | n | RNIS pure KiB | RNIS hybrid KiB | Merge KiB | Radix KiB | std::stable_sort KiB | std::sort KiB |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for d in ("uniform", "duplicates", "adversarial64"):
        for n in (10000, 100000):
            by_name = {
                r["name"]: r
                for r in data["rows"]
                if r["distribution"] == d and r["n"] == n
            }
            lines.append(
                f"| {d} | {n} | "
                + " | ".join(f"{by_name[name]['peak'] / 1024:.1f}" for name in NAMES)
                + " |"
            )
    lines += [
        "",
        "## Observed tradeoff",
        "",
    ]
    lookup = {(r["distribution"], r["n"], r["name"]): r for r in data["rows"]}
    for reference in ("merge", "radix", "std_stable_sort", "std_sort"):
        ratios = [
            lookup[(d, n, reference)]["ns"] / lookup[(d, n, "rnis_hybrid")]["ns"]
            for d in ("uniform", "duplicates", "adversarial64")
            for n in (10000, 100000)
        ]
        lines += [
            f"Hybrid RNIS speedup versus `{reference}` ranges from {min(ratios):.2f} to {max(ratios):.2f} across the six groups (ratios of reported median times).",
            "",
        ]
    peaks = [
        lookup[(d, n, "rnis_hybrid")]["peak"] / lookup[(d, n, "merge")]["peak"]
        for d in ("uniform", "duplicates", "adversarial64")
        for n in (10000, 100000)
    ]
    lines += [
        f"Hybrid RNIS used {min(peaks):.2f}–{max(peaks):.2f} times the requested-allocation peak of merge/radix in these cases. Its histogram, pending-region stack and scatter storage have a measurable cost. Native duplicate-heavy results differ from the Python layout experiment; language, record representation and fallback implementation differ, so those cohorts do not isolate a cause.",
        "",
        "The separate Linux cache simulation has mixed results: RNIS does not minimize every instruction or cache-miss counter. It cannot explain the macOS timing wins by itself. Larger sizes, ordered inputs, wider payloads, other compilers and machines remain necessary before making broader performance claims.",
        "",
        "## Reproduction and limits",
        "",
        "```sh",
        "python -m benchmarks.native_sort --run",
        "python -m benchmarks.native_sort --write",
        "python -m benchmarks.native_sort --check",
        "```",
        "",
        "The run refuses nonempty destinations and saves failed/timeout cases before auditing. Offline checks regenerate inputs and summaries and verify sources at the recorded commit; they cannot authenticate clock readings. This single-machine, bounded-size experiment does not establish general superiority or novelty. Keys outside int64 require the Python API. Stable record correctness is verified against std::stable_sort and Python oracles; no general key callback or insertion fallback is exposed. See [native API](native-sorting-api.md) and [cache simulation](native-sorting-cache.md).",
        "",
    ]
    return "\n".join(lines)


def main():
    from . import native_sort_figures

    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--run", action="store_true")
    group.add_argument("--write", action="store_true")
    group.add_argument("--check", action="store_true")
    parser.add_argument("--directory", type=Path, default=DIRECTORY)
    args = parser.parse_args()
    if args.run:
        if args.directory.exists() and any(args.directory.iterdir()):
            raise ValueError("native study destination must be empty")
        args.directory.mkdir(parents=True, exist_ok=True)
        build = build_targets(("sort_bench", "sort_memory"))
        cases = plan()
        random.Random(20261208).shuffle(cases)
        for i, c in enumerate(cases, 1):
            record = run(c, build)
            (args.directory / filename(c)).write_text(
                json.dumps(record, indent=2) + "\n"
            )
            audit(record)
            print(f"{i}/{len(cases)}: {filename(c)}", flush=True)
        return
    data = collect(args.directory)
    encoded = json.dumps(data, indent=2, sort_keys=True) + "\n"
    text = markdown(data)
    if args.write:
        REPORT.write_text(text)
        REPORT.with_suffix(".json").write_text(encoded)
        native_sort_figures.write(data)
    elif (
        REPORT.read_text() != text or REPORT.with_suffix(".json").read_text() != encoded
    ):
        raise ValueError("stale native sorting report")
    native_sort_figures.check()
    print(f"Audited {data['trials']} native sorting trials")


if __name__ == "__main__":
    main()
