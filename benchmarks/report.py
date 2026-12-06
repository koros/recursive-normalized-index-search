"""Audit archived evidence and regenerate the research report's numerical exhibits."""

import argparse
import hashlib
import json
import math
import re
import subprocess
from functools import lru_cache
from pathlib import Path
from statistics import median

from .datasets import DEFAULT_TIMESTAMPS, dataset, digest, workloads
from .native_profile import parse_profile

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs/research-report.md"
DATA = ROOT / "docs/research-results.json"
BEGIN = "<!-- BEGIN GENERATED RESULTS -->"
END = "<!-- END GENERATED RESULTS -->"


def sha256(payload):
    return hashlib.sha256(payload).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


@lru_cache(maxsize=None)
def revision_digest(commit, native=False):
    if not re.fullmatch("[0-9a-f]{40}", commit):
        raise ValueError("Expected a full Git revision")
    names = git("ls-tree", "-r", "--name-only", commit).decode().splitlines()
    if native:
        selected = sorted(
            p for p in names if p.startswith("native/") and "build" not in Path(p).parts
        )
    else:
        selected = [
            p
            for folder in ["benchmarks", "src/rnis"]
            for p in sorted(names)
            if str(Path(p).parent) == folder and p.endswith(".py")
        ]
    digest = hashlib.sha256()
    for name in selected:
        digest.update(name.encode())
        digest.update(git("show", f"{commit}:{name}"))
    return digest.hexdigest()


def verify_source(record):
    commit = record["environment"]["commit"]
    expected = revision_digest(commit)
    if "native_build" in record:
        build = record["native_build"]
        native = revision_digest(commit, native=True)
        if native != build["native_source_sha256"]:
            raise ValueError("Native source differs from recorded revision")
        expected = sha256(
            (
                expected
                + native
                + json.dumps(build["flags"])
                + build["compiler"]
                + json.dumps(build["command"])
            ).encode()
        )
    if expected != record["environment"]["source_sha256"]:
        raise ValueError("Source fingerprint differs from recorded revision")


def verify_workloads(record, native_input=None):
    if native_input is None:
        config = record["config"]
        values, _ = dataset(
            config["n"], config["distribution"], config["seed"], DEFAULT_TIMESTAMPS
        )
        queries = workloads(values, config["queries"], config["seed"] + 1)
    else:
        tokens = iter(map(int, native_input.read_text().split()))

        def sequence():
            count = next(tokens)
            if count < 0:
                raise ValueError("Negative native input size")
            return [next(tokens) for _ in range(count)]

        try:
            values = sequence()
            queries = {
                kind: sequence()
                for kind in ["hits", "out_of_range_misses", "in_range_misses"]
            }
            if next(tokens, None) is not None:
                raise ValueError("Trailing native input values")
        except StopIteration as error:
            raise ValueError("Truncated native input") from error
    if (
        len(values) != record["dataset"]["n"]
        or digest(values) != record["dataset"]["values_sha256"]
    ):
        raise ValueError("Dataset regeneration/input fingerprint mismatch")
    present = set(values)
    if len(present) != record["dataset"]["distinct_n"]:
        raise ValueError("Incorrect distinct-key metadata")
    for kind, keys in queries.items():
        expected = record["workloads"][kind]
        if len(keys) != expected["count"] or digest(keys) != expected["sha256"]:
            raise ValueError("Workload regeneration/input fingerprint mismatch")
        if any((key in present) != (kind == "hits") for key in keys):
            raise ValueError("Incorrect archived workload label")


def verify_measurements(record):
    def require(condition, message):
        if not condition:
            raise ValueError(message)

    def nonnegative(value):
        return type(value) in (int, float) and math.isfinite(value) and value >= 0

    trials = record["config"]["trials"]
    for name, allocations in record["allocations"].items():
        rows = [r for r in record["trials"] if r["name"] == name]
        require(
            sorted(r["trial"] for r in rows) == list(range(trials)),
            "Missing/duplicate algorithm trial",
        )
        require(len(allocations) == trials, "Missing allocation trial")
        for sample in allocations:
            require(
                nonnegative(sample["retained_bytes"])
                and nonnegative(sample["peak_bytes"])
                and sample["peak_bytes"] >= sample["retained_bytes"],
                "Invalid allocation measurement",
            )
        for row in rows:
            require(
                set(row["lookups"]) == set(record["workloads"]),
                "Missing/unexpected workload result",
            )
            require(nonnegative(row["build_ns"]), "Invalid build time")
            for kind, result in row["lookups"].items():
                count = record["workloads"][kind]["count"]
                if "skipped" in result:
                    require(count == 0, "Skipped a nonempty workload")
                    continue
                require(result["queries"] == count > 0, "Incorrect timed query count")
                require(
                    result["hits"] == (count if kind == "hits" else 0),
                    "Incorrect timed hit count",
                )
                require(
                    nonnegative(result["batch_ns"])
                    and nonnegative(result["batch_ns_per_query"]),
                    "Invalid batch time",
                )
                require(
                    math.isclose(
                        result["batch_ns_per_query"],
                        result["batch_ns"] / count,
                        rel_tol=1e-12,
                    ),
                    "Inconsistent batch average",
                )
                samples = result["latency_samples_ns"]
                require(
                    len(samples) == count and all(nonnegative(x) for x in samples),
                    "Invalid latency samples",
                )
                ordered = sorted(samples)
                for percentile in (50, 95, 99):
                    expected = ordered[math.ceil(count * percentile / 100) - 1]
                    require(
                        result["latency_ns"][f"p{percentile}"] == expected,
                        "Inconsistent latency percentile",
                    )
    require(
        len(record["trials"]) == len(record["allocations"]) * trials,
        "Unexpected trial rows",
    )


def measurement(record, name):
    rows = [row for row in record["trials"] if row["name"] == name]
    if not rows:
        raise ValueError(f"Missing algorithm: {name}")

    def summary(values):
        return dict(median=median(values), minimum=min(values), maximum=max(values))

    return dict(
        name=name,
        build_us=summary([row["build_ns"] / 1000 for row in rows]),
        hit_ns=summary([row["lookups"]["hits"]["batch_ns_per_query"] for row in rows]),
        retained_bytes=summary(
            [row["retained_bytes"] for row in record["allocations"][name]]
        ),
        depth=rows[0]["stats"]["depth"] if rows[0]["stats"] else None,
    )


def evidence():
    sources, records = [], {}
    tracked = set(git("ls-files").decode().splitlines())

    def include(path):
        relative = str(path.relative_to(ROOT))
        if relative not in tracked:
            raise ValueError(f"Untracked evidence is excluded: {relative}")
        if path.read_bytes() != git("show", f"HEAD:{relative}"):
            raise ValueError(f"Uncommitted evidence is excluded: {relative}")
        sources.append(dict(path=relative, sha256=sha256(path.read_bytes())))

    for folder, expected_count in [
        ("smoke", 6),
        ("adaptive", 10),
        ("native/default", 8),
        ("native/small-fallback", 2),
    ]:
        paths = sorted(
            path
            for path in (ROOT / "benchmarks/results" / folder).glob("*.json")
            if str(path.relative_to(ROOT)) in tracked
        )
        if len(paths) != expected_count:
            raise ValueError(
                f"Expected {expected_count} committed experiments in {folder}"
            )
        for path in paths:
            record = json.loads(path.read_text())
            label, requested_n = path.stem.rsplit("-", 1)
            if (
                label != record["config"]["distribution"]
                or int(requested_n) != record["config"]["n"]
            ):
                raise ValueError("Experiment filename/configuration mismatch")
            for field, expected in [
                ("seed", 42),
                ("trials", 3),
                ("queries", 100),
                ("warmup", 1),
            ]:
                if record["config"][field] != expected:
                    raise ValueError(f"Report v1 expects {field}={expected}")
            verify_source(record)
            verify_measurements(record)
            include(path)
            if "native_build" in record:
                input_path = path.with_suffix(".input")
                if sha256(input_path.read_bytes()) != record["input_sha256"]:
                    raise ValueError(f"Changed native input: {input_path}")
                include(input_path)
                verify_workloads(record, input_path)
            else:
                verify_workloads(record)
            records[f"{folder}/{path.stem}"] = record
    caches = {}
    for folder in ["cache", "cache-small"]:
        path = ROOT / "benchmarks/results/native" / folder / "manifest.json"
        record = json.loads(path.read_text())
        verify_source(record)
        if (
            revision_digest(record["environment"]["commit"], native=True)
            != record["native_source_sha256"]
        ):
            raise ValueError("Profile native source differs from recorded revision")
        if sha256((ROOT / record["input_file"]).read_bytes()) != record["input_sha256"]:
            raise ValueError("Changed profiling input")
        include(path)
        for profile in record["profiles"]:
            raw = ROOT / profile["profile"]
            if parse_profile(raw) != profile["events"]:
                raise ValueError(f"Profile totals differ from manifest: {raw}")
            include(raw)
        caches[folder] = record
    provenance = ROOT / "benchmarks/data/usgs-2024-01-01.provenance.json"
    snapshot = provenance.with_name("usgs-2024-01-01.geojson")
    manifest = json.loads(provenance.read_text())
    if sha256(snapshot.read_bytes()) != manifest["sha256"]:
        raise ValueError("Changed real-data snapshot")
    include(provenance)
    include(snapshot)
    native = records["native/default/uniform-10000"]
    result = dict(
        schema_version=1,
        configurations=len(records),
        algorithm_trials=sum(len(r["trials"]) for r in records.values()),
        profiles=sum(len(r["profiles"]) for r in caches.values()),
        sources=sorted(sources, key=lambda s: s["path"]),
        measurement_revisions=sorted(
            {r["environment"]["commit"] for r in records.values()}
        ),
        native_uniform=[
            measurement(native, name)
            for name in ["rnis_binary", "sorted_binary", "hash_set"]
        ],
        small_fallback=[
            measurement(records["native/small-fallback/sequential-32"], name)
            for name in ["rnis_binary", "rnis_scalar_small", "rnis_simd_small"]
        ],
        adaptive=[
            dict(
                distribution=distribution,
                **measurement(records[f"adaptive/{distribution}-300"], name),
            )
            for distribution in [
                "uniform",
                "exponential",
                "clustered",
                "adversarial",
                "timestamps",
            ]
            for name in ["rnis", "rnis_adaptive"]
        ],
        cache=[
            dict(
                name=p["name"],
                instructions=p["events"]["Ir"],
                data_misses=p["events"]["D1mr"] + p["events"]["D1mw"],
                branch_misses=p["events"]["Bcm"] + p["events"]["Bim"],
            )
            for p in caches["cache"]["profiles"]
        ],
        hardware=native["environment"]["processor"],
        native_compiler=native["native_build"]["compiler"].splitlines()[0],
        timestamp_records=manifest["records"],
    )
    return result


def generated_markdown(data):
    lines = [
        BEGIN,
        "",
        f"The evidence audit covers **{data['configurations']} committed configurations**, "
        f"**{data['algorithm_trials']} algorithm trials**, and **{data['profiles']} simulated profiles**. "
        f"The real-data snapshot contains **{data['timestamp_records']} records**. These are counts of archived "
        "experiments, not independent seeds or datasets.",
        "",
        f"Native timing host: **{data['hardware']}**; compiler: **{data['native_compiler']}**. "
        "Timing/allocation tables report medians across three trials; min–max variation is retained in the data and figures. Cache rows are single-profile event totals.",
        "",
        "### Native uniform membership: 10,000 records",
        "",
        "| Algorithm | Build µs | Hit ns/query | Retained requested heap bytes |",
        "| --- | ---: | ---: | ---: |",
    ]
    for row in data["native_uniform"]:
        lines.append(
            f"| {row['name']} | {row['build_us']['median']:.2f} | {row['hit_ns']['median']:.2f} | {row['retained_bytes']['median']:.0f} |"
        )
    lines += [
        "",
        "![Native build, lookup, and requested-heap tradeoffs](figures/research/native-tradeoffs.png)",
        "",
        "Figure 1. Same-language native comparison; seed 42, three trials, 100 hit queries per trial. "
        "Points show medians on logarithmic axes; error bars span observed trial minima/maxima, not confidence intervals. Memory excludes allocator "
        "overhead and input buffers. Sorted vectors and sets have different multiset capabilities.",
        "",
        "### Adaptive Python mapping: 300 records",
        "",
        "| Distribution | Variant | Build µs | Hit ns/query | Depth |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    for row in data["adaptive"]:
        lines.append(
            f"| {row['distribution']} | {row['name']} | {row['build_us']['median']:.2f} | {row['hit_ns']['median']:.2f} | {row['depth']} |"
        )
    lines += [
        "",
        "![Adaptive mapping costs and depth](figures/research/adaptive-tradeoffs.png)",
        "",
        "Figure 2. Python baseline versus collision-selected mappings under the same seed/trial/query "
        "protocol. Build and lookup are separate panels; depth is deterministic for each input.",
        "",
        "### Forced native fallback scan: two terminals of 16 distinct keys",
        "",
        "| Algorithm | Hit ns/query |",
        "| --- | ---: |",
    ]
    for row in data["small_fallback"]:
        lines.append(f"| {row['name']} | {row['hit_ns']['median']:.2f} |")
    lines += [
        "",
        "### Linux/GCC cache simulation: 6,000 lookups, uniform 10,000-record input",
        "",
        "| Algorithm | Instructions | Simulated L1 data misses | Simulated branch mispredictions |",
        "| --- | ---: | ---: | ---: |",
    ]
    for row in data["cache"]:
        lines.append(
            f"| {row['name']} | {row['instructions']} | {row['data_misses']} | {row['branch_misses']} |"
        )
    lines += [
        "",
        "These profiles use an illustrative 32 KiB L1 / 8 MiB last-level model after simulated "
        "warmup. They exclude construction, parsing, serialization, and timers. They are neither "
        "physical Mac counter readings nor profiles of the Mac/Clang timing binary.",
        "",
        END,
    ]
    return "\n".join(lines)


def plots(data):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    destination = ROOT / "docs/figures/research"
    destination.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 10, "svg.hashsalt": "rnis-research-v1"})
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.4), layout="constrained")
    labels = ["RNIS", "Binary search", "Hash set"]
    for ax, field, label, scale in zip(
        axes,
        ["build_us", "hit_ns", "retained_bytes"],
        ["Build time (µs)", "Hit latency (ns/query)", "Requested retained heap (KiB)"],
        [1, 1, 1024],
    ):
        rows = [r[field] for r in data["native_uniform"]]
        ys = [r["median"] / scale for r in rows]
        errors = [
            [(r["median"] - r["minimum"]) / scale for r in rows],
            [(r["maximum"] - r["median"]) / scale for r in rows],
        ]
        for i, color in enumerate(["#326b9b", "#d17a22", "#42866a"]):
            ax.errorbar(
                i,
                ys[i],
                yerr=[[errors[0][i]], [errors[1][i]]],
                fmt="o",
                markersize=7,
                capsize=4,
                color=color,
            )
        ax.set_xticks(range(3), labels)
        ax.set(ylabel=label, yscale="log")
        ax.grid(axis="y", alpha=0.2)
    fig.suptitle(
        "Native uniform input: 10,000 records\nThree trials; points show median and observed min–max"
    )
    for suffix in ["png", "svg"]:
        fig.savefig(destination / f"native-tradeoffs.{suffix}", dpi=240)
    plt.close(fig)
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.5), layout="constrained")
    distributions = ["uniform", "exponential", "clustered", "adversarial", "timestamps"]
    for ax, field, label in zip(
        axes,
        ["build_us", "hit_ns", "depth"],
        ["Build time (µs)", "Hit latency (ns/query)", "Maximum depth"],
    ):
        for i, (name, color) in enumerate(
            [("rnis", "#326b9b"), ("rnis_adaptive", "#d17a22")]
        ):
            rows = [
                next(
                    r
                    for r in data["adaptive"]
                    if r["distribution"] == distribution and r["name"] == name
                )
                for distribution in distributions
            ]
            positions = [x + (i - 0.5) * 0.36 for x in range(len(distributions))]
            if field == "depth":
                ys, errors = [r[field] for r in rows], None
            else:
                ys = [r[field]["median"] for r in rows]
                errors = [
                    [r[field]["median"] - r[field]["minimum"] for r in rows],
                    [r[field]["maximum"] - r[field]["median"] for r in rows],
                ]
            ax.bar(
                positions,
                ys,
                width=0.34,
                yerr=errors,
                capsize=2,
                color=color,
                label="Baseline" if i == 0 else "Adaptive",
            )
        ax.set_xticks(
            range(5), ["Uniform", "Expon.", "Cluster", "Advers.", "Time"], rotation=25
        )
        ax.set_ylabel(label)
        ax.grid(axis="y", alpha=0.2)
    axes[0].legend()
    axes[2].set_yticks(range(1 + max(r["depth"] for r in data["adaptive"])))
    fig.suptitle(
        "Python mapping experiment: 300 input records\nThree trials; bars show median and observed min–max"
    )
    for suffix in ["png", "svg"]:
        fig.savefig(destination / f"adaptive-tradeoffs.{suffix}", dpi=240)
    plt.close(fig)
    names = [
        "native-tradeoffs.png",
        "native-tradeoffs.svg",
        "adaptive-tradeoffs.png",
        "adaptive-tradeoffs.svg",
    ]
    manifest = dict(
        data_sha256=sha256((json.dumps(data, indent=2) + "\n").encode()),
        generator_sha256=sha256(Path(__file__).read_bytes()),
        matplotlib_version=matplotlib.__version__,
        files={name: sha256((destination / name).read_bytes()) for name in names},
    )
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


def verify_figures(data):
    directory = ROOT / "docs/figures/research"
    manifest = json.loads((directory / "manifest.json").read_text())
    if manifest["data_sha256"] != sha256((json.dumps(data, indent=2) + "\n").encode()):
        raise ValueError("Stale figure data: regenerate with --write --plots")
    if manifest["generator_sha256"] != sha256(Path(__file__).read_bytes()):
        raise ValueError("Changed figure generator: regenerate with --write --plots")
    names = {
        "native-tradeoffs.png",
        "native-tradeoffs.svg",
        "adaptive-tradeoffs.png",
        "adaptive-tradeoffs.svg",
    }
    if set(manifest["files"]) != names:
        raise ValueError("Missing/unexpected figure artifact")
    for name, expected in manifest["files"].items():
        if sha256((directory / name).read_bytes()) != expected:
            raise ValueError(f"Changed figure artifact: {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write", action="store_true", help="regenerate JSON and marked report tables"
    )
    parser.add_argument(
        "--plots", action="store_true", help="render PNG/SVG figures from audited data"
    )
    parser.add_argument(
        "--check", action="store_true", help="verify stored report tables and evidence"
    )
    args = parser.parse_args()
    data = evidence()
    text = json.dumps(data, indent=2) + "\n"
    report = REPORT.read_text()
    if report.count(BEGIN) != 1 or report.count(END) != 1:
        raise ValueError("Report must contain exactly one generated-results block")
    start, stop = report.index(BEGIN), report.index(END) + len(END)
    expected = report[:start] + generated_markdown(data) + report[stop:]
    if args.write:
        DATA.write_text(text)
        REPORT.write_text(expected)
    elif not DATA.exists() or DATA.read_text() != text or report != expected:
        raise ValueError(
            "Stale report evidence/tables: run python -m benchmarks.report --write"
        )
    if args.plots:
        plots(data)
    verify_figures(data)
    print(
        f"Audited {data['configurations']} configurations, {data['algorithm_trials']} trials, "
        f"{data['profiles']} profiles; source revisions and input checksums verified."
    )


if __name__ == "__main__":
    main()
