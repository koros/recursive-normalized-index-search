"""Expanded ten-sort comparison, separate from the preserved initial cohort."""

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
from .report import ROOT, sha256, verify_source
from .sorting_bench import ALGORITHMS, PROTOCOL, run, sorting_dataset
from .sorting_references import EXTRA_REFERENCES

NAMES = (*ALGORITHMS, *EXTRA_REFERENCES)
DIRECTORY = ROOT / "benchmarks/results/sorting-comparison"
OUTPUT = ROOT / "docs/sorting-comparison"
FIGURES = ROOT / "docs/figures/sorting-comparison"
LABELS = dict(
    zip(
        NAMES,
        [
            "RNIS baseline",
            "RNIS hybrid",
            "Quick",
            "Merge",
            "Radix",
            "Recursive bucket",
            "Built-in sorted",
            "Heap",
            "Counting",
            "Insertion",
        ],
    )
)


def plan():
    configs = [
        dict(
            n=n,
            distribution=d,
            order=o,
            seed=42,
            trials=3,
            warmup=1,
            timeout=30,
            alpha=1.0,
            max_depth=32,
            algorithms=list(NAMES),
        )
        for d in ("uniform", "duplicates", "adversarial")
        for o in ("random", "ascending", "descending", "nearly_sorted")
        for n in (1000, 10000)
    ]
    random.Random(20261207).shuffle(configs)
    return configs


def filename(config):
    return f"{config['distribution']}-{config['order']}-{config['n']}.json"


def audit(record):
    verify_source(record)
    config = record["config"]
    if (
        config not in plan()
        or record["protocol"] != PROTOCOL
        or record["operation"] != "sorting"
        or record["schema_version"] != 1
    ):
        raise ValueError("Unexpected comparison configuration/protocol")
    values, metadata = sorting_dataset(
        config["n"], config["distribution"], config["seed"], config["order"]
    )
    if record["dataset"] != metadata or record["expected_output_sha256"] != digest(
        sorted(values)
    ):
        raise ValueError("Comparison input/output fingerprint mismatch")
    expected_options = dict(
        alpha=1.0,
        max_depth=32,
        min_partition_size=32,
        max_buckets=65536,
        max_bucket_slots=1000000,
        max_items=100000,
        fallback="timsort",
    )
    if record["sort_config"] != expected_options:
        raise ValueError("Changed sorting options")
    trials = record["trials"]
    if len(trials) != len(NAMES) * config["trials"]:
        raise ValueError("Missing sorting trials")
    for trial in range(config["trials"]):
        group = [r for r in trials if r["trial"] == trial]
        if sorted(r["position"] for r in group) != list(range(len(NAMES))) or {
            r["name"] for r in group
        } != set(NAMES):
            raise ValueError("Duplicate/missing algorithm or invalid trial order")
    for row in trials:
        if row["status"] == "ok":
            metrics = (
                "execution_ns",
                "copy_ns",
                "peak_bytes",
                "retained_bytes",
                "throughput_elements_per_second",
            )
            if any(
                type(row[k]) not in (int, float)
                or not math.isfinite(row[k])
                or row[k] < 0
                for k in metrics
            ):
                raise ValueError("Invalid sorting measurement")
            if (
                row["execution_ns"] <= 0
                or row["peak_bytes"] < row["retained_bytes"]
                or row["correctness"] is not True
                or row["output_sha256"] != record["expected_output_sha256"]
            ):
                raise ValueError("Invalid sorting correctness/timing/memory")
            if not math.isclose(
                row["throughput_elements_per_second"],
                len(values) * 1e9 / row["execution_ns"],
                rel_tol=1e-12,
            ):
                raise ValueError("Inconsistent sorting throughput")
        elif (
            row["status"] not in ("skipped", "timeout")
            or row["execution_ns"] is not None
            or not row["failure_reason"]
        ):
            raise ValueError("Failed experiment cannot be ranked")


def summarize(records):
    rows = []
    for record in records:
        config = record["config"]
        hybrid = {
            r["trial"]: r
            for r in record["trials"]
            if r["name"] == "rnis_hybrid" and r["status"] == "ok"
        }
        for name in NAMES:
            samples = [r for r in record["trials"] if r["name"] == name]
            valid = [r for r in samples if r["status"] == "ok"]
            row = dict(
                distribution=config["distribution"],
                order=config["order"],
                n=config["n"],
                name=name,
                valid_trials=len(valid),
                unavailable_trials=len(samples) - len(valid),
                reasons=sorted(
                    {s["failure_reason"] for s in samples if s["failure_reason"]}
                ),
            )
            for metric in ("execution_ns", "peak_bytes", "retained_bytes"):
                values = [r[metric] for r in valid]
                row[metric] = (
                    dict(
                        median=median(values), minimum=min(values), maximum=max(values)
                    )
                    if values
                    else None
                )
            ratios = [
                r["execution_ns"] / hybrid[r["trial"]]["execution_ns"]
                for r in valid
                if r["trial"] in hybrid
            ]
            row["algorithm_time_over_hybrid"] = (
                dict(median=median(ratios), minimum=min(ratios), maximum=max(ratios))
                if ratios
                else None
            )
            rows.append(row)
    return sorted(
        rows, key=lambda r: (r["distribution"], r["order"], r["n"], r["name"])
    )


def collect(directory):
    paths = sorted(directory.glob("*.json"))
    if {p.name for p in paths} != {filename(c) for c in plan()}:
        raise ValueError("Incomplete or unexpected comparison files")
    records, sources, signatures = [], [], set()
    for path in paths:
        record = json.loads(path.read_text())
        audit(record)
        if path.name != filename(record["config"]):
            raise ValueError("Comparison filename mismatch")
        env = record["environment"]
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
        raise ValueError("Comparison mixes source or hardware environments")
    rows = summarize(records)
    return dict(
        schema_version=1,
        environment=records[0]["environment"],
        sources=sources,
        rows=rows,
        valid_trials=sum(r["valid_trials"] for r in rows),
        unavailable_trials=sum(r["unavailable_trials"] for r in rows),
    )


def sweep(directory, resume=False):
    if directory.exists() and any(directory.iterdir()) and not resume:
        raise FileExistsError("Choose an empty destination or pass --resume")
    directory.mkdir(parents=True, exist_ok=True)
    current = environment()
    for i, config in enumerate(plan(), 1):
        path = directory / filename(config)
        if path.exists():
            record = json.loads(path.read_text())
            audit(record)
            if record["config"] != config or any(
                record["environment"][k] != current[k]
                for k in ("source_sha256", "processor", "platform", "python")
            ):
                raise ValueError("Resume would mix sources or configurations")
            print(f"Kept {path.name}", flush=True)
            continue
        record = run(config)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(record, indent=2) + "\n")
        temporary.replace(path)
        audit(record)
        print(f"{i}/{len(plan())}: {path.name}", flush=True)


def markdown(data):
    env = data["environment"]
    lines = [
        "# RNIS versus eight sorting references",
        "",
        "The ten entries include RNIS baseline and hybrid as separate implementations: RNIS baseline, RNIS hybrid, quick, merge, heap, insertion, dense counting, signed-offset radix, recursive bucket, and production built-in sorted. Thus there are eight external reference algorithms plus the two RNIS variants.",
        "",
        f"Host: {env['processor']}; {env['implementation']} {env['python']}. Source `{env['commit']}`. Seed 42; three trials, one warmup; sizes 1,000 and 10,000; uniform, duplicate-heavy and dense-plus-outlier data; random, ascending, descending and nearly sorted order. All successful outputs match sorted() and preserve the input. Configuration order and per-trial algorithm order are deterministically randomized.",
        "",
        f"There are {data['valid_trials']} valid timed trials and {data['unavailable_trials']} skipped/timeout trials across 24 configurations. Timing, common input copying, traced memory and RNIS diagnostics are separate. The previous seven-entry [sorting cohort](sorting-results.md) is preserved and not pooled with this study.",
        "",
        "![Random-order sorting times](figures/sorting-comparison/time.png)",
        "",
        "![Random-order traced peak memory](figures/sorting-comparison/memory.png)",
        "",
        "Bars show three-trial medians and observed min–max ranges; they are not confidence intervals. Missing combinations have no bars. RNIS is blue, other educational Python references are green, production built-in sorted is black. Native-backed built-in sorted is a production reference, not an isolated same-language algorithm comparison.",
        "",
        "## Random input: 10,000 records",
        "",
        "All times are milliseconds; memory is peak traced Python allocations, excluding existing input, allocator overhead and RSS. The ratio is comparator time / RNIS hybrid time, paired within each trial: greater than one favors RNIS, less than one favors the comparator.",
        "",
        "| Distribution | Sort | Median ms | Peak traced KiB | Time / RNIS hybrid | Valid / unavailable |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for r in data["rows"]:
        if r["order"] != "random" or r["n"] != 10000:
            continue
        t = (
            f"{r['execution_ns']['median'] / 1e6:.3f}"
            if r["execution_ns"]
            else "skipped"
        )
        m = f"{r['peak_bytes']['median'] / 1024:.1f}" if r["peak_bytes"] else "—"
        ratio = (
            f"{r['algorithm_time_over_hybrid']['median']:.3f}"
            if r["algorithm_time_over_hybrid"]
            else "—"
        )
        lines.append(
            f"| {r['distribution']} | {LABELS[r['name']]} | {t} | {m} | {ratio} | {r['valid_trials']} / {r['unavailable_trials']} |"
        )
    lines += [
        "",
        "## Input order sensitivity: 10,000 records",
        "",
        "| Distribution | Order | RNIS hybrid ms | Built-in sorted ms |",
        "| --- | --- | ---: | ---: |",
    ]
    lookup = {
        (r["distribution"], r["order"], r["n"], r["name"]): r for r in data["rows"]
    }
    for d in ("uniform", "duplicates", "adversarial"):
        for o in ("random", "ascending", "descending", "nearly_sorted"):
            a, b = (
                lookup[(d, o, 10000, n)]["execution_ns"]["median"] / 1e6
                for n in ("rnis_hybrid", "sorted_builtin")
            )
            lines.append(f"| {d} | {o} | {a:.3f} | {b:.3f} |")

    def measured(distribution, name, metric="execution_ns", scale=1e6):
        return lookup[(distribution, "random", 10000, name)][metric]["median"] / scale

    lines += [
        "",
        "## Observed tradeoffs",
        "",
        f"For random uniform data at 10,000 records, RNIS hybrid took {measured('uniform', 'rnis_hybrid'):.3f} ms, compared with {measured('uniform', 'radix_python'):.3f} for radix, {measured('uniform', 'bucket_python'):.3f} for recursive bucket and {measured('uniform', 'sorted_builtin'):.3f} for built-in sorted. Its traced peak was {measured('uniform', 'rnis_hybrid', 'peak_bytes', 1024):.1f} KiB versus {measured('uniform', 'heap_python', 'peak_bytes', 1024):.1f} for heap. Time and memory favor different implementations.",
        "",
        f"On duplicate-heavy random data, dense counting took {measured('duplicates', 'counting_python'):.3f} ms versus {measured('duplicates', 'rnis_hybrid'):.3f} for RNIS hybrid. On the huge-outlier random data, RNIS hybrid took {measured('adversarial', 'rnis_hybrid'):.3f} ms versus {measured('adversarial', 'radix_python'):.3f} for radix; dense counting was skipped. These observations reflect declared implementations and resource limits, not a universal ordering of sorting algorithms.",
    ]
    lines += [
        "",
        "## Skips and interpretation",
        "",
        "Insertion sort is limited to n <= 2,000 to avoid impractical quadratic work. Dense counting is limited to min(1,000,000, max(256, 32*n)) count-array entries: the huge-outlier case is intentionally skipped. Radix is limited to 64 byte passes and educational quicksort to 20,000 records. Resource skips are not evidence that an algorithm is mathematically incapable of sorting that input.",
        "",
        "All interfaces return a fresh list. Heap and insertion internally mutate their private copy. These references accept integers only; record stability is tested for RNIS but is not measured for the other references. Dense counting is range-sensitive, radix is key-width-sensitive, and the fixed 100-digit outlier deliberately stresses these differences. Only one seed and one machine are used; finite measurements do not establish asymptotic complexity or universal superiority.",
        "",
        "Reproduce: `python -m benchmarks.sorting_comparison --run --directory /tmp/rnis-comparison`. Resume with `--run --resume` at the same destination and unchanged source/environment. `--write` regenerates the default archived report/CSV/figures; `--check` audits it without matplotlib or external data downloads.",
    ]
    return "\n".join(lines) + "\n"


def csv_text(data):
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(
        [
            "distribution",
            "order",
            "n",
            "algorithm",
            "valid_trials",
            "unavailable_trials",
            "median_ns",
            "minimum_ns",
            "maximum_ns",
            "peak_traced_bytes",
            "algorithm_time_over_hybrid",
            "skip_reasons",
        ]
    )
    for r in data["rows"]:
        t = r["execution_ns"] or {}
        writer.writerow(
            [
                r["distribution"],
                r["order"],
                r["n"],
                r["name"],
                r["valid_trials"],
                r["unavailable_trials"],
                t.get("median"),
                t.get("minimum"),
                t.get("maximum"),
                (r["peak_bytes"] or {}).get("median"),
                (r["algorithm_time_over_hybrid"] or {}).get("median"),
                "; ".join(r["reasons"]),
            ]
        )
    return output.getvalue()


def figures(data):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    FIGURES.mkdir(parents=True, exist_ok=True)
    for metric, filename, unit in [
        ("execution_ns", "time", "Sort time (ms)"),
        ("peak_bytes", "memory", "Peak traced allocations (KiB)"),
    ]:
        factor = 1e6 if metric == "execution_ns" else 1024
        fig, axes = plt.subplots(1, 3, figsize=(17, 6), layout="constrained")
        for ax, d in zip(axes, ("uniform", "duplicates", "adversarial")):
            rows = {
                r["name"]: r
                for r in data["rows"]
                if r["distribution"] == d and r["n"] == 10000 and r["order"] == "random"
            }
            for i, name in enumerate(NAMES):
                value = rows[name][metric]
                if value is None:
                    ax.text(
                        i,
                        0.03,
                        "SKIP",
                        transform=ax.get_xaxis_transform(),
                        ha="center",
                        rotation=90,
                        fontsize=8,
                    )
                    continue
                color = (
                    "#276fbf"
                    if name.startswith("rnis_")
                    else "#333333"
                    if name == "sorted_builtin"
                    else "#33966b"
                )
                ax.bar(
                    i,
                    value["median"] / factor,
                    color=color,
                    yerr=[
                        [(value["median"] - value["minimum"]) / factor],
                        [(value["maximum"] - value["median"]) / factor],
                    ],
                    capsize=2,
                )
            ax.set(title=d, ylabel=unit, yscale="log")
            ax.set_xlim(-0.6, len(NAMES) - 0.4)
            ax.set_xticks(
                range(len(NAMES)),
                [LABELS[n] for n in NAMES],
                rotation=65,
                ha="right",
                fontsize=8,
            )
            ax.grid(axis="y", alpha=0.2)
        axes[0].legend(
            handles=[
                Patch(color="#276fbf", label="RNIS (Python)"),
                Patch(color="#33966b", label="Other Python references"),
                Patch(color="#333333", label="Production built-in"),
            ],
            fontsize=8,
        )
        fig.suptitle("10,000 records, random order, seed 42 — median and trial min–max")
        for suffix in ("png", "svg", "pdf"):
            fig.savefig(FIGURES / f"{filename}.{suffix}", dpi=150)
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
            raise ValueError("Comparison summary/report changed")
        manifest = json.loads((FIGURES / "manifest.json").read_text())
        if (
            manifest["generator_sha256"] != sha256(Path(__file__).read_bytes())
            or manifest["data_sha256"]
            != sha256(OUTPUT.with_suffix(".json").read_bytes())
            or len(manifest["figures"]) != 6
            or any(
                sha256((FIGURES / name).read_bytes()) != digest
                for name, digest in manifest["figures"].items()
            )
        ):
            raise ValueError("Comparison generator, data or figure changed")
    print(
        f"Audited {len(data['sources'])} configurations: {data['valid_trials']} valid and {data['unavailable_trials']} unavailable trials"
    )


if __name__ == "__main__":
    main()
