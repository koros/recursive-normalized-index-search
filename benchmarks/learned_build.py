"""Pinned external sources and explicitly adapted native learned comparators."""

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path

from .native_build import BUILD, ROOT, compiler_command, source_hash

LOCK = ROOT / "native/dependencies.json"


def digest_tree(directory):
    digest = hashlib.sha256()
    for path in sorted(directory.rglob("*")):
        if path.is_file():
            digest.update(str(path.relative_to(directory)).encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


def dependencies(fetch=False):
    entries = json.loads(LOCK.read_text())["dependencies"]
    result = []
    for entry in entries:
        name = entry["name"]
        upstream, portable = BUILD / f"{name}-upstream", BUILD / f"{name}-portable"
        if not upstream.exists():
            if not fetch:
                raise FileNotFoundError(
                    "Fetch pinned sources with python -m benchmarks.learned_build --fetch"
                )
            upstream.mkdir(parents=True)
            for command in [
                ["init"],
                ["remote", "add", "origin", entry["url"]],
                ["fetch", "--depth", "1", "origin", entry["commit"]],
                ["checkout", "--detach", "FETCH_HEAD"],
            ]:
                subprocess.run(
                    ["git", "-C", str(upstream), *command],
                    check=True,
                    capture_output=True,
                )

        def git(*args):
            return subprocess.check_output(
                ["git", "-C", str(upstream), *args], text=True
            ).strip()

        if (
            git("rev-parse", "HEAD") != entry["commit"]
            or git("rev-parse", "HEAD^{tree}") != entry["tree"]
        ):
            raise ValueError(
                f"{name}: unexpected dependency revision; cache was not overwritten"
            )
        if git("status", "--porcelain"):
            raise ValueError(f"{name}: modified upstream cache")
        if (
            hashlib.sha256((upstream / "LICENSE").read_bytes()).hexdigest()
            != entry["license_sha256"]
        ):
            raise ValueError(f"{name}: changed dependency license text")
        patch = (
            ROOT
            / "native/patches"
            / ("pgm-sentinel.patch" if name == "pgm" else "alex-portability.patch")
        )
        patch_sha = hashlib.sha256(patch.read_bytes()).hexdigest()
        subtree = Path("include") if name == "pgm" else Path("src/core")
        marker = portable / "prepared.json"
        signature = dict(commit=entry["commit"], patch_sha256=patch_sha)
        previous = json.loads(marker.read_text()) if marker.exists() else None
        if previous and previous["signature"] == signature:
            if digest_tree(portable / subtree) != previous["headers_sha256"]:
                raise ValueError(f"{name}: modified prepared headers")
        else:
            if (portable / subtree).exists():
                shutil.rmtree(portable / subtree)
            shutil.copytree(upstream / subtree, portable / subtree)
            subprocess.run(
                [
                    "git",
                    "apply",
                    "--directory",
                    str(portable.relative_to(ROOT)),
                    str(patch),
                ],
                cwd=ROOT,
                check=True,
            )
            previous = dict(
                signature=signature, headers_sha256=digest_tree(portable / subtree)
            )
            marker.write_text(json.dumps(previous, indent=2) + "\n")
        result.append(
            dict(
                **entry,
                patch=str(patch.relative_to(ROOT)),
                patch_sha256=patch_sha,
                headers_sha256=previous["headers_sha256"],
                include=str(portable / subtree),
            )
        )
    return result


def build_targets(
    targets=("learned_bench", "learned_memory", "learned_probe", "learned_tests"),
    fetch=False,
    sanitize=None,
):
    deps = dependencies(fetch)
    command, flags, version = compiler_command()
    flags += ["-DRNIS_ALEX_PORTABLE_BITMAP", "-I", str(ROOT / "native/compat")]
    for dependency in deps:
        flags += ["-isystem", dependency["include"]]
    native_sha = source_hash()
    result = dict(
        compiler=version,
        command=command,
        flags=flags,
        native_source_sha256=native_sha,
        dependencies=deps,
        binaries={},
    )
    for target in targets:
        target_flags = flags + (
            ["-DRNIS_TRACK_ALLOCATIONS"] if target == "learned_memory" else []
        )
        if sanitize:
            target_flags += [
                "-O1",
                f"-fsanitize={sanitize}",
                "-fno-sanitize-recover=all",
                "-fno-omit-frame-pointer",
            ]
        source = "learned_bench.cpp" if target == "learned_memory" else f"{target}.cpp"
        binary = BUILD / (
            target + ("-" + sanitize.replace(",", "-") if sanitize else "")
        )
        manifest = binary.with_suffix(".json")
        signature = dict(
            native_sha=native_sha,
            dependencies=deps,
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
            flags=target_flags,
            sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
        )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--test", action="store_true")
    parser.add_argument("--sanitize", choices=["undefined", "address,undefined"])
    args = parser.parse_args()
    result = build_targets(
        ("learned_tests",)
        if args.test
        else ("learned_bench", "learned_memory", "learned_probe", "learned_tests"),
        args.fetch,
        args.sanitize,
    )
    if args.test:
        subprocess.run([result["binaries"]["learned_tests"]["path"]], check=True)
    else:
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
