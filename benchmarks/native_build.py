"""Build native experiments without a CMake dependency; cache by sources/flags."""

import argparse
import hashlib
import json
import os
import platform
import shlex
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "native/build"


def compiler_command():
    command = shlex.split(
        os.environ.get("CXX", "clang++" if shutil.which("clang++") else "g++")
    )
    version = subprocess.check_output([*command, "--version"], text=True)
    flags = ["-std=c++17", "-O3", "-DNDEBUG", "-g", "-Wall", "-Wextra", "-Werror"]
    flags += (
        ["-fno-vectorize", "-fno-slp-vectorize"]
        if "clang" in version.lower()
        else ["-fno-tree-vectorize"]
    )
    if platform.system() == "Darwin":
        sdk = subprocess.check_output(["xcrun", "--show-sdk-path"], text=True).strip()
        flags += ["-isysroot", sdk, "-isystem", str(Path(sdk) / "usr/include/c++/v1")]
    return command, flags, version


def source_hash():
    digest = hashlib.sha256()
    for path in sorted((ROOT / "native").rglob("*")):
        if "build" not in path.parts and path.is_file():
            digest.update(str(path.relative_to(ROOT)).encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def build_targets(targets=("bench", "memory", "probe", "tests"), sanitize=None):
    command, flags, version = compiler_command()
    BUILD.mkdir(parents=True, exist_ok=True)
    result = dict(
        compiler=version,
        command=command,
        flags=flags,
        native_source_sha256=source_hash(),
        binaries={},
    )
    for target in targets:
        extra = (
            ["-DRNIS_TRACK_ALLOCATIONS"] if target in ("memory", "sort_memory") else []
        )
        if target == "tests_scalar":
            extra += ["-DRNIS_DISABLE_SIMD"]
        source = (
            "sort_bench.cpp"
            if target == "sort_memory"
            else "bench.cpp"
            if target == "memory"
            else "tests.cpp"
            if target == "tests_scalar"
            else f"{target}.cpp"
        )
        target_flags = flags + extra
        if sanitize:
            target_flags += ["-O1", f"-fsanitize={sanitize}", "-fno-omit-frame-pointer"]
        binary = BUILD / (
            target + ("-" + sanitize.replace(",", "-") if sanitize else "")
        )
        manifest = binary.with_suffix(".json")
        signature = dict(
            source_hash=result["native_source_sha256"],
            compiler=version,
            flags=target_flags,
        )
        if (
            not binary.exists()
            or not manifest.exists()
            or json.loads(manifest.read_text()) != signature
        ):
            subprocess.run(
                [
                    *command,
                    *target_flags,
                    "-I",
                    str(ROOT / "native/include"),
                    str(ROOT / "native" / source),
                    "-o",
                    str(binary),
                ],
                check=True,
            )
            manifest.write_text(json.dumps(signature, indent=2) + "\n")
        result["binaries"][target] = dict(
            path=str(binary),
            sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
            flags=target_flags,
        )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sanitize", choices=["undefined", "address,undefined"])
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()
    targets = (
        ("tests", "tests_scalar")
        if args.test
        else ("bench", "memory", "probe", "tests")
    )
    metadata = build_targets(targets, args.sanitize)
    if args.test:
        for binary in metadata["binaries"].values():
            subprocess.run([binary["path"]], check=True)
    else:
        print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    main()
