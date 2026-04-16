import pandas as pd
from pathlib import Path
import numpy as np

# --- Parameters ---
BASE = Path("results/trier/run_00")
FILE = BASE / "orders.csv"
MIN_START_S = 48 * 3600  # 48 hours in seconds
adr_saftyfactor = 1.05
DAYS = 4

# --- Load CSV (only needed columns, safe conversion to numeric) ---
usecols = ["order_uuid", "time_started", "time_completed", "adr_uuid"]
df = pd.read_csv(FILE, usecols=usecols)

for c in ["time_started", "time_completed"]:
    df[c] = pd.to_numeric(df[c], errors="coerce")

# --- Filter: orders started after 48h and with a completed time ---
mask = (df["time_started"] > MIN_START_S) & (df["time_completed"].notna())
sel = df.loc[mask].copy()

# --- Compute execution durations (seconds) ---
sel["duration_s"] = sel["time_completed"] - sel["time_started"]

# Quality check: count negative durations (should not happen in valid data)
n_neg = int((sel["duration_s"] < 0).sum())
sel = sel.loc[sel["duration_s"] >= 0]

# --- Summary statistics ---
n = len(sel)
mean_s = float(sel["duration_s"].mean() * 2) if n else np.nan
median_s = float(sel["duration_s"].median() * 2) if n else np.nan


# Optional: per-ADR mean durations (seconds)
per_adr_mean_s = (
    sel.groupby("adr_uuid")["duration_s"].mean().sort_values()
    if n else pd.Series(dtype=float)
)

# --- Output helper ---1
def fmt_h(x): 
    return x / 3600 if pd.notna(x) else float("nan")

# --- Print results ---
print(f"N (eligible orders): {n}")
print(f"Excluded with negative duration: {n_neg}")
print(f"Mean duration:   {mean_s:.3f} s  ({fmt_h(mean_s):.3f} h)")
print(f"Median duration: {median_s:.3f} s  ({fmt_h(median_s):.3f} h)")


# Optional: print per-ADR statistics
# if not per_adr_mean_s.empty:
#     print("\nMean duration per ADR (s):")
#     print(per_adr_mean_s.to_string())

# --- Orders ---
 #number of orders per day
num_orders_per_day = len(df) / DAYS
print(f"num_order_per_day: {num_orders_per_day}")

# --ADRS ---
adrs_needed = num_orders_per_day / (3600 * 24) * mean_s * adr_saftyfactor 
print(f"ADRs needed: {adrs_needed}")