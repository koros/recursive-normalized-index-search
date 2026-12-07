"""Audit sorting data and generate static PNG/SVG/PDF, CSV, Markdown and HTML."""

import argparse
import csv
import html
import io
import json
import math
from pathlib import Path
from statistics import median

from .datasets import digest
from .report import ROOT, sha256, verify_source
from .sorting_bench import ALGORITHMS, PROTOCOL, sorting_dataset

OUTPUT = ROOT / "docs/sorting-results"
FIGURES = ROOT / "docs/figures/sorting"


def collect(paths):
    rows, sources, signatures = [], [], set()
    for path in sorted(paths):
        record = json.loads(path.read_text())
        verify_source(record)
        if record["schema_version"] != 1 or record["operation"] != "sorting":
            raise ValueError("Unsupported sorting schema")
        if record["protocol"] != PROTOCOL:
            raise ValueError("Unsupported sorting protocol")
        config = record["config"]
        values, metadata = sorting_dataset(
            config["n"], config["distribution"], config["seed"], config["order"]
        )
        if record["dataset"] != metadata or record["expected_output_sha256"] != digest(
            sorted(values)
        ):
            raise ValueError("Sorting dataset/output fingerprint mismatch")
        env = record["environment"]
        signatures.add(
            tuple(env[k] for k in ("source_sha256", "processor", "platform", "python"))
            + (
                config["order"],
                config["seed"],
                config["trials"],
                config["warmup"],
                json.dumps(record["sort_config"], sort_keys=True),
            )
        )
        trials = record["trials"]
        if len(trials) != len(ALGORITHMS) * config["trials"] or {
            r["name"] for r in trials
        } != set(ALGORITHMS):
            raise ValueError("Missing/unexpected sorting trials")
        for trial in range(config["trials"]):
            group = [r for r in trials if r["trial"] == trial]
            if sorted(r["position"] for r in group) != list(range(len(ALGORITHMS))) or {
                r["name"] for r in group
            } != set(ALGORITHMS):
                raise ValueError("Invalid algorithm order")
        for name in ALGORITHMS:
            samples = [r for r in trials if r["name"] == name]
            valid = []
            for sample in samples:
                if sample["status"] == "ok":
                    if any(
                        type(sample[k]) not in (int, float)
                        or not math.isfinite(sample[k])
                        or sample[k] < 0
                        for k in (
                            "execution_ns",
                            "copy_ns",
                            "peak_bytes",
                            "retained_bytes",
                            "throughput_elements_per_second",
                        )
                    ):
                        raise ValueError("Invalid/nonfinite measurement")
                    if (
                        sample["correctness"] is not True
                        or sample["output_sha256"] != record["expected_output_sha256"]
                        or sample["execution_ns"] <= 0
                        or not 0 <= sample["retained_bytes"] <= sample["peak_bytes"]
                    ):
                        raise ValueError("Invalid sorting measurement")
                    if (
                        abs(
                            sample["throughput_elements_per_second"]
                            - len(values) * 1e9 / sample["execution_ns"]
                        )
                        > 1e-6
                    ):
                        raise ValueError("Inconsistent throughput")
                    valid.append(sample)
                elif (
                    sample["status"] not in ("skipped", "timeout")
                    or sample["execution_ns"] is not None
                    or not sample["failure_reason"]
                ):
                    raise ValueError("Failed/unsupported experiment cannot be ranked")
            row = dict(
                distribution=config["distribution"],
                n=len(values),
                name=name,
                track=samples[0]["track"],
                valid_trials=len(valid),
                unavailable_trials=len(samples) - len(valid),
                reasons=sorted(
                    {s["failure_reason"] for s in samples if s["failure_reason"]}
                ),
            )
            for metric in (
                "execution_ns",
                "peak_bytes",
                "retained_bytes",
                "throughput_elements_per_second",
            ):
                data = [s[metric] for s in valid]
                row[metric] = (
                    dict(median=median(data), minimum=min(data), maximum=max(data))
                    if data
                    else None
                )
            baseline = {
                r["trial"]: r
                for r in trials
                if r["name"] == "sorted_builtin" and r["status"] == "ok"
            }
            ratios = [
                baseline[r["trial"]]["execution_ns"] / r["execution_ns"]
                for r in valid
                if r["trial"] in baseline
            ]
            row["speedup_vs_sorted_builtin"] = (
                dict(median=median(ratios), minimum=min(ratios), maximum=max(ratios))
                if ratios
                else None
            )
            rows.append(row)
        sources.append(
            dict(
                path=str(path.relative_to(ROOT))
                if path.is_relative_to(ROOT)
                else str(path),
                sha256=sha256(path.read_bytes()),
            )
        )
    if len(signatures) != 1:
        raise ValueError(
            "Cannot mix sorting sources, hardware or protocol configurations"
        )
    if len({(r["distribution"], r["n"], r["name"]) for r in rows}) != len(rows):
        raise ValueError("Duplicate sorting configurations")
    first = json.loads(sorted(paths)[0].read_text())
    return dict(
        schema_version=1,
        sources=sources,
        environment=first["environment"],
        protocol=first["protocol"],
        rows=rows,
    )


def markdown(data):
    env = data["environment"]
    lines = [
        "# Initial RNIS-Sort measurements",
        "",
        f"Host: {env['processor']}; Python {env['python']} ({env['implementation']}). Source: `{env['commit']}`. Six distributions, sizes 100 and 1,000, seed 42, three trials and one warmup per sort. These are small integration measurements, not publication-quality evidence or independent seeds.",
        "",
        "Track A contains educational Python RNIS baseline/hybrid, three-way quicksort, bottom-up merge sort, signed-offset LSD radix and the pre-existing generic recursive bucket sort. Track B is Python's production built-in `sorted()`. Python-versus-native execution does not isolate algorithmic efficiency. No Flashsort, Proxmap, learned-sort, flat or GPU implementation is claimed.",
        "",
        "Copies are separately timed; key validation/decorating and algorithm-internal allocations remain inside sort time. Correctness checks and data generation are untimed. Each subprocess separately measures tracemalloc memory and instrumented RNIS execution. Traced Python allocations exclude pre-existing input and allocator overhead; these are not RSS. Unknown comparison/allocation/cache counts are null. Timeouts/guards are absent from rankings, never zero.",
        "",
        "![Sorting execution time](figures/sorting/time.png)",
        "",
        "![Linear sorting time](figures/sorting/time-linear.png)",
        "",
        "![Sorting throughput](figures/sorting/throughput.png)",
        "",
        "![Speedup relative to built-in sorted](figures/sorting/speedup.png)",
        "",
        "Speedup is built-in sorted time divided by algorithm time, paired within each trial; values above one favor the algorithm. The production/native implementation difference remains a confound, not an isolated algorithm comparison.",
        "",
        "![Traced peak memory](figures/sorting/memory.png)",
        "",
        "Figures show trial medians with observed min–max, not confidence intervals. Every output matched `sorted()` outside timing and input mutation was checked. All implementations return a new list; RNIS stable record semantics are tested separately. The integer-only reference APIs do not establish record stability.",
        "",
        "| Distribution | Algorithm | Track | n | Median ms | Peak traced bytes | Valid / unavailable trials |",
        "| --- | --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for row in data["rows"]:
        if row["n"] != 1000:
            continue
        timing = (
            f"{row['execution_ns']['median'] / 1e6:.4f}"
            if row["execution_ns"]
            else "unavailable"
        )
        memory = (
            str(int(row["peak_bytes"]["median"]))
            if row["peak_bytes"]
            else "unavailable"
        )
        lines.append(
            f"| {row['distribution']} | {row['name']} | {row['track']} | {row['n']} | {timing} | {memory} | {row['valid_trials']} / {row['unavailable_trials']} |"
        )
    lookup = {(r["distribution"], r["n"], r["name"]): r for r in data["rows"]}
    comparisons = [
        (r, lookup[(r["distribution"], r["n"], "sorted_builtin")])
        for r in data["rows"]
        if r["name"] == "rnis_hybrid" and r["execution_ns"]
    ]
    slower = sum(
        r["execution_ns"]["median"] > b["execution_ns"]["median"]
        for r, b in comparisons
        if b["execution_ns"]
    )
    lines += [
        "",
        "## Observations",
        "",
        f"The RNIS hybrid had a slower median than production built-in sorted in {slower} of {len(comparisons)} configurations. This negative result includes interpreter and API-contract costs. The allocating generic bucket comparator is also retained because the algorithms overlap; the RNIS name does not imply an advantage over that reference. Timing variation is visible in the raw trials and error bars; one seed and three repetitions do not establish statistical significance.",
        "",
        "![Theoretical reference functions](figures/sorting/theory.png)",
        "",
        "Theoretical curves are dimensionless growth functions normalized at n=4, not milliseconds, measured operation counts or claims about RNIS complexity. Finite timing curves do not prove asymptotic bounds.",
    ]
    lines += [
        "",
        "## Limits and reproduction",
        "",
        "The allocating RNIS baseline is a stable recursive distribution/bucket sort with explicit guards. Hybrid uses built-in stable sorting locally by default. Its behavior therefore overlaps the bucket-sort reference and its fallback; the name does not establish novelty. A pure baseline guard produces a skip, whereas hybrid falls back. Allocation factor, input order, native tuning, more distributions, independent seeds and larger-scale studies remain future work in the Phase II roadmap.",
        "",
        "```sh",
        "python -m benchmarks.sorting_sweep --output-dir /tmp/rnis-sorting",
        "python -m benchmarks.sorting_report --write",
        "python -m benchmarks.sorting_report --check",
        "```",
        "",
        "`--resume` on the sweep reuses complete files only when configuration, source fingerprint and environment match. Hard process-memory limits are not implemented; the API bounds input count and cumulative bucket headers, and workers have timeouts. See [sorting API and bounds](sorting.md) and [Phase II assessment](phase2-assessment.md). The source audit verifies committed source bytes and regenerated inputs; it cannot authenticate physical clock readings.",
    ]
    return "\n".join(lines) + "\n"


def csv_text(data):
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "distribution",
            "n",
            "algorithm",
            "track",
            "valid_trials",
            "unavailable_trials",
            "median_ns",
            "minimum_ns",
            "maximum_ns",
            "peak_traced_bytes",
        ]
    )
    for r in data["rows"]:
        t = r["execution_ns"] or {}
        writer.writerow(
            [
                r["distribution"],
                r["n"],
                r["name"],
                r["track"],
                r["valid_trials"],
                r["unavailable_trials"],
                t.get("median"),
                t.get("minimum"),
                t.get("maximum"),
                (r["peak_bytes"] or {}).get("median"),
            ]
        )
    return output.getvalue()


def figures(data):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    FIGURES.mkdir(parents=True, exist_ok=True)
    for metric, filename, label in [
        ("execution_ns", "time", "Sorting time (ns)"),
        ("peak_bytes", "memory", "Peak traced allocations (bytes)"),
        ("execution_ns", "time-linear", "Sorting time (ns; linear axes)"),
        ("throughput_elements_per_second", "throughput", "Throughput (elements/s)"),
        (
            "speedup_vs_sorted_builtin",
            "speedup",
            "Speedup: sorted time / algorithm time",
        ),
    ]:
        fig, axes = plt.subplots(2, 3, figsize=(15, 9), layout="constrained")
        for ax, distribution in zip(
            axes.flat, sorted({r["distribution"] for r in data["rows"]})
        ):
            for name in ALGORITHMS:
                rows = sorted(
                    [
                        r
                        for r in data["rows"]
                        if r["distribution"] == distribution
                        and r["name"] == name
                        and r[metric]
                    ],
                    key=lambda r: r["n"],
                )
                v = [r[metric] for r in rows]
                ax.errorbar(
                    [r["n"] for r in rows],
                    [x["median"] for x in v],
                    yerr=[
                        [x["median"] - x["minimum"] for x in v],
                        [x["maximum"] - x["median"] for x in v],
                    ],
                    marker="o",
                    capsize=3,
                    label=name,
                    linestyle="--" if name == "sorted_builtin" else "-",
                )
            ax.set(
                title=distribution,
                xlabel="Input records",
                ylabel=label,
                xscale="linear" if filename == "time-linear" else "log",
                yscale="linear" if filename in ("time-linear", "speedup") else "log",
            )
            ax.grid(alpha=0.2)
        axes[0, 0].legend(fontsize="small")
        fig.suptitle(
            "Educational Python references + labeled production sorted(); seed 42, 3 trials"
        )
        for extension in ("png", "svg", "pdf"):
            fig.savefig(FIGURES / f"{filename}.{extension}", dpi=150)
        plt.close(fig)
    xs = [4 * 2 ** (i / 4) for i in range(81)]
    functions = [
        ("O(1)", lambda n: 1),
        ("O(log log n)", lambda n: math.log2(math.log2(n))),
        ("O(log n)", math.log2),
        ("O(n)", lambda n: n),
        ("O(n log n)", lambda n: n * math.log2(n)),
        ("O(n²)", lambda n: n * n),
    ]
    fig, ax = plt.subplots(figsize=(9, 5), layout="constrained")
    for label, function in functions:
        ax.plot(xs, [function(n) / function(4) for n in xs], label=label)
    ax.set(
        xscale="log",
        yscale="log",
        xlabel="n (dimensionless)",
        ylabel="g(n) / g(4) (dimensionless)",
        title="Theoretical reference functions — no measured timings",
    )
    ax.grid(alpha=0.2)
    ax.legend()
    for extension in ("png", "svg", "pdf"):
        fig.savefig(FIGURES / f"theory.{extension}", dpi=150)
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--directory", type=Path, default=ROOT / "benchmarks/results/sorting"
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--write", action="store_true")
    action.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    data = collect(sorted(args.directory.resolve().glob("*.json")))
    text = markdown(data)
    html_text = (
        '<!doctype html><meta charset="utf-8"><title>RNIS sorting research</title><h1>RNIS-Sort initial measurements</h1><p>Seed 42, three trials; see Markdown and CSV for full protocol.</p><img width="100%" src="figures/sorting/time.png" alt="Sorting times"><img width="100%" src="figures/sorting/memory.png" alt="Traced memory"><pre>'
        + html.escape(text)
        + "</pre>"
    )
    if args.write:
        OUTPUT.with_suffix(".json").write_text(json.dumps(data, indent=2) + "\n")
        OUTPUT.with_suffix(".md").write_text(text)
        OUTPUT.with_suffix(".csv").write_text(csv_text(data))
        OUTPUT.with_suffix(".html").write_text(html_text)
        figures(data)
    else:
        if (
            json.loads(OUTPUT.with_suffix(".json").read_text()) != data
            or OUTPUT.with_suffix(".md").read_text() != text
            or OUTPUT.with_suffix(".csv").read_bytes() != csv_text(data).encode()
            or OUTPUT.with_suffix(".html").read_text() != html_text
        ):
            raise ValueError("Sorting summary/report/export changed")
        manifest = json.loads((FIGURES / "manifest.json").read_text())
        if (
            manifest["generator_sha256"] != sha256(Path(__file__).read_bytes())
            or manifest["data_sha256"]
            != sha256(OUTPUT.with_suffix(".json").read_bytes())
            or len(manifest["figures"]) != 18
            or any(
                sha256((FIGURES / name).read_bytes()) != digest
                for name, digest in manifest["figures"].items()
            )
        ):
            raise ValueError("Sorting generator, data or figures changed")
    print(
        f"Audited {len(data['sources'])} sorting configurations and {sum(r['valid_trials'] for r in data['rows'])} valid trials"
    )


if __name__ == "__main__":
    main()
