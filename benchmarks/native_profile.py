"""Collect simulated lookup cache/branch events using Linux Callgrind in Docker."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from .harness import environment
from .native import ALGORITHMS
from .native_build import ROOT, source_hash

IMAGE = "rnis-research:local"
FLAGS = [
    "-std=c++17",
    "-O3",
    "-g",
    "-DNDEBUG",
    "-fno-tree-vectorize",
    "-DRNIS_CALLGRIND",
    "-I",
    "native/include",
    "native/bench.cpp",
    "-o",
    "native/build/profile-linux",
]
MODEL = ["--I1=32768,8,64", "--D1=32768,8,64", "--LL=8388608,16,64"]


def docker(*command, stdin=None, log=None):
    result = subprocess.run(
        ["docker", "run", "--rm", "-i", "-v", f"{ROOT}:/work", IMAGE, *command],
        input=stdin,
        text=True,
        capture_output=True,
    )
    if log is not None:
        Path(log).write_text(result.stderr)
    if result.returncode:
        raise RuntimeError(result.stderr)
    return result.stdout


def parse_profile(path):
    events, summary, totals = None, None, None
    for line in Path(path).read_text().splitlines():
        if line.startswith("events:"):
            events = line.split()[1:]
        elif line.startswith("summary:"):
            summary = list(map(int, line.split()[1:]))
        elif line.startswith("totals:"):
            totals = list(map(int, line.split()[1:]))
    summary = totals if totals is not None else summary
    if events is None or summary is None or len(summary) > len(events):
        raise ValueError(f"Invalid Callgrind profile: {path}")
    # Callgrind omits trailing zero counters; totals overrides a reset summary.
    summary += [0] * (len(events) - len(summary))
    return dict(zip(events, summary))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="archived native .input file")
    parser.add_argument(
        "--output-dir", type=Path, default=Path("benchmarks/results/native/cache")
    )
    parser.add_argument(
        "--algorithms",
        nargs="+",
        choices=ALGORITHMS,
        default=[
            "rnis_binary",
            "rnis_simd_small",
            "sorted_binary",
            "sorted_simd_scan",
            "hash_set",
        ],
    )
    parser.add_argument("--alpha", type=float, default=1.0)
    parser.add_argument("--max-depth", type=int, default=32)
    parser.add_argument("--max-buckets", type=int, default=65536)
    args = parser.parse_args()
    destination = args.output_dir.resolve()
    destination.relative_to(
        ROOT
    )  # Profiling output must be inside the mounted repository.
    destination.mkdir(parents=True, exist_ok=True)
    docker("g++", *FLAGS)
    versions = docker(
        "sh",
        "-c",
        "g++ --version; valgrind --version; uname -a; dpkg-query -W g++ valgrind libc6 libstdc++6 clang-format",
    )
    image_id = subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", IMAGE], text=True
    ).strip()
    payload = args.input.read_text()
    profiles = []
    for name in args.algorithms:
        path = destination / f"{name}.callgrind"
        container_path = "/work/" + str(path.relative_to(ROOT))
        command = [
            "valgrind",
            "--tool=callgrind",
            "--cache-sim=yes",
            "--branch-sim=yes",
            "--instr-atstart=no",
            "--collect-atstart=no",
            *MODEL,
            f"--callgrind-out-file={container_path}",
            "native/build/profile-linux",
            name,
            str(args.alpha),
            str(args.max_depth),
            str(args.max_buckets),
            "1",
        ]
        docker(*command, stdin=payload, log=path.with_suffix(".stderr.txt"))
        annotation = docker(
            "callgrind_annotate", "--inclusive=yes", "--auto=no", container_path
        )
        path.with_suffix(".annotated.txt").write_text(annotation)
        profiles.append(
            dict(
                name=name,
                events=parse_profile(path),
                profile=str(path.relative_to(ROOT)),
                command=command,
            )
        )
        print(f"Profiled {name}")
    manifest = dict(
        schema_version=1,
        environment=environment(),
        native_source_sha256=source_hash(),
        profile_binary_sha256=hashlib.sha256(
            (ROOT / "native/build/profile-linux").read_bytes()
        ).hexdigest(),
        docker_image_id=image_id,
        container_versions=versions,
        compile_flags=FLAGS,
        cache_model=MODEL,
        input_file=str(args.input),
        input_sha256=hashlib.sha256(payload.encode()).hexdigest(),
        config=dict(
            alpha=args.alpha, max_depth=args.max_depth, max_buckets=args.max_buckets
        ),
        scope="20 lookup repetitions after one simulated warmup; build, parsing and timers excluded",
        interpretation="Simulated cache/branch events, not physical hardware counters or native timings",
        profiles=profiles,
    )
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
