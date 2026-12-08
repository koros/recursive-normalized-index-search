"""Small checkout-oriented research CLI; expensive profiles remain explicit."""

import argparse
import json
from pathlib import Path
from typing import Sequence

from . import RNIS
from .sorting import SortConfig, rnis_sort


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="rnis")
    commands = parser.add_subparsers(dest="command", required=True)
    sort = commands.add_parser("sort")
    sort.add_argument(
        "--values",
        required=True,
        help="Comma-separated exact integers; empty string is allowed",
    )
    sort.add_argument("--variant", choices=["baseline", "hybrid"], default="hybrid")
    sort.add_argument("--layout", choices=["buckets", "flat"], default="buckets")
    sort.add_argument("--alpha", type=float, default=1)
    sort.add_argument("--max-depth", type=int, default=32)
    search = commands.add_parser("search")
    search.add_argument("--values", required=True)
    search.add_argument("--target", type=int, required=True)
    benchmark = commands.add_parser("benchmark")
    benchmark.add_argument("operation", choices=["sorting"])
    benchmark.add_argument("--profile", choices=["quick"], default="quick")
    benchmark.add_argument(
        "--output-dir", type=Path, default=Path("benchmarks/results/sorting")
    )
    benchmark.add_argument("--resume", action="store_true")
    plot = commands.add_parser("plot")
    plot.add_argument("--input", type=Path, default=Path("benchmarks/results/sorting"))
    plot.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    if args.command in ("sort", "search"):
        try:
            values = (
                [int(x.strip()) for x in args.values.split(",")]
                if args.values.strip()
                else []
            )
        except ValueError:
            parser.error("--values requires comma-separated integers")
        if args.command == "sort":
            if args.layout == "flat":
                from .sorting_flat import rnis_sort_flat

                sorter = rnis_sort_flat
            else:
                sorter = rnis_sort
            result = sorter(
                values,
                config=SortConfig(
                    variant=args.variant, alpha=args.alpha, max_depth=args.max_depth
                ),
            )
            print(json.dumps(result))
        else:
            count, steps = RNIS(values).search(args.target)
            print(json.dumps(dict(count=count, bucket_steps=steps)))
    elif args.command == "benchmark":
        from benchmarks.sorting_sweep import sweep

        sweep(args.output_dir, args.resume)
    else:
        from benchmarks.sorting_report import main as report

        report(["--directory", str(args.input), "--check" if args.check else "--write"])


if __name__ == "__main__":
    main()
