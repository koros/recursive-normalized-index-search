"""Offline audit of the bounded learned cohort's source and raw measurements.

This verifies recorded provenance and internal consistency, not authenticity of
clock readings. Rebuilding external headers additionally requires pinned caches.
"""

import argparse
import hashlib
import json
from pathlib import Path

from .datasets import DEFAULT_TIMESTAMPS
from .learned import (
    ALGORITHMS,
    SETTINGS,
    encode_input,
    fixed_width_dataset,
    fixed_width_workloads,
)
from .report import git, revision_digest, sha256, verify_measurements, verify_workloads


def verify(record, input_path):
    if (
        record["protocol"]
        != "bounded-counts-v1; common actual-min/max guard on every comparator"
    ):
        raise ValueError("Unknown learned protocol")
    if record["learned_settings"] != SETTINGS:
        raise ValueError("Unexpected comparator settings")
    build = record["native_build"]
    commit = record["environment"]["commit"]
    native = revision_digest(commit, native=True)
    if native != build["native_source_sha256"]:
        raise ValueError("Native source differs from recorded revision")
    expected = sha256(
        (
            revision_digest(commit)
            + native
            + json.dumps(build["flags"])
            + build["compiler"]
            + json.dumps(build["command"])
            + json.dumps(build["dependencies"], sort_keys=True)
        ).encode()
    )
    if expected != record["environment"]["source_sha256"]:
        raise ValueError("Source fingerprint differs from recorded revision")
    lock = json.loads(git("show", f"{commit}:native/dependencies.json"))
    if len(build["dependencies"]) != len(lock["dependencies"]):
        raise ValueError("Dependency count mismatch")
    for actual, pinned in zip(build["dependencies"], lock["dependencies"]):
        if any(actual[key] != value for key, value in pinned.items()):
            raise ValueError("Dependency pin mismatch")
        patch = git("show", f"{commit}:{actual['patch']}")
        if sha256(patch) != actual["patch_sha256"]:
            raise ValueError("Dependency patch mismatch")
    if set(record["allocations"]) != set(ALGORITHMS):
        raise ValueError("Unexpected/missing comparator")
    if sha256(input_path.read_bytes()) != record["input_sha256"]:
        raise ValueError("Changed native input")
    verify_workloads(record, input_path)
    verify_measurements(record)
    config = record["config"]
    timestamps = config["timestamps"]
    if config["distribution"] == "timestamps":
        if (
            sha256(DEFAULT_TIMESTAMPS.read_bytes())
            == record["dataset"]["source_sha256"]
        ):
            timestamps = DEFAULT_TIMESTAMPS
        elif not Path(timestamps).exists():
            raise ValueError("Custom timestamp snapshot is unavailable")
        if sha256(Path(timestamps).read_bytes()) != record["dataset"]["source_sha256"]:
            raise ValueError("Changed timestamp snapshot")
    values, _ = fixed_width_dataset(
        config["n"], config["distribution"], config["seed"], timestamps
    )
    queries = fixed_width_workloads(values, config["queries"], config["seed"] + 1)
    if encode_input(values, queries).encode() != input_path.read_bytes():
        raise ValueError("Regenerated input differs")
    for trial in range(config["trials"]):
        rows = [r for r in record["trials"] if r["trial"] == trial]
        if sorted(r["position"] for r in rows) != list(range(len(ALGORITHMS))):
            raise ValueError("Invalid randomized trial order")
        if any(sorted(r["workload_order"]) != sorted(queries) for r in rows):
            raise ValueError("Invalid workload order")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", nargs="+", type=Path)
    args = parser.parse_args()
    count = 0
    digest = hashlib.sha256()
    for path in sorted(args.results):
        record = json.loads(path.read_text())
        verify(record, path.with_suffix(".input"))
        digest.update(path.read_bytes())
        digest.update(path.with_suffix(".input").read_bytes())
        count += len(record["trials"])
    print(
        f"Audited {len(args.results)} configurations, {count} trials; source, pins, patches, inputs and measurement consistency verified. Evidence SHA256: {digest.hexdigest()}"
    )


if __name__ == "__main__":
    main()
