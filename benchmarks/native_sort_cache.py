"""Isolated Linux Callgrind simulation of native sorting, not host cache counters."""

import argparse
import json
import subprocess
from pathlib import Path

from .harness import environment
from .native import fixed_width_dataset
from .native_build import ROOT
from .native_profile import IMAGE, MODEL, docker, parse_profile
from .native_sort import SOURCES, encode, sha
from .report import verify_source

DIRECTORY = ROOT / "benchmarks/results/native-sort-cache"
REPORT = ROOT / "docs/native-sorting-cache.md"
NAMES = ("rnis_hybrid", "merge", "radix", "std_stable_sort")
FLAGS = [
    "-std=c++17",
    "-O3",
    "-g",
    "-DNDEBUG",
    "-Wall",
    "-Wextra",
    "-Werror",
    "-fno-tree-vectorize",
    "-DRNIS_CALLGRIND",
    "-I",
    "native/include",
    "native/sort_bench.cpp",
    "-o",
    "native/build/sort-profile-linux",
]


def collect(directory):
    record = json.loads((directory / "manifest.json").read_text())
    verify_source(record)
    if (
        record["algorithms"] != list(NAMES)
        or record["flags"] != FLAGS
        or record["cache_model"] != MODEL
    ):
        raise ValueError("changed native cache protocol")
    values, metadata = fixed_width_dataset(10000, "uniform", 42)
    if record["dataset"] != metadata or (
        directory / "sort.input"
    ).read_text() != encode(values):
        raise ValueError("changed native cache input")
    if set(record["sources"]) != set(SOURCES):
        raise ValueError("missing cache sources")
    for name, expected in record["sources"].items():
        source = subprocess.check_output(
            ["git", "show", f"{record['environment']['commit']}:{name}"], cwd=ROOT
        )
        if sha(source) != expected:
            raise ValueError("cache source mismatch")
    for name in NAMES:
        path = directory / f"{name}.callgrind"
        if (
            sha(path.read_bytes()) != record["profiles"][name]["sha256"]
            or parse_profile(path) != record["profiles"][name]["events"]
        ):
            raise ValueError("cache profile mismatch")
        if record["profiles"][name]["events"].get("Ir", 0) <= 0:
            raise ValueError("empty cache profile")
    for name, expected in record["artifacts"].items():
        if Path(name).name != name or sha((directory / name).read_bytes()) != expected:
            raise ValueError("cache artifact mismatch")
    return record


def markdown(record):
    lines = [
        "# Native sorting cache simulation",
        "",
        "Linux GCC/Valgrind Callgrind in the existing local research container. These are simulated cache events, not measured Apple M1 cache misses or wall-clock results. One 10,000-record uniform input (seed 42), no warmup, cold simulated caches, one profile per algorithm. Instrumentation surrounds only sorting, including output copy/allocation; parsing, oracle construction and validation are excluded. Auto-vectorization is disabled.",
        "",
        "Model: 32 KiB 8-way L1 instruction/data caches, 8 MiB 16-way last-level cache, 64-byte lines. CPU instruction set, compiler and standard library differ from the native macOS timing study. Allocator paths are included; this experiment cannot isolate layout effects or establish hardware cache speedups.",
        "",
        "| Algorithm | Instructions | Data reads | L1 data read misses | L1 data write misses |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for name in NAMES:
        events = record["profiles"][name]["events"]
        lines.append(
            f"| {name} | "
            + " | ".join(str(events[k]) for k in ("Ir", "Dr", "D1mr", "D1mw"))
            + " |"
        )
    lines += [
        "",
        f"Container image: `{record['image_id']}`. Source revision: `{record['environment']['commit']}`. Raw profiles, stderr logs, input and tool versions are archived with SHA-256 checks.",
        "",
        "```sh",
        "python -m benchmarks.native_sort_cache --run",
        "python -m benchmarks.native_sort_cache --write",
        "python -m benchmarks.native_sort_cache --check",
        "```",
        "",
        "Collection requires the existing `rnis-research:local` Docker image; offline checking requires only Python and Git history.",
        "",
    ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--run", action="store_true")
    group.add_argument("--write", action="store_true")
    group.add_argument("--check", action="store_true")
    parser.add_argument("--directory", type=Path, default=DIRECTORY)
    args = parser.parse_args()
    directory = args.directory.resolve()
    if args.run:
        directory.relative_to(ROOT)
        if directory.exists() and any(directory.iterdir()):
            raise ValueError("cache destination must be empty")
        directory.mkdir(parents=True, exist_ok=True)
        values, metadata = fixed_width_dataset(10000, "uniform", 42)
        payload = encode(values)
        (directory / "sort.input").write_text(payload)
        docker("g++", *FLAGS)
        record = dict(
            environment=environment(),
            flags=FLAGS,
            cache_model=MODEL,
            algorithms=list(NAMES),
            dataset=metadata,
            sources={name: sha((ROOT / name).read_bytes()) for name in SOURCES},
            profiles={},
            image_id=subprocess.check_output(
                ["docker", "image", "inspect", "--format", "{{.Id}}", IMAGE], text=True
            ).strip(),
            versions=docker("sh", "-c", "g++ --version; valgrind --version; uname -a"),
        )
        for name in NAMES:
            path = directory / f"{name}.callgrind"
            docker(
                "valgrind",
                "--tool=callgrind",
                "--cache-sim=yes",
                "--instr-atstart=no",
                *MODEL,
                f"--callgrind-out-file={path.relative_to(ROOT)}",
                "native/build/sort-profile-linux",
                name,
                "measure",
                "0",
                stdin=payload,
                log=directory / f"{name}.stderr.txt",
            )
            record["profiles"][name] = dict(
                sha256=sha(path.read_bytes()), events=parse_profile(path)
            )
            print(name, flush=True)
        record["artifacts"] = {
            p.name: sha(p.read_bytes())
            for p in sorted(directory.iterdir())
            if p.is_file()
        }
        (directory / "manifest.json").write_text(json.dumps(record, indent=2) + "\n")
    record = collect(directory)
    text = markdown(record)
    if args.write:
        REPORT.write_text(text)
    elif args.check and REPORT.read_text() != text:
        raise ValueError("stale cache report")
    print("Audited four native sorting cache simulations")


if __name__ == "__main__":
    main()
