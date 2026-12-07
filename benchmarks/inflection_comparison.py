"""Inflection V5 in the Python comparison, plus a separate native Node track."""

import argparse
import csv
import io
import json
import math
import os
import random
import subprocess
from pathlib import Path
from statistics import median

from .datasets import digest
from .harness import environment
from .inflection_build import DEFAULT_SOURCE, RUNTIME, build_info, verify_upstream
from .report import ROOT, git, sha256, verify_source
from .sorting_bench import PROTOCOL, run, sorting_dataset
from .sorting_comparison import LABELS as BASE_LABELS
from .sorting_comparison import NAMES as BASE_NAMES
from .sorting_comparison import filename
from .sorting_comparison import plan as base_plan

PORT = "inflection_v5_python_port"
NAMES = (*BASE_NAMES, PORT)
JS_NAMES = tuple(f"inflection_v{i}_javascript" for i in range(1, 6)) + (
    "node_builtin_numeric",
)
LABELS = {**BASE_LABELS, PORT: "Inflection V5 (Python port)"}
DIRECTORY = ROOT / "benchmarks/results/inflection-comparison"
OUTPUT = ROOT / "docs/inflection-comparison"
FIGURES = ROOT / "docs/figures/inflection-comparison"


def plan():
    return [dict(c, algorithms=list(NAMES)) for c in base_plan()]


def native_worker(values, version, build, timeout=30):
    if sha256(RUNTIME.read_bytes()) != build["javascript_sha256"]:
        raise ValueError("Native adapter changed during the study")
    metadata = dict(
        node=build["node_version"], v8=build["v8_version"], memory_bytes=None
    )
    if any(type(v) is not int or abs(v) > 2**53 - 1 for v in values):
        return dict(
            metadata,
            status="skipped",
            execution_ns=None,
            reason="Input outside exact JavaScript safe-integer domain",
        )
    try:
        process = subprocess.run(
            [*build["node_command"], str(RUNTIME), "--worker"],
            input=json.dumps(dict(values=values, version=version, warmup=1)),
            text=True,
            capture_output=True,
            check=True,
            timeout=timeout,
        )
        row = json.loads(process.stdout)
        if row["status"] == "ok":
            output = row.pop("output")
            if output != sorted(values):
                raise ValueError(
                    "Native Inflection output differs from exact integer oracle"
                )
            row["output_sha256"] = digest(output)
        return row
    except subprocess.TimeoutExpired:
        return dict(
            metadata,
            status="timeout",
            execution_ns=None,
            reason="Native worker timeout",
        )
    except subprocess.CalledProcessError as error:
        return dict(
            metadata, status="error", execution_ns=None, reason=error.stderr[-2000:]
        )


def audit(record):
    verify_source(record)
    config, build = record["config"], record["inflection_build"]
    if (
        config not in plan()
        or record["protocol"] != PROTOCOL
        or record["schema_version"] != 1
        or record["operation"] != "sorting"
    ):
        raise ValueError("Changed Inflection comparison protocol/configuration")
    revision = record["environment"]["commit"]
    if build["javascript_file"] != str(RUNTIME.relative_to(ROOT)):
        raise ValueError("Unexpected native adapter path")
    lock_bytes = git("show", f"{revision}:benchmarks/inflection-source.json")
    if build["upstream"] != json.loads(lock_bytes) or build["lock_sha256"] != sha256(
        lock_bytes
    ):
        raise ValueError("Inflection source pin changed")
    if build["javascript_sha256"] != sha256(
        git("show", f"{revision}:{build['javascript_file']}")
    ):
        raise ValueError("Native Inflection adapter differs from recorded source")
    values, metadata = sorting_dataset(
        config["n"], config["distribution"], config["seed"], config["order"]
    )
    expected = digest(sorted(values))
    if record["dataset"] != metadata or record["expected_output_sha256"] != expected:
        raise ValueError("Inflection input/output fingerprint mismatch")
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
        raise ValueError("Changed sorting options")
    for key, names in [("trials", NAMES), ("javascript_trials", JS_NAMES)]:
        rows = record[key]
        if len(rows) != len(names) * config["trials"]:
            raise ValueError("Missing Inflection comparison trials")
        for trial in range(config["trials"]):
            group = [r for r in rows if r["trial"] == trial]
            if {r["name"] for r in group} != set(names) or sorted(
                r["position"] for r in group
            ) != list(range(len(names))):
                raise ValueError("Duplicate/missing algorithm or invalid trial order")
        for row in rows:
            if key == "javascript_trials" and (
                row["node"] != build["node_version"]
                or row["v8"] != build["v8_version"]
                or row["memory_bytes"] is not None
                or any(row.get(k) is not None for k in ("peak_bytes", "retained_bytes"))
            ):
                raise ValueError(
                    "Native runtime metadata mismatch or invented memory result"
                )
            if row["status"] == "ok":
                if (
                    type(row["execution_ns"]) not in (int, float)
                    or not math.isfinite(row["execution_ns"])
                    or row["execution_ns"] <= 0
                    or row["correctness"] is not True
                    or row["output_sha256"] != expected
                ):
                    raise ValueError("Invalid Inflection comparison correctness/timing")
                if (
                    type(row["copy_ns"]) not in (int, float)
                    or not math.isfinite(row["copy_ns"])
                    or row["copy_ns"] < 0
                ):
                    raise ValueError("Invalid input-copy timing")
                if key == "trials":
                    for metric in (
                        "peak_bytes",
                        "retained_bytes",
                        "throughput_elements_per_second",
                    ):
                        if (
                            type(row[metric]) not in (int, float)
                            or not math.isfinite(row[metric])
                            or row[metric] < 0
                        ):
                            raise ValueError(
                                "Invalid Python allocation/throughput measurement"
                            )
                    if row["peak_bytes"] < row["retained_bytes"] or not math.isclose(
                        row["throughput_elements_per_second"],
                        len(values) * 1e9 / row["execution_ns"],
                        rel_tol=1e-12,
                    ):
                        raise ValueError("Inconsistent Python measurement")
            elif (
                row["status"] not in ("skipped", "timeout")
                or row["execution_ns"] is not None
                or not row.get("reason", row.get("failure_reason"))
            ):
                raise ValueError("Failed sort cannot be ranked")


def summary(record, key, names):
    rows = []
    for name in names:
        samples = [r for r in record[key] if r["name"] == name]
        valid = [r for r in samples if r["status"] == "ok"]
        row = dict(
            distribution=record["config"]["distribution"],
            order=record["config"]["order"],
            n=record["dataset"]["n"],
            name=name,
            runtime="Python" if key == "trials" else "Node.js",
            valid_trials=len(valid),
            unavailable_trials=len(samples) - len(valid),
            reasons=sorted(
                {
                    r.get("reason", r.get("failure_reason"))
                    for r in samples
                    if r["status"] != "ok"
                }
            ),
        )
        for metric in ("execution_ns", "peak_bytes", "retained_bytes"):
            data = [r[metric] for r in valid if r.get(metric) is not None]
            row[metric] = (
                dict(median=median(data), minimum=min(data), maximum=max(data))
                if data
                else None
            )
        rows.append(row)
    return rows


def collect(directory):
    paths = sorted(directory.glob("*.json"))
    if {p.name for p in paths} != {filename(c) for c in plan()}:
        raise ValueError("Incomplete Inflection cohort")
    rows, sources, signatures, builds = [], [], set(), set()
    for path in paths:
        record = json.loads(path.read_text())
        audit(record)
        if path.name != filename(record["config"]):
            raise ValueError("Inflection filename mismatch")
        env = record["environment"]
        signatures.add(
            tuple(env[k] for k in ("source_sha256", "processor", "platform", "python"))
        )
        builds.add(json.dumps(record["inflection_build"], sort_keys=True))
        rows += summary(record, "trials", NAMES) + summary(
            record, "javascript_trials", JS_NAMES
        )
        sources.append(
            dict(
                path=str(path.relative_to(ROOT))
                if path.is_relative_to(ROOT)
                else str(path),
                sha256=sha256(path.read_bytes()),
            )
        )
    if len(signatures) != 1 or len(builds) != 1:
        raise ValueError("Mixed source, hardware or Node runtime")
    first = json.loads(paths[0].read_text())
    return dict(
        schema_version=1,
        environment=first["environment"],
        inflection_build=first["inflection_build"],
        sources=sources,
        rows=sorted(
            rows,
            key=lambda r: (
                r["distribution"],
                r["order"],
                r["n"],
                r["runtime"],
                r["name"],
            ),
        ),
    )


def sweep(directory, resume=False):
    if directory.exists() and any(directory.iterdir()) and not resume:
        raise FileExistsError("Use an empty directory or --resume")
    verify_upstream(os.environ.get("RNIS_INFLECTION_SOURCE", str(DEFAULT_SOURCE)))
    build, current = build_info(), environment()
    directory.mkdir(parents=True, exist_ok=True)
    for i, config in enumerate(plan(), 1):
        path = directory / filename(config)
        if path.exists():
            record = json.loads(path.read_text())
            audit(record)
            if (
                record["config"] != config
                or record["inflection_build"] != build
                or any(
                    record["environment"][k] != current[k]
                    for k in ("source_sha256", "processor", "platform", "python")
                )
            ):
                raise ValueError("Resume would mix runtime/source/configuration")
            print(f"Kept {path.name}", flush=True)
            continue
        record = run(config)
        record["inflection_build"] = build
        values, _ = sorting_dataset(
            config["n"], config["distribution"], config["seed"], config["order"]
        )
        rows, rng = [], random.Random(config["seed"] + 91)
        for trial in range(config["trials"]):
            order = list(range(6))
            rng.shuffle(order)
            for position, version in enumerate(order):
                row = native_worker(values, version, build, config["timeout"])
                row.update(
                    name="node_builtin_numeric"
                    if version == 0
                    else f"inflection_v{version}_javascript",
                    trial=trial,
                    position=position,
                )
                rows.append(row)
        record["javascript_trials"] = rows
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(record, indent=2) + "\n")
        temporary.replace(path)
        audit(record)
        print(f"{i}/{len(plan())}: {path.name}", flush=True)


def markdown(data):
    env, build = data["environment"], data["inflection_build"]
    lines = [
        "# Inflection Sort runtime comparison",
        "",
        f"Pinned user-provided source: `{build['upstream']['commit']}` from [InflectionSort](https://github.com/koros/InflectionSort). The original repository remains unchanged. Its animation generator is not timed: derived JavaScript cores remove yields, snapshots and counters, preserving versions 1–5; a faithful trace-free Python port covers default V5. Differential tests check these adaptations against the original source.",
        "",
        f"Host: {env['processor']}; Python {env['python']} ({env['implementation']}); Node {build['node_version']} / V8 {build['v8_version']}. Measurement source `{env['commit']}`. Seed 42, three trials, one warmup, sizes 1,000/10,000, three distributions and four input orders. The Python and Node tracks have separately randomized trial orders and fresh worker processes. No cross-language speedup is attributed to the algorithm.",
        "",
        "![Python comparison](figures/inflection-comparison/python.png)",
        "",
        "## Same-runtime Python comparison: 10,000 random records",
        "",
        "Median milliseconds; all Python references use identical exact integer inputs. Production built-in sorted remains explicitly labeled. Memory is peak traced Python KiB, excluding pre-existing input and allocator overhead; it is not RSS.",
        "",
        "| Distribution | Algorithm | Median ms | Peak traced KiB | Valid / unavailable |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for r in data["rows"]:
        if r["runtime"] != "Python" or r["n"] != 10000 or r["order"] != "random":
            continue
        t = (
            f"{r['execution_ns']['median'] / 1e6:.3f}"
            if r["execution_ns"]
            else "skipped"
        )
        m = f"{r['peak_bytes']['median'] / 1024:.1f}" if r["peak_bytes"] else "—"
        lines.append(
            f"| {r['distribution']} | {LABELS[r['name']]} | {t} | {m} | {r['valid_trials']} / {r['unavailable_trials']} |"
        )
    lookup = {
        (r["distribution"], r["order"], r["n"], r["name"]): r for r in data["rows"]
    }

    def ms(d, o, n, name):
        value = lookup[(d, o, n, name)]["execution_ns"]
        return f"{value['median'] / 1e6:.3f}" if value else "skipped"

    lines += [
        "",
        "## Order sensitivity and native JavaScript side panel",
        "",
        "Python and JavaScript columns are different runtime tracks, not a shared ranking. Native JS uses finite exact safe-integer keys only, and copies, startup, validation and forced GC (via --expose-gc) are outside timing. V8 may still collect during sorting. Python disables GC during its timed pass. Neither runtime has CPU/frequency isolation. Node memory is uncollected (null), never estimated from Python.",
        "",
        "| Distribution | Order | RNIS hybrid Python ms | Inflection V5 Python-port ms | Inflection V5 Node ms | Node built-in numeric ms |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for d in ("uniform", "duplicates", "adversarial"):
        for o in ("random", "ascending", "descending", "nearly_sorted"):
            lines.append(
                f"| {d} | {o} | {ms(d, o, 10000, 'rnis_hybrid')} | {ms(d, o, 10000, PORT)} | {ms(d, o, 10000, 'inflection_v5_javascript')} | {ms(d, o, 10000, 'node_builtin_numeric')} |"
            )
    lines += [
        "",
        "![Native JavaScript versions](figures/inflection-comparison/node.png)",
        "",
        "## All native versions: 1,000 random safe-integer records",
        "",
        "| Version | Uniform ms | Duplicate-heavy ms |",
        "| --- | ---: | ---: |",
    ]
    for version in range(1, 6):
        name = f"inflection_v{version}_javascript"
        lines.append(
            f"| Inflection V{version} | {ms('uniform', 'random', 1000, name)} | {ms('duplicates', 'random', 1000, name)} |"
        )
    lines += [
        f"| Node built-in numeric | {ms('uniform', 'random', 1000, 'node_builtin_numeric')} | {ms('duplicates', 'random', 1000, 'node_builtin_numeric')} |",
        "",
        "## Observed runtime tradeoff",
        "",
        f"In this cohort's random uniform case, the Python V5 port took {ms('uniform', 'random', 10000, PORT)} ms versus {ms('uniform', 'random', 10000, 'rnis_hybrid')} ms for RNIS hybrid. For ascending uniform input, it took {ms('uniform', 'ascending', 10000, PORT)} ms versus {ms('uniform', 'ascending', 10000, 'rnis_hybrid')} ms. Inflection benefits from detecting an already ordered run; RNIS does not use that fast path.",
        "",
        "Descending input is not always one strict descending run: equal neighboring keys stop that run to preserve tie order. The sampled uniform and duplicate-heavy inputs contain repeated keys, so descending order can still require tournament merging. The unique-key descending outlier case takes the Python port's single-run reversal path. This distinction follows the supplied source, rather than silently changing its stability policy.",
        "",
        f"In the separate Node random-uniform case, trace-free V5 took {ms('uniform', 'random', 10000, 'inflection_v5_javascript')} ms versus {ms('uniform', 'random', 10000, 'node_builtin_numeric')} ms for Node's built-in numeric sort. These are Node-specific measurements, not speedups over Python RNIS.",
        "",
        "## Scope, guards and reproducibility",
        "",
        "The huge 10**100 outlier is outside exact JS safe integers; all Node variants explicitly skip that unchanged dataset. Python V5 still sorts it exactly. Native V1 is capped at 2,000 items because its repeated prefix merge can be quadratic. Existing counting/insertion/radix/quick resource guards remain in place. Skips are absent from plots, not zero times. Record stability is not measured by the integer-only ports.",
        "",
        "Inflection's run detection can benefit from ordered input; random runs require tournament merging. The Python port is a reference adaptation, not original-JavaScript performance. Timings retain one warmup, so Node JIT warmup/deoptimization and three-trial variation limit conclusions. Error bars are observed trial min–max, not confidence intervals; one seed does not establish universal superiority. Prior sorting cohorts remain untouched and are not pooled into this new cohort.",
        "",
        "```sh",
        "RNIS_INFLECTION_SOURCE=/path/to/InflectionSort python -m benchmarks.inflection_comparison --run --directory /tmp/inflection-comparison",
        "python -m benchmarks.inflection_comparison --write",
        "python -m benchmarks.inflection_comparison --check",
        "```",
        "",
        "`--run --resume` reuses complete records only with identical configuration, source and runtime metadata. Set RNIS_NODE to an explicit Node >=20 executable. Fresh reproduction requires the upstream checkout at the pinned commit; ordinary pytest never downloads it. Audits verify Python source, the explicit JS adapter hash, source lock, regenerated inputs and output checksums; they cannot authenticate clock readings. Original-source parity is mandatory in the dedicated CI job.",
    ]
    return "\n".join(lines) + "\n"


def csv_text(data):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(
        [
            "distribution",
            "order",
            "n",
            "runtime",
            "algorithm",
            "valid_trials",
            "unavailable_trials",
            "median_ns",
            "minimum_ns",
            "maximum_ns",
            "peak_traced_python_bytes",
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
                r["runtime"],
                r["name"],
                r["valid_trials"],
                r["unavailable_trials"],
                t.get("median"),
                t.get("minimum"),
                t.get("maximum"),
                (r["peak_bytes"] or {}).get("median"),
                "; ".join(r["reasons"]),
            ]
        )
    return out.getvalue()


def figures(data):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    FIGURES.mkdir(parents=True, exist_ok=True)
    orders = ("random", "ascending", "descending", "nearly_sorted")

    def draw(ax, d, n, names):
        for color_index, (name, label) in enumerate(names):
            rows = [
                next(
                    r
                    for r in data["rows"]
                    if r["distribution"] == d
                    and r["order"] == o
                    and r["n"] == n
                    and r["name"] == name
                )
                for o in orders
            ]
            present = [
                (i, r["execution_ns"]) for i, r in enumerate(rows) if r["execution_ns"]
            ]
            if not present:
                continue
            ax.errorbar(
                [i for i, v in present],
                [v["median"] / 1e6 for i, v in present],
                yerr=[
                    [(v["median"] - v["minimum"]) / 1e6 for i, v in present],
                    [(v["maximum"] - v["median"]) / 1e6 for i, v in present],
                ],
                marker="o",
                capsize=3,
                label=label,
                color=f"C{color_index}",
            )
        ax.set(title=f"{d}, n={n:,}", ylabel="Sort time (ms)", yscale="log")
        ax.set_xticks(
            range(4),
            ["random", "ascending", "descending", "nearly sorted"],
            rotation=20,
        )
        ax.grid(alpha=0.2)

    fig, axes = plt.subplots(1, 3, figsize=(15, 5), layout="constrained")
    for ax, d in zip(axes, ("uniform", "duplicates", "adversarial")):
        draw(
            ax,
            d,
            10000,
            [
                ("rnis_hybrid", "RNIS hybrid (Python)"),
                (PORT, "Inflection V5 (Python port)"),
                ("sorted_builtin", "Production built-in sorted"),
            ],
        )
    axes[0].legend(fontsize=8)
    fig.suptitle("Same-runtime Python track — seed 42, median and trial min–max")
    for ext in ("png", "svg", "pdf"):
        fig.savefig(FIGURES / f"python.{ext}", dpi=150)
    plt.close(fig)
    fig, axes = plt.subplots(2, 2, figsize=(13, 9), layout="constrained")
    for ax, (d, n) in zip(
        axes.flat, [(d, n) for n in (1000, 10000) for d in ("uniform", "duplicates")]
    ):
        draw(
            ax,
            d,
            n,
            [(f"inflection_v{i}_javascript", f"Inflection V{i}") for i in range(1, 6)]
            + [("node_builtin_numeric", "Node built-in numeric")],
        )
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside lower center", ncol=3, fontsize=8)
    fig.suptitle(
        "Separate native Node track — no animation snapshots; V1 n>2,000 skipped"
    )
    for ext in ("png", "svg", "pdf"):
        fig.savefig(FIGURES / f"node.{ext}", dpi=150)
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
            raise ValueError("Inflection report/summary changed")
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
            raise ValueError("Inflection figure/generator changed")
    counts = {
        runtime: sum(r["valid_trials"] for r in data["rows"] if r["runtime"] == runtime)
        for runtime in ("Python", "Node.js")
    }
    print(
        f"Audited {len(data['sources'])} Inflection configurations; valid trials: {counts}"
    )


if __name__ == "__main__":
    main()
