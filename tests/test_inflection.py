import hashlib
import itertools
import json
import os
import subprocess

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from benchmarks.inflection import inflection_v5
from benchmarks.inflection_build import (
    DEFAULT_SOURCE,
    RUNTIME,
    node_command,
    verify_upstream,
)


@settings(max_examples=120, deadline=None)
@given(values=st.lists(st.integers(), max_size=150))
def test_inflection_python_matches_sorted_and_preserves_input(values):
    original = list(values)
    assert inflection_v5(values) == sorted(values)
    assert values == original


@pytest.mark.parametrize(
    "values",
    [
        [],
        [3],
        [3] * 100,
        list(range(100)),
        list(range(99, -1, -1)),
        [9, 8, 7, 7, 8, 9, 0, -1, 3],
        [-(10**1000), 10**1000, 0, 0],
    ],
)
def test_inflection_python_run_boundaries(values):
    assert inflection_v5(values) == sorted(values)


@pytest.mark.parametrize("values", [[True], [1.2], [None]])
def test_inflection_python_exact_integer_contract(values):
    with pytest.raises(TypeError):
        inflection_v5(values)


@pytest.fixture(scope="module")
def node():
    try:
        return node_command()[0]
    except (FileNotFoundError, ValueError):
        if os.environ.get("RNIS_REQUIRE_INFLECTION") == "1":
            pytest.fail("Mandatory Inflection Node runtime unavailable")
        pytest.skip("Optional Node >=20 unavailable")


def test_native_trace_free_oracles(node):
    script = """
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
const {inflectionSort,timed}=await import(pathToFileURL(process.argv[1]));
let cases=0;
function check(a){for(let v=1;v<=5;v++){const before=[...a];assert.deepEqual(inflectionSort(a,v),[...a].sort((a,b)=>a-b));assert.deepEqual(a,before);}cases++;}
function visit(a,n){if(!n){check(a);return;}for(const v of [-1,0,1])visit([...a,v],n-1);}
for(let n=0;n<=7;n++)visit([],n);
let seed=42;for(let n=0;n<200;n++){const a=[];for(let i=0;i<n;i++){seed=(Math.imul(seed,1664525)+1013904223)>>>0;a.push(seed%101-50);}check(a);}
assert.throws(()=>inflectionSort([1],0),RangeError);
assert.throws(()=>inflectionSort([Infinity]),TypeError);
assert.equal(timed({values:[0,1e100],version:5}).status,'skipped');
assert.equal(timed({values:Array(2001).fill(0),version:1}).status,'skipped');
const result=timed({values:[4,1,3,2],version:5,warmup:1});assert.equal(result.status,'ok');assert.deepEqual(result.output,[1,2,3,4]);
console.log(cases);
"""
    output = subprocess.check_output(
        [node, "--input-type=module", "-e", script, str(RUNTIME)], text=True, timeout=60
    )
    assert int(output.strip()) == 3480


def test_ports_match_original_pinned_animation(node):
    directory = os.environ.get("RNIS_INFLECTION_SOURCE", str(DEFAULT_SOURCE))
    from pathlib import Path

    if not Path(directory).exists():
        if os.environ.get("RNIS_REQUIRE_INFLECTION") == "1":
            pytest.fail("Pinned Inflection source checkout unavailable")
        pytest.skip("Original optional Inflection source checkout unavailable")
    lock = verify_upstream(directory)
    cases = [list(a) for n in range(7) for a in itertools.product([-1, 0, 1], repeat=n)]
    cases += [[9, 8, 7, 7, 8, 9, 0, -1, 3], list(range(40)), list(range(39, -1, -1))]
    script = """
import {readFileSync} from 'node:fs';import {pathToFileURL} from 'node:url';
import assert from 'node:assert/strict';import {createHash} from 'node:crypto';
const {sortSteps}=await import(pathToFileURL(process.argv[1]));
const {inflectionSort}=await import(pathToFileURL(process.argv[2]));
const cases=JSON.parse(readFileSync(0,'utf8')), outputs=[];
for(const a of cases){for(let v=1;v<=5;v++){let output;for(const frame of sortSteps(a,v))output=frame.array;assert.deepEqual(inflectionSort(a,v),output);if(v===5)outputs.push(output);}}
console.log(createHash('sha256').update(JSON.stringify(outputs)).digest('hex'));
"""
    observed = subprocess.check_output(
        [
            node,
            "--input-type=module",
            "-e",
            script,
            str(Path(directory) / lock["source_path"]),
            str(RUNTIME),
        ],
        input=json.dumps(cases),
        text=True,
        timeout=60,
    ).strip()
    expected = hashlib.sha256(
        json.dumps([inflection_v5(a) for a in cases], separators=(",", ":")).encode()
    ).hexdigest()
    assert observed == expected
