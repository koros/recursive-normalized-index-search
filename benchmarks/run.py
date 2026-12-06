import argparse
import json
import random
import time
from bisect import bisect_left

from rnis import RNIS


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=10000)
    p.add_argument("--queries", type=int, default=10000)
    p.add_argument("--alpha", type=float, default=1)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument(
        "--distribution",
        choices=[
            "uniform",
            "sequential",
            "gaussian",
            "exponential",
            "clustered",
            "duplicates",
        ],
        default="uniform",
    )
    a = p.parse_args()
    if a.n < 1 or a.queries < 1:
        p.error("positive sizes required")
    r = random.Random(a.seed)
    n = a.n
    generators = {
        "uniform": lambda: r.randrange(n * 10),
        "sequential": lambda: 0,
        "gaussian": lambda: int(r.gauss(0, n / 10)),
        "exponential": lambda: int(r.expovariate(1 / n)),
        "clustered": lambda: r.choice([0, n * 100]) + r.randrange(100),
        "duplicates": lambda: r.randrange(10),
    }
    values = (
        list(range(n))
        if a.distribution == "sequential"
        else [generators[a.distribution]() for _ in range(n)]
    )
    r.shuffle(values)
    high = max(values)
    queries = [
        r.choice(values) if i % 2 == 0 else high + 1 + i for i in range(a.queries)
    ]
    r.shuffle(queries)

    def binary_build():
        return sorted(values)

    def binary_lookup(arr, k):
        i = bisect_left(arr, k)
        return i < len(arr) and arr[i] == k

    rows = []
    for name, build, lookup in [
        ("rnis", lambda: RNIS(values, a.alpha), lambda x, k: x.count(k) > 0),
        ("binary", binary_build, binary_lookup),
        ("hash", lambda: set(values), lambda x, k: k in x),
    ]:
        t = time.perf_counter_ns()
        idx = build()
        build_ns = time.perf_counter_ns() - t
        t = time.perf_counter_ns()
        hits = sum(lookup(idx, k) for k in queries)
        elapsed = time.perf_counter_ns() - t
        assert hits == (a.queries + 1) // 2
        rows.append(
            dict(
                name=name,
                build_ms=build_ns / 1e6,
                lookup_ns=elapsed / a.queries,
                hits=hits,
                stats=idx.stats() if name == "rnis" else None,
            )
        )
    print(json.dumps(dict(config=vars(a), results=rows), indent=2))


if __name__ == "__main__":
    main()
