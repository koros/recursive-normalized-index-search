import argparse

from rnis import RNIS

p = argparse.ArgumentParser()
p.add_argument("--values", default="8,1,5,3,10,12,18,22,100")
p.add_argument("--alpha", type=float, default=2)
p.add_argument("--target", type=int, default=5)
a = p.parse_args()
idx = RNIS([int(x) for x in a.values.split(",") if x.strip()], a.alpha)
print("Ordered items:", list(idx.items()))
print("Count, bucket steps:", idx.search(a.target))
print("Structure:", idx.stats())
