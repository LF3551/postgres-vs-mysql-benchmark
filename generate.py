#!/usr/bin/env python3
"""Writes the same customers and orders for both databases as tab-separated files (fixed seed)."""
import os, random, sys
from datetime import datetime, timedelta
N_C, N_O = 200_000, 5_000_000
R = random.Random(42); out = "/work/data"; os.makedirs(out, exist_ok=True)
if os.path.exists(f"{out}/orders.tsv"): sys.exit()
C = ["DE", "US", "FR", "GB", "PL", "IN", "BR", "JP", "ES", "IT"]; ST = ["new", "paid", "paid", "shipped", "shipped", "shipped", "refunded"]
with open(f"{out}/customers.tsv", "w") as f:
    for i in range(1, N_C + 1): f.write(f"{i}\tuser{i}@mail.test\t{R.choice(C)}\t{R.randrange(0, 500000) / 100:.2f}\n")
t0, span = datetime(2023, 1, 1), 3 * 365 * 86400
with open(f"{out}/orders.tmp", "w") as f:
    for i in range(1, N_O + 1):
        ts = t0 + timedelta(seconds=i * span // N_O)
        f.write(f"{i}\t{R.randrange(1, N_C + 1)}\t{ts:%Y-%m-%d %H:%M:%S}\t{R.choice(ST)}\t{R.randrange(100, 100000) / 100:.2f}\t{R.getrandbits(320):080x}\n")
os.rename(f"{out}/orders.tmp", f"{out}/orders.tsv")
