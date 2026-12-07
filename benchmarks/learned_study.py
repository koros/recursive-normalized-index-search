"""Run and audit a separate, seed-level bounded learned-index study."""

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path
from statistics import median

from .learned import ALGORITHMS, run
from .learned_audit import verify
from .report import ROOT, git, sha256

DEFAULT_DIRECTORY = ROOT / "benchmarks/results/learned-seeds"
REPORT = ROOT / "docs/learned-seeds.md"
SUMMARY = ROOT / "docs/learned-seeds.json"
FIGURES = ROOT / "docs/figures/learned-seeds"
DISTRIBUTIONS = ("uniform", "clustered", "outlier52")


def make_plan(seeds=(7, 19, 43), sizes=(10000, 100000), queries=300, trials=3):
    if len(seeds) < 3 or len(set(seeds)) != len(seeds):
        raise ValueError("At least three distinct seeds are required")
    if any(type(s) is not int for s in seeds):
        raise ValueError("Seeds must be integers")
    if not sizes or len(set(sizes)) != len(sizes) or min(*sizes, queries, trials) < 1:
        raise ValueError("Unique positive sizes, queries and trials are required")
    configs = [
        dict(
            n=n,
            queries=queries,
            trials=trials,
            warmup=1,
            seed=seed,
            alpha=1.0,
            max_depth=32,
            max_buckets=65536,
            distribution=distribution,
            timestamps="benchmarks/data/usgs-2024-01-01.geojson",
        )
        for distribution in DISTRIBUTIONS
        for n in sizes
        for seed in seeds
    ]
    random.Random(20261207).shuffle(configs)
    return dict(
        schema_version=1,
        seeds=list(seeds),
        sizes=list(sizes),
        queries=queries,
        trials=trials,
        configuration_order_seed=20261207,
        experiments=configs,
    )


def filename(config):
    return f"{config['distribution']}-{config['n']}-seed{config['seed']}"


def summarize(records):
    """Give each seed equal weight, regardless of trial count or query count."""
    groups = defaultdict(list)
    for record in records:
        config = record["config"]
        for name in ALGORITHMS:
            rows = [row for row in record["trials"] if row["name"] == name]
            values = dict(
                build_us=median(r["build_ns"] / 1000 for r in rows),
                retained_bytes=median(
                    r["retained_bytes"] for r in record["allocations"][name]
                ),
            )
            for kind in record["workloads"]:
                available = [
                    r["lookups"][kind]
                    for r in rows
                    if "skipped" not in r["lookups"][kind]
                ]
                if available and len(available) != len(rows):
                    raise ValueError("Inconsistent workload availability within seed")
                values[f"{kind}_ns"] = (
                    median(x["batch_ns_per_query"] for x in available)
                    if available
                    else None
                )
                values[f"{kind}_p95_ns"] = (
                    median(x["latency_ns"]["p95"] for x in available)
                    if available
                    else None
                )
            groups[(config["distribution"], config["n"], name)].append(
                dict(seed=config["seed"], **values)
            )
    result = []
    for (distribution, n, name), seeds in sorted(groups.items()):
        seeds.sort(key=lambda r: r["seed"])
        if len({s["seed"] for s in seeds}) != len(seeds):
            raise ValueError("Duplicate seed/configuration")
        metrics = {}
        for metric in seeds[0].keys() - {"seed"}:
            values = [s[metric] for s in seeds]
            if all(v is None for v in values):
                metrics[metric] = None
            elif any(v is None for v in values):
                raise ValueError("Inconsistent workload availability across seeds")
            else:
                metrics[metric] = dict(
                    median=median(values), minimum=min(values), maximum=max(values)
                )
        result.append(
            dict(
                distribution=distribution, n=n, name=name, seeds=seeds, metrics=metrics
            )
        )
    return result


def load_study(directory):
    plan = json.loads((directory / "plan.json").read_text())
    expected = make_plan(plan["seeds"], plan["sizes"], plan["queries"], plan["trials"])
    if {k: v for k, v in plan.items() if k != "source_commit"} != expected:
        raise ValueError("Changed or unsupported study plan")
    paths = {filename(c) for c in plan["experiments"]}
    if {p.stem for p in directory.glob("*.json") if p.name != "plan.json"} != paths or {
        p.stem for p in directory.glob("*.input")
    } != paths:
        raise ValueError("Incomplete study or unexpected experiment files")
    records, sources = [], []
    signatures = set()
    for config in plan["experiments"]:
        path = directory / (filename(config) + ".json")
        record = json.loads(path.read_text())
        if (
            record["config"] != config
            or record["environment"]["commit"] != plan["source_commit"]
        ):
            raise ValueError("Experiment differs from study plan/source revision")
        verify(record, path.with_suffix(".input"))
        env = record["environment"]
        signatures.add(
            tuple(
                env[k]
                for k in (
                    "source_sha256",
                    "platform",
                    "processor",
                    "python",
                    "implementation",
                )
            )
        )
        records.append(record)
        for source in (path, path.with_suffix(".input")):
            sources.append(
                dict(
                    path=str(source.relative_to(ROOT))
                    if source.is_relative_to(ROOT)
                    else str(source),
                    sha256=sha256(source.read_bytes()),
                )
            )
    if len(signatures) != 1:
        raise ValueError("Study mixes source/configuration/hardware environments")
    return dict(
        schema_version=1,
        plan=plan,
        configurations=len(records),
        trials=sum(len(r["trials"]) for r in records),
        sources=sorted(sources, key=lambda s: s["path"]),
        hardware=records[0]["environment"]["processor"],
        compiler=records[0]["native_build"]["compiler"].splitlines()[0],
        results=summarize(records),
    )


def markdown(summary):
    plan = summary["plan"]
    lines = [
        "# Seed-level native learned-index study",
        "",
        f"This separate cohort contains **{summary['configurations']} configurations** and **{summary['trials']} timed algorithm trials**, plus the same number of separate allocation runs. Seeds: {', '.join(map(str, plan['seeds']))}; sizes: {', '.join(map(str, plan['sizes']))}. Each configuration has {plan['trials']} trials, one warmup and {plan['queries']} queries per available workload.",
        "",
        f"Host: {summary['hardware']}; compiler: {summary['compiler']}. The [bounded multiset protocol](native-learned.md), adapters and comparator settings are unchanged. This cohort is kept separate from the earlier seed-42 measurements.",
        "",
        "Trials reuse a seed's input and query sets. We take the median across trials within each seed, then report the median and observed min–max across those seed medians. Seeds receive equal weight. Error bars are descriptive ranges, not confidence intervals. Per-query p95 summaries in the JSON are medians of trial p95 values, not pooled latency percentiles.",
        "",
        "Uniform seeds generate different sampled multisets. Clustered seeds change counts over the same possible 200-key support. Outlier52 seeds change input permutation and queries over the same fixed dense-plus-outlier multiset; these are not independent data distributions. All measurements share one machine and build configuration.",
        "",
        "![Uniform seed-level comparison](figures/learned-seeds/uniform.png)",
        "",
        f"## Results at {max(plan['sizes']):,} input records",
        "",
        "Each cell is median [minimum, maximum] across seed medians. Build includes aggregation/sorting; lookup is hit batch ns/query; heap is retained requested payload bytes and excludes allocator overhead.",
        "",
        "| Distribution | Comparator | Build µs | Hit ns/query | Retained bytes |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for row in summary["results"]:
        if row["n"] != max(plan["sizes"]):
            continue

        def cell(metric, digits):
            v = row["metrics"][metric]
            return f"{v['median']:.{digits}f} [{v['minimum']:.{digits}f}, {v['maximum']:.{digits}f}]"

        lines.append(
            f"| {row['distribution']} | {row['name']} | {cell('build_us', 2)} | {cell('hits_ns', 2)} | {cell('retained_bytes', 0)} |"
        )
    largest = max(plan["sizes"])
    uniform = {
        r["name"]: r["metrics"]
        for r in summary["results"]
        if r["distribution"] == "uniform" and r["n"] == largest
    }
    rnis, hashed = uniform["rnis_counts"], uniform["hash_counts"]
    lines += [
        "",
        "## Observed tradeoffs",
        "",
        f"At {largest:,} uniform input records, RNIS's median hit time across seed medians was {rnis['hits_ns']['median']:.2f} ns/query, compared with {hashed['hits_ns']['median']:.2f} for hash counts. Its build cost was {rnis['build_us']['median']:.2f} versus {hashed['build_us']['median']:.2f} µs, and retained heap was {rnis['retained_bytes']['median']:.0f} versus {hashed['retained_bytes']['median']:.0f} bytes. This measured configuration did not improve on the hash-count reference in those three metrics. The table records other comparators' time/memory tradeoffs without ranking their best tuned implementations.",
        "",
        f"Recorded measurement source: `{plan['source_commit']}`. Configuration order was randomized, but CPU placement, frequency and operating-system activity were not controlled. Differences across seeds mix input/query changes with timing noise; three seed values do not establish statistical significance.",
    ]
    lines += [
        "",
        "## Interpretation limits",
        "",
        "These measurements test sensitivity to seeds and scale under a declared protocol, not novelty or universal superiority. Out-of-range misses mostly exercise the common bounds guard. Raw inputs, per-query samples, trial order and metadata remain archived; skipped workloads remain absent rather than becoming zero timings. RMI, interpolation search trees, broader tuning, additional real datasets and hardware-counter profiling remain open.",
        "",
        "## Reproduce and audit",
        "",
        "```sh",
        "python -m benchmarks.learned_build --fetch --test",
        "python -m benchmarks.learned_study --run --directory /tmp/rnis-learned-seeds",
        "python -m benchmarks.learned_study --audit --directory /tmp/rnis-learned-seeds",
        "python -m benchmarks.learned_study --write",
        "python -m benchmarks.learned_study --check",
        "```",
        "",
        "`--run` refuses to overwrite an existing directory. It uses the recorded, fixed randomized configuration order. `--write` audits the default archived study and regenerates this report, JSON summary and figure manifest. `--check` verifies the full study, summary, report, generator and exported figure hashes without external header downloads. A fresh run has new timings; select its directory explicitly when auditing it. Source and consistency audits cannot authenticate physical clock readings.",
    ]
    return "\n".join(lines) + "\n"


def figures(summary):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    FIGURES.mkdir(parents=True, exist_ok=True)
    fig, axes = plt.subplots(1, 3, figsize=(15, 5), layout="constrained")
    for ax, (metric, label) in zip(
        axes,
        [
            ("build_us", "Build (µs)"),
            ("hits_ns", "Hit batch (ns/query)"),
            ("retained_bytes", "Retained requested heap (bytes)"),
        ],
    ):
        for name in ALGORITHMS:
            rows = sorted(
                [
                    r
                    for r in summary["results"]
                    if r["distribution"] == "uniform" and r["name"] == name
                ],
                key=lambda r: r["n"],
            )
            values = [r["metrics"][metric] for r in rows]
            ax.errorbar(
                [r["n"] for r in rows],
                [v["median"] for v in values],
                yerr=[
                    [v["median"] - v["minimum"] for v in values],
                    [v["maximum"] - v["median"] for v in values],
                ],
                marker="o",
                capsize=3,
                label=name,
            )
        ax.set(xscale="log", yscale="log", xlabel="Input records", ylabel=label)
        ax.grid(alpha=0.25)
    axes[0].legend(fontsize="small")
    fig.suptitle("Uniform: median and min–max across seed medians")
    for suffix in ("png", "svg"):
        fig.savefig(FIGURES / f"uniform.{suffix}", dpi=150)
    plt.close(fig)
    manifest = dict(
        generator_sha256=sha256(Path(__file__).read_bytes()),
        summary_sha256=sha256(SUMMARY.read_bytes()),
        figures={
            p.name: sha256(p.read_bytes()) for p in sorted(FIGURES.glob("uniform.*"))
        },
    )
    (FIGURES / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--run", action="store_true")
    action.add_argument("--write", action="store_true")
    action.add_argument("--check", action="store_true")
    action.add_argument("--audit", action="store_true")
    parser.add_argument("--directory", type=Path, default=DEFAULT_DIRECTORY)
    args = parser.parse_args()
    directory = args.directory.resolve()
    if args.run:
        plan = make_plan()
        plan["source_commit"] = git("rev-parse", "HEAD").decode().strip()
        directory.mkdir(parents=True, exist_ok=False)
        (directory / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
        for i, config in enumerate(plan["experiments"], 1):
            record, payload = run(config)
            path = directory / (filename(config) + ".json")
            path.with_suffix(".input").write_text(payload)
            verify(record, path.with_suffix(".input"))
            path.write_text(json.dumps(record, indent=2) + "\n")
            print(f"{i}/{len(plan['experiments'])}: {path.name}", flush=True)
        return
    summary = load_study(directory)
    if args.audit:
        print(
            f"Audited {summary['configurations']} configurations and {summary['trials']} trials."
        )
        return
    if args.write:
        SUMMARY.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
        REPORT.write_text(markdown(summary))
        figures(summary)
    else:
        if json.loads(SUMMARY.read_text()) != summary or REPORT.read_text() != markdown(
            summary
        ):
            raise ValueError("Study summary/report differs from audited evidence")
        manifest = json.loads((FIGURES / "manifest.json").read_text())
        if manifest["generator_sha256"] != sha256(
            Path(__file__).read_bytes()
        ) or manifest["summary_sha256"] != sha256(SUMMARY.read_bytes()):
            raise ValueError("Figure generator or summary changed")
        if set(manifest["figures"]) != {"uniform.png", "uniform.svg"} or any(
            sha256((FIGURES / name).read_bytes()) != digest
            for name, digest in manifest["figures"].items()
        ):
            raise ValueError("Changed figure export")
    print(
        f"Audited {summary['configurations']} configurations and {summary['trials']} trials; seed-level summary verified."
    )


if __name__ == "__main__":
    main()
