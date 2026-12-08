"""Audit the pre-optimization profile and compare unchanged/flat RNIS layouts."""

import argparse
import csv
import io
import json
import math
import random
from pathlib import Path
from statistics import median

from .datasets import digest
from .harness import environment
from .report import ROOT, git, sha256, verify_source
from .sorting_bench import PROTOCOL, run, sorting_dataset

NAMES = (
    "rnis_baseline",
    "rnis_hybrid",
    "rnis_flat_baseline",
    "rnis_flat_hybrid",
    "sorted_builtin",
)
DIRECTORY = ROOT / "benchmarks/results/rnis-sort-layout"
PROFILE = ROOT / "benchmarks/results/rnis-sort-profile/profile.json"
OUTPUT = ROOT / "docs/rnis-sort-layout"
FIGURES = ROOT / "docs/figures/rnis-sort-layout"


def plan():
    cases = [
        dict(
            n=n,
            distribution=d,
            order="random",
            seed=seed,
            trials=3,
            warmup=1,
            timeout=60,
            alpha=1.0,
            max_depth=32,
            algorithms=list(NAMES),
        )
        for d in ("uniform", "duplicates", "adversarial")
        for n in (10000, 100000)
        for seed in (7, 19, 43)
    ]
    random.Random(20261208).shuffle(cases)
    return cases


def filename(config):
    return f"{config['distribution']}-{config['n']}-seed{config['seed']}.json"


def profile_evidence():
    record = json.loads(PROFILE.read_text())
    verify_source(record)
    baseline = ROOT / record["baseline_file"]
    if (
        sha256(baseline.read_bytes()) != record["baseline_sha256"]
        or sha256(
            git("show", f"{record['environment']['commit']}:{record['baseline_file']}")
        )
        != record["baseline_sha256"]
    ):
        raise ValueError("Baseline changed after profiling")
    expected = {
        (d, v)
        for d in ("uniform", "duplicates", "adversarial")
        for v in ("baseline", "hybrid")
    }
    if {
        (r["config"]["distribution"], r["config"]["variant"]) for r in record["cases"]
    } != expected or len(record["cases"]) != 6:
        raise ValueError("Missing/duplicate baseline profiles")
    for case in record["cases"]:
        c = case["config"]
        if c != dict(
            n=10000, distribution=c["distribution"], seed=42, variant=c["variant"]
        ):
            raise ValueError("Unexpected pre-optimization profile configuration")
        values, metadata = sorting_dataset(c["n"], c["distribution"], c["seed"])
        if (
            case["dataset"] != metadata
            or not case["metrics"]["completed"]
            or case["metrics"]["input_items"] != len(values)
        ):
            raise ValueError("Profile input/metrics mismatch")
        if len(case["execution_samples_ns"]) != 3 or any(
            type(x) is not int or x <= 0 for x in case["execution_samples_ns"]
        ):
            raise ValueError("Invalid plain profile samples")
        p = case["profile"]
        if (
            sum(f["calls"] for f in p["functions"]) != p["total_calls"]
            or sum(f["primitive_calls"] for f in p["functions"]) != p["primitive_calls"]
        ):
            raise ValueError("Profile call totals mismatch")
        if abs(sum(f["own_ns"] for f in p["functions"]) - p["total_ns"]) > len(
            p["functions"]
        ):
            raise ValueError("Profile time totals mismatch")
        for phase in case["phases"]:
            if phase["filtered_bytes"] != sum(
                s["bytes"] for s in phase["sites"]
            ) or any(s["bytes"] < 0 or s["blocks"] < 0 for s in phase["sites"]):
                raise ValueError("Profile allocation totals mismatch")
    return record


def audit(record):
    verify_source(record)
    c = record["config"]
    if (
        c not in plan()
        or record["protocol"] != PROTOCOL
        or record["schema_version"] != 1
        or record["operation"] != "sorting"
    ):
        raise ValueError("Changed layout study protocol/config")
    values, metadata = sorting_dataset(c["n"], c["distribution"], c["seed"], c["order"])
    expected = digest(sorted(values))
    if record["dataset"] != metadata or record["expected_output_sha256"] != expected:
        raise ValueError("Layout input/output fingerprint mismatch")
    options = dict(
        alpha=1.0,
        max_depth=32,
        min_partition_size=32,
        max_buckets=65536,
        max_bucket_slots=1000000,
        max_items=100000,
        fallback="timsort",
    )
    if record["sort_config"] != options:
        raise ValueError("Changed layout sorting options")
    if len(record["trials"]) != len(NAMES) * c["trials"]:
        raise ValueError("Missing layout study trials")
    for trial in range(c["trials"]):
        group = [r for r in record["trials"] if r["trial"] == trial]
        if {r["name"] for r in group} != set(NAMES) or sorted(
            r["position"] for r in group
        ) != list(range(len(NAMES))):
            raise ValueError("Invalid layout algorithm order")
        for row in group:
            if row["status"] != "ok":
                raise ValueError(
                    "Incomplete layout case: " + str(row.get("failure_reason"))
                )
            if (
                row["correctness"] is not True
                or row["output_sha256"] != expected
                or row["execution_ns"] <= 0
            ):
                raise ValueError("Layout correctness/timing mismatch")
            for metric in (
                "execution_ns",
                "copy_ns",
                "peak_bytes",
                "retained_bytes",
                "throughput_elements_per_second",
            ):
                if (
                    type(row[metric]) not in (int, float)
                    or not math.isfinite(row[metric])
                    or row[metric] < 0
                ):
                    raise ValueError("Invalid layout measurement")
            if row["peak_bytes"] < row["retained_bytes"] or not math.isclose(
                row["throughput_elements_per_second"],
                len(values) * 1e9 / row["execution_ns"],
                rel_tol=1e-12,
            ):
                raise ValueError("Inconsistent layout measurement")
        by_name = {r["name"]: r for r in group}
        for mode in ("baseline", "hybrid"):
            baseline = dict(by_name["rnis_" + mode]["metrics"])
            flat = dict(by_name["rnis_flat_" + mode]["metrics"])
            if (
                flat.pop("index_calculations") != 2 * baseline.pop("index_calculations")
                or flat != baseline
            ):
                raise ValueError("Flat layout changed routing/fallback diagnostics")


def summarize(records):
    groups = {}
    for record in records:
        c = record["config"]
        for name in NAMES:
            samples = [r for r in record["trials"] if r["name"] == name]
            row = dict(seed=c["seed"])
            for metric in ("execution_ns", "peak_bytes", "retained_bytes"):
                row[metric] = median(r[metric] for r in samples)
            if name.startswith("rnis_flat_"):
                original = name.replace("_flat", "")
                base = {
                    r["trial"]: r for r in record["trials"] if r["name"] == original
                }
                row["speedup"] = median(
                    base[r["trial"]]["execution_ns"] / r["execution_ns"]
                    for r in samples
                )
                row["peak_memory_ratio"] = median(
                    base[r["trial"]]["peak_bytes"] / r["peak_bytes"] for r in samples
                )
            groups.setdefault((c["distribution"], c["n"], name), []).append(row)
    result = []
    for (d, n, name), seeds in sorted(groups.items()):
        seeds.sort(key=lambda r: r["seed"])
        if [r["seed"] for r in seeds] != [7, 19, 43]:
            raise ValueError("Missing/duplicate study seed")
        metrics = {}
        for metric in seeds[0].keys() - {"seed"}:
            values = [r[metric] for r in seeds]
            metrics[metric] = dict(
                median=median(values), minimum=min(values), maximum=max(values)
            )
        result.append(
            dict(distribution=d, n=n, name=name, seeds=seeds, metrics=metrics)
        )
    return result


def collect(directory):
    profile = profile_evidence()
    paths = sorted(directory.glob("*.json"))
    if {p.name for p in paths} != {filename(c) for c in plan()}:
        raise ValueError("Incomplete layout study")
    records = []
    sources = []
    signatures = set()
    for path in paths:
        record = json.loads(path.read_text())
        audit(record)
        if path.name != filename(record["config"]):
            raise ValueError("Layout filename mismatch")
        env = record["environment"]
        if (
            sha256(git("show", f"{env['commit']}:src/rnis/sorting.py"))
            != profile["baseline_sha256"]
        ):
            raise ValueError("Measured baseline differs from profiled baseline")
        signatures.add(
            tuple(env[k] for k in ("source_sha256", "processor", "platform", "python"))
        )
        records.append(record)
        sources.append(
            dict(
                path=str(path.relative_to(ROOT))
                if path.is_relative_to(ROOT)
                else str(path),
                sha256=sha256(path.read_bytes()),
            )
        )
    if len(signatures) != 1:
        raise ValueError("Layout study mixes source/hardware environments")
    return dict(
        schema_version=1,
        environment=records[0]["environment"],
        sources=sources,
        profiling_source=dict(
            path=str(PROFILE.relative_to(ROOT)), sha256=sha256(PROFILE.read_bytes())
        ),
        profile_revision=profile["environment"]["commit"],
        baseline_sha256=profile["baseline_sha256"],
        rows=summarize(records),
        trials=sum(len(r["trials"]) for r in records),
    )


def sweep(directory, resume=False):
    profile_evidence()
    if directory.exists() and any(directory.iterdir()) and not resume:
        raise FileExistsError("Use an empty destination or --resume")
    directory.mkdir(parents=True, exist_ok=True)
    current = environment()
    for i, c in enumerate(plan(), 1):
        path = directory / filename(c)
        if path.exists():
            record = json.loads(path.read_text())
            audit(record)
            if record["config"] != c or any(
                record["environment"][k] != current[k]
                for k in ("source_sha256", "processor", "platform", "python")
            ):
                raise ValueError("Resume would mix layouts or environments")
            print(f"Kept {path.name}", flush=True)
            continue
        record = run(c)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(record, indent=2) + "\n")
        temporary.replace(path)
        audit(record)
        print(f"{i}/{len(plan())}: {path.name}", flush=True)


def markdown(data):
    profile = profile_evidence()
    uniform = next(
        r
        for r in profile["cases"]
        if r["config"]["distribution"] == "uniform"
        and r["config"]["variant"] == "hybrid"
    )
    phases = {r["phase"]: r for r in uniform["phases"]}
    decoration = max(s["bytes"] for s in phases["decorated"]["sites"])
    headers = max(s["bytes"] for s in phases["bucket_headers"]["sites"])
    env = data["environment"]
    lines = [
        "# RNIS-Sort profiling and flat-buffer experiment",
        "",
        f"The unchanged baseline was profiled first at `{data['profile_revision']}`. For 10,000 uniform records, hybrid construction produced {uniform['profile']['total_calls']:,} instrumented calls and {uniform['metrics']['terminal_partitions']:,} terminal partitions. Source-filtered snapshots attributed about {decoration:,} bytes to the largest decoration allocation site and {headers:,} bytes to the largest bucket-header site. These are sampled live allocations, not whole-process RSS. cProfile/line-trace overhead is excluded from benchmark timings.",
        "",
        "The opt-in `rnis_sort_flat` replaces per-record tuples and nested bucket lists with contiguous Python reference vectors, a histogram reused as prefix cursors/bucket ends, and reusable scatter buffers. Integer keys alias the record vector; keyed records use a separate key vector and one key extraction per input. Singleton regions need no queued task or min/max generators. This is not a packed native numeric layout or an inferred hardware-cache result.",
        "",
        "Exact routing, ascending bucket order, stable ties, configuration validation and successful terminal/fallback diagnostics match the original. Histogram and scatter evaluate each partition index twice; the recorded index-calculation metric is therefore doubled. The baseline implementation, baseline mapping and default CLI remain unchanged. This bundles storage, singleton handling and direct integer fallback changes; it does not isolate their individual effects. Partial diagnostics on a guarded failure may differ because flat singletons are finalized during scatter.",
        "",
        f"Timing host: {env['processor']}; Python {env['python']} ({env['implementation']}). Measurement source `{env['commit']}`. Three random seeds (7, 19, 43), three trials per seed, one warmup; random ordering; uniform, duplicate-heavy and dense-plus-outlier inputs; 10,000 and 100,000 records. There are {data['trials']} validated algorithm trials across 18 configurations.",
        "",
        "Each seed first receives a median across its trials. Tables/plots report the median and observed min–max of the three seed medians, giving seeds equal weight. Speedups and peak-memory ratios pair matching baseline/flat trials before summarizing within and across seeds. Uniform seeds change the sampled multiset; duplicate-heavy seeds change counts over the same ten-key support; outlier seeds change permutation of one fixed multiset. Ranges are not confidence intervals; they mix seed sensitivity and timing noise. Copy time, ordinary tracemalloc memory and instrumented metrics use separate passes. Existing input and allocator overhead are excluded from traced memory.",
        "",
        "![Sort times](figures/rnis-sort-layout/time.png)",
        "",
        "![Peak traced allocations](figures/rnis-sort-layout/memory.png)",
        "",
        "## Hybrid results",
        "",
        "Time is ms; peak is KiB. Speedup >1 favors flat. Peak ratio is baseline/flat (>1 means flat used less traced peak memory). Ranges across seed medians are retained in the JSON/CSV and plotted.",
        "",
        "| Distribution | n | Bucket hybrid ms | Flat hybrid ms | Speedup | Bucket peak KiB | Flat peak KiB | Peak ratio |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    lookup = {
        (r["distribution"], r["n"], r["name"]): r["metrics"] for r in data["rows"]
    }
    for d in ("uniform", "duplicates", "adversarial"):
        for n in (10000, 100000):
            a, b = (
                lookup[(d, n, name)] for name in ("rnis_hybrid", "rnis_flat_hybrid")
            )
            lines.append(
                f"| {d} | {n} | {a['execution_ns']['median'] / 1e6:.3f} | {b['execution_ns']['median'] / 1e6:.3f} | {b['speedup']['median']:.2f} | {a['peak_bytes']['median'] / 1024:.1f} | {b['peak_bytes']['median'] / 1024:.1f} | {b['peak_memory_ratio']['median']:.2f} |"
            )
    lines += [
        "",
        "## Limits and next questions",
        "",
        "Flat remains an explicit experimental layout, not a replacement default. The study covers integer sorting, not keyed-record performance, multiple machines or native packed arrays. Stable keyed records and huge integers have oracle tests, but that is not evidence of equivalent performance. Two mapping passes can penalize expensive arithmetic. The insertion fallback remains potentially quadratic. Logical bucket/item limits are not byte limits; Python integers and record/key objects have additional storage and bit-operation costs.",
        "",
        "Pure baseline, pure flat and production built-in sorted measurements are retained alongside hybrid in the raw data and CSV. A Python layout improvement does not establish superiority over optimized standard libraries or prove asymptotic complexity. Profiles and timing studies are distinct cohorts. The source audit verifies the unchanged baseline bytes, input regeneration, raw timing consistency and flat/baseline metric parity; it cannot authenticate clock readings.",
        "",
        "```sh",
        "python -m benchmarks.rnis_sort_profile --output-dir /tmp/rnis-profile",
        "python -m benchmarks.rnis_sort_layout --run --directory /tmp/rnis-layout",
        "python -m benchmarks.rnis_sort_layout --write",
        "python -m benchmarks.rnis_sort_layout --check",
        "```",
        "",
        "Use `--run --resume` only with unchanged source/configuration/environment. Failed or incomplete cases are retained and rejected rather than ranked. See [flat API and memory model](sorting-flat.md).",
    ]
    return "\n".join(lines) + "\n"


def csv_text(data):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(
        [
            "distribution",
            "n",
            "algorithm",
            "metric",
            "median_across_seed_medians",
            "minimum_seed_median",
            "maximum_seed_median",
        ]
    )
    for r in data["rows"]:
        for metric, values in sorted(r["metrics"].items()):
            writer.writerow(
                [
                    r["distribution"],
                    r["n"],
                    r["name"],
                    metric,
                    values["median"],
                    values["minimum"],
                    values["maximum"],
                ]
            )
    return out.getvalue()


def figures(data):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    FIGURES.mkdir(parents=True, exist_ok=True)
    labels = {
        "rnis_baseline": "Bucket baseline",
        "rnis_hybrid": "Bucket hybrid",
        "rnis_flat_baseline": "Flat baseline",
        "rnis_flat_hybrid": "Flat hybrid",
        "sorted_builtin": "Production built-in sorted",
    }
    for metric, name, factor, ylabel in [
        ("execution_ns", "time", 1e6, "Sort time (ms)"),
        ("peak_bytes", "memory", 1024, "Peak traced allocations (KiB)"),
    ]:
        fig, axes = plt.subplots(1, 3, figsize=(15, 5), layout="constrained")
        for ax, d in zip(axes, ("uniform", "duplicates", "adversarial")):
            for i, algorithm in enumerate(NAMES):
                rows = sorted(
                    [
                        r
                        for r in data["rows"]
                        if r["distribution"] == d and r["name"] == algorithm
                    ],
                    key=lambda r: r["n"],
                )
                values = [r["metrics"][metric] for r in rows]
                ax.errorbar(
                    [r["n"] for r in rows],
                    [v["median"] / factor for v in values],
                    yerr=[
                        [(v["median"] - v["minimum"]) / factor for v in values],
                        [(v["maximum"] - v["median"]) / factor for v in values],
                    ],
                    marker="o",
                    capsize=3,
                    label=labels[algorithm],
                    color=f"C{i}",
                    linestyle="--" if algorithm == "sorted_builtin" else "-",
                )
            ax.set(
                title=d,
                xlabel="Input records",
                ylabel=ylabel,
                xscale="log",
                yscale="log",
            )
            ax.grid(alpha=0.2)
        handles, legend = axes[0].get_legend_handles_labels()
        fig.legend(handles, legend, loc="outside lower center", ncol=3, fontsize=8)
        fig.suptitle(
            "RNIS layouts: median and observed range across three seed medians"
        )
        for ext in ("png", "svg", "pdf"):
            fig.savefig(FIGURES / f"{name}.{ext}", dpi=150)
        plt.close(fig)
    manifest = dict(
        generator_sha256=sha256(Path(__file__).read_bytes()),
        data_sha256=sha256(OUTPUT.with_suffix(".json").read_bytes()),
        figures={
            p.name: sha256(p.read_bytes())
            for p in sorted(FIGURES.iterdir())
            if p.suffix in (".png", ".svg", ".pdf")
        },
    )
    (FIGURES / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--run", action="store_true")
    action.add_argument("--write", action="store_true")
    action.add_argument("--check", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--directory", type=Path, default=DIRECTORY)
    args = parser.parse_args()
    directory = args.directory.resolve()
    if args.run:
        sweep(directory, args.resume)
        return
    data = collect(directory)
    if args.write:
        OUTPUT.with_suffix(".json").write_text(json.dumps(data, indent=2) + "\n")
        OUTPUT.with_suffix(".md").write_text(markdown(data))
        OUTPUT.with_suffix(".csv").write_text(csv_text(data))
        figures(data)
    else:
        if (
            json.loads(OUTPUT.with_suffix(".json").read_text()) != data
            or OUTPUT.with_suffix(".md").read_text() != markdown(data)
            or OUTPUT.with_suffix(".csv").read_text() != csv_text(data)
        ):
            raise ValueError("Layout report/summary changed")
        manifest = json.loads((FIGURES / "manifest.json").read_text())
        if (
            manifest["generator_sha256"] != sha256(Path(__file__).read_bytes())
            or manifest["data_sha256"]
            != sha256(OUTPUT.with_suffix(".json").read_bytes())
            or len(manifest["figures"]) != 6
            or any(
                sha256((FIGURES / n).read_bytes()) != v
                for n, v in manifest["figures"].items()
            )
        ):
            raise ValueError("Layout generator/data/figures changed")
    print(
        f"Audited 6 pre-optimization profiles and {len(data['sources'])} layout configurations / {data['trials']} trials"
    )


if __name__ == "__main__":
    main()
