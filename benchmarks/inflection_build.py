"""Pin the supplied Inflection source and identify the separate Node runtime."""

import json
import os
import shutil
import subprocess
from pathlib import Path

from .report import ROOT, sha256

LOCK = ROOT / "benchmarks/inflection-source.json"
RUNTIME = ROOT / "benchmarks/inflection-runtime.mjs"
DEFAULT_SOURCE = Path("/Users/koros/Desktop/SANDBOX/inflection-sort")


def node_command():
    node = os.environ.get("RNIS_NODE") or shutil.which("node")
    if not node:
        raise FileNotFoundError("Node >=20 required; set RNIS_NODE to its executable")
    version = subprocess.check_output([node, "--version"], text=True).strip()
    if int(version.lstrip("v").split(".")[0]) < 20:
        raise ValueError("Node >=20 required; set RNIS_NODE to a newer executable")
    return node, version


def verify_upstream(directory):
    directory = Path(directory)
    lock = json.loads(LOCK.read_text())
    commit = subprocess.check_output(
        ["git", "-C", str(directory), "rev-parse", "HEAD"], text=True
    ).strip()
    if (
        commit != lock["commit"]
        or sha256((directory / lock["source_path"]).read_bytes())
        != lock["source_sha256"]
    ):
        raise ValueError(
            "Inflection source differs from the pinned user-supplied revision"
        )
    if subprocess.check_output(
        ["git", "-C", str(directory), "status", "--porcelain"], text=True
    ).strip():
        raise ValueError("Inflection source checkout is modified; not overwritten")
    return lock


def build_info():
    node, version = node_command()
    v8 = subprocess.check_output([node, "-p", "process.versions.v8"], text=True).strip()
    return dict(
        v8_version=v8,
        upstream=json.loads(LOCK.read_text()),
        lock_sha256=sha256(LOCK.read_bytes()),
        javascript_file=str(RUNTIME.relative_to(ROOT)),
        javascript_sha256=sha256(RUNTIME.read_bytes()),
        node_command=[node, "--expose-gc"],
        node_version=version,
    )
