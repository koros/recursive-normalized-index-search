"""Static scientific figures for the archived native sorting cohort."""

import json
from pathlib import Path

from .native_build import ROOT
from .native_sort import NAMES, REPORT, sha

DIRECTORY = ROOT / "docs/figures/native-sort"


def check():
    manifest = json.loads((DIRECTORY / "manifest.json").read_text())
    if manifest["generator_sha256"] != sha(Path(__file__).read_bytes()) or manifest[
        "data_sha256"
    ] != sha(REPORT.with_suffix(".json").read_bytes()):
        raise ValueError("stale native figure provenance")
    if set(manifest["figures"]) != {
        f"{name}.{ext}" for name in ("time", "memory") for ext in ("png", "svg", "pdf")
    }:
        raise ValueError("incomplete native figures")
    for name, expected in manifest["figures"].items():
        if sha((DIRECTORY / name).read_bytes()) != expected:
            raise ValueError("native figure hash mismatch")


def write(data):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    DIRECTORY.mkdir(parents=True, exist_ok=True)
    for metric, factor, ylabel, name in [
        ("ns", 1e6, "Sort time (ms)", "time"),
        ("peak", 1024, "Peak requested allocations (KiB)", "memory"),
    ]:
        fig, axes = plt.subplots(1, 3, figsize=(15, 5), layout="constrained")
        for ax, d in zip(axes, ("uniform", "duplicates", "adversarial64")):
            for i, algorithm in enumerate(NAMES):
                rows = sorted(
                    [
                        r
                        for r in data["rows"]
                        if r["distribution"] == d and r["name"] == algorithm
                    ],
                    key=lambda r: r["n"],
                )
                centers = [r[metric] / factor for r in rows]
                ax.errorbar(
                    [r["n"] for r in rows],
                    centers,
                    yerr=[
                        [
                            r[metric] / factor
                            - min(s[metric] for s in r["seeds"]) / factor
                            for r in rows
                        ],
                        [
                            max(s[metric] for s in r["seeds"]) / factor
                            - r[metric] / factor
                            for r in rows
                        ],
                    ],
                    color=f"C{i}",
                    label=algorithm
                    + (" (unstable)" if algorithm == "std_sort" else ""),
                    marker="o",
                    capsize=3,
                )
            ax.set(
                title=d,
                xlabel="Input records",
                ylabel=ylabel,
                xscale="log",
                yscale="log",
            )
            ax.grid(alpha=0.2)
        handles, labels = axes[0].get_legend_handles_labels()
        fig.legend(handles, labels, loc="outside lower center", ncol=3, fontsize=8)
        fig.suptitle(
            "Native record sorting: median and range across three seed medians"
        )
        for ext in ("png", "svg", "pdf"):
            fig.savefig(DIRECTORY / f"{name}.{ext}", dpi=150)
        plt.close(fig)
    (DIRECTORY / "manifest.json").write_text(
        json.dumps(
            dict(
                generator_sha256=sha(Path(__file__).read_bytes()),
                data_sha256=sha(REPORT.with_suffix(".json").read_bytes()),
                figures={
                    p.name: sha(p.read_bytes())
                    for p in sorted(DIRECTORY.iterdir())
                    if p.suffix in ("png", ".png", ".svg", ".pdf")
                },
            ),
            indent=2,
        )
        + "\n"
    )
