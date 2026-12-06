"""Plot raw benchmark JSON; error bars show observed trial minima and maxima."""

import argparse
import json
from collections import defaultdict
from pathlib import Path
from statistics import median


def collect(paths):
    groups = defaultdict(lambda: defaultdict(list))
    reference = None
    for path in paths:
        data = json.loads(Path(path).read_text())
        if data["schema_version"] != 1:
            raise ValueError(f"Unsupported schema: {path}")
        signature = {
            "config": {
                key: data["config"][key]
                for key in (
                    "queries",
                    "trials",
                    "warmup",
                    "alpha",
                    "max_depth",
                    "max_buckets",
                )
            },
            "environment": {
                key: data["environment"][key]
                for key in (
                    "source_sha256",
                    "python",
                    "implementation",
                    "platform",
                    "processor",
                )
            },
        }
        signature["config"]["experimental"] = data["config"].get("experimental", False)
        signature["config"]["segments"] = data["config"].get("segments", 8)
        if reference is not None and signature != reference:
            raise ValueError(
                "Cannot combine different benchmark configurations or environments"
            )
        reference = signature
        distribution = data["dataset"]["distribution"]
        n = data["dataset"]["n"]
        for row in data["trials"]:
            name = row["name"]
            groups[(distribution, "build_ms")][(name, n)].append(row["build_ns"] / 1e6)
            if row["stats"] is not None:
                for metric in [
                    "depth",
                    "occupied_slot_fraction",
                    "max_bucket_distinct",
                    "slots",
                ]:
                    value = row["stats"].get(metric)
                    if value is not None:
                        groups[(distribution, metric)][(name, n)].append(value)
            for kind, lookup in row["lookups"].items():
                if "skipped" in lookup:
                    continue
                groups[(distribution, f"{kind}_batch_ns")][(name, n)].append(
                    lookup["batch_ns_per_query"]
                )
                for percentile, value in lookup["latency_ns"].items():
                    groups[(distribution, f"{kind}_{percentile}_ns")][(name, n)].append(
                        value
                    )
        for name, samples in data.get("mapping_diagnostics", {}).items():
            for row in samples:
                selection = row["stats"].get("model_selection_ns")
                if selection is not None:
                    groups[(distribution, "model_selection_ns")][(name, n)].append(
                        selection
                    )
                latency = row.get("root_model_latency_ns")
                if latency:
                    groups[(distribution, "root_model_p50_ns")][(name, n)].append(
                        latency["p50"]
                    )
        for name, samples in data["allocations"].items():
            for metric in ["retained_bytes", "peak_bytes"]:
                groups[(distribution, metric)][(name, n)].extend(
                    row[metric] for row in samples
                )
    return groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", nargs="+", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("benchmarks/plots"))
    parser.add_argument("--metrics", nargs="+", help="plot only these metric names")
    args = parser.parse_args()
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    args.output_dir.mkdir(parents=True, exist_ok=True)
    groups = collect(args.results)
    names = sorted(
        {name for observations in groups.values() for name, _ in observations}
    )
    palette = plt.get_cmap("tab20")
    markers = ["o", "s", "^", "D", "v", "P", "X", "<", ">", "h", "*"]
    styles = {
        name: dict(color=palette(i), marker=markers[i % len(markers)])
        for i, name in enumerate(names)
    }
    plotted = 0
    for (distribution, metric), observations in sorted(groups.items()):
        if args.metrics and metric not in args.metrics:
            continue
        plotted += 1
        fig, ax = plt.subplots(figsize=(10, 5), layout="constrained")
        for name in sorted({key[0] for key in observations}):
            points = sorted(
                (n, samples)
                for (algorithm, n), samples in observations.items()
                if algorithm == name
            )
            xs = [n for n, _ in points]
            ys = [median(samples) for _, samples in points]
            errors = [
                [median(samples) - min(samples) for _, samples in points],
                [max(samples) - median(samples) for _, samples in points],
            ]
            ax.errorbar(xs, ys, yerr=errors, capsize=3, label=name, **styles[name])
        ax.set(
            xlabel="Input records (including duplicates)",
            ylabel=metric.replace("_", " "),
            title=f"{distribution}: {metric.replace('_', ' ')}\nMedian and observed trial min–max",
            xscale="log",
            yscale="linear"
            if metric
            in ("depth", "slots", "occupied_slot_fraction", "max_bucket_distinct")
            else "log",
        )
        ax.grid(True, alpha=0.25)
        ax.legend(fontsize="small", loc="upper left", bbox_to_anchor=(1.02, 1))
        for extension in ("png", "svg"):
            fig.savefig(
                args.output_dir / f"{distribution}-{metric}.{extension}", dpi=150
            )
        plt.close(fig)
    print(f"Wrote {plotted} plots as PNG and SVG to {args.output_dir}")


if __name__ == "__main__":
    main()
