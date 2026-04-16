"""
profile_io.py
-------------
Benchmarks three saving strategies side-by-side:
  - 'mem'     : original in-memory accumulation, flush at end (flush_to_disk=False, csv)
  - 'stream'  : incremental CSV writes via buffered DictWriter  (flush_to_disk=True,  csv)
  - 'parquet' : incremental CSV writes + parquet conversion at end (flush_to_disk=True, parquet)

Usage:
    python profile_io.py                          # uses profiling/config_short
    python profile_io.py --config profiling/config_heavy
    python profile_io.py --config profiling/config_heavy --runs 3

Results are printed to stdout and saved under profiling/results/.
"""

from __future__ import annotations

import argparse
import datetime
import threading
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
import psutil
from tqdm import tqdm

from des4sg.linear_density_penalty_model import LinearDensityPenaltyModel
from des4sg.sim import SimulationManager


# ---------------------------------------------------------------------------
# Configuration (overridden by CLI args)
# ---------------------------------------------------------------------------
DEFAULT_CONFIG_DIR  = Path("profiling/config_short")
OUTPUT_BASE_DIR     = Path("profiling/io_comparison_output")
RESULTS_DIR         = Path("profiling/results")
DEFAULT_RUNS        = 3


# ---------------------------------------------------------------------------
# RSS sampler — polls OS-level resident set size every RSS_INTERVAL_S seconds
# ---------------------------------------------------------------------------
RSS_INTERVAL_S = 0.05  # 50 ms

class RssSampler:
    """Background thread that records peak RSS (MB) of the current process."""

    def __init__(self):
        self._proc   = psutil.Process()
        self._peak   = 0.0
        self._stop   = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._peak = self._proc.memory_info().rss
        self._stop.clear()
        self._thread.start()

    def stop(self) -> float:
        """Stop sampling and return peak RSS in MB."""
        self._stop.set()
        self._thread.join()
        return self._peak / 1024 / 1024

    def _run(self):
        while not self._stop.is_set():
            try:
                rss = self._proc.memory_info().rss
                if rss > self._peak:
                    self._peak = rss
            except psutil.NoSuchProcess:
                break
            self._stop.wait(RSS_INTERVAL_S)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
@dataclass
class RunResult:
    strategy: str
    run_id: int
    wall_time_s: float
    peak_rss_mb: float


def run_simulation(
    strategy: Literal["mem", "stream", "parquet"],
    run_id: int,
    sim_output_dir: Path,
    config_dir: Path,
) -> RunResult:
    flush = strategy in ("stream", "parquet")
    fmt   = "parquet" if strategy == "parquet" else "csv"

    sim_manager = SimulationManager(str(config_dir), str(sim_output_dir))

    sampler = RssSampler()
    sampler.start()
    t0 = time.perf_counter()

    sim = sim_manager.create_simulation(
        name=f"{strategy}_run_{run_id:02d}",
        penalty_model_class=LinearDensityPenaltyModel,
        console_output=False,
        save_scene_graphs=False,
        save_adr_states=True,
        flush_to_disk=flush,
        output_format=fmt,
    )
    sim.run()

    wall_time = time.perf_counter() - t0
    peak_rss  = sampler.stop()

    return RunResult(
        strategy=strategy,
        run_id=run_id,
        wall_time_s=wall_time,
        peak_rss_mb=peak_rss,
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Benchmark IO saving strategies")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_DIR,
                        help="Path to simulation config directory")
    parser.add_argument("--runs", type=int, default=DEFAULT_RUNS,
                        help="Number of repetitions per strategy")
    args = parser.parse_args()

    config_dir     = args.config
    number_of_runs = args.runs

    OUTPUT_BASE_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Config:    {config_dir}")
    print(f"Runs/strat:{number_of_runs}")
    print(f"RSS poll:  {RSS_INTERVAL_S*1000:.0f} ms")

    strategies = ["mem", "stream", "parquet"]
    all_results: list[RunResult] = []

    for strategy in strategies:
        print(f"\n{'='*50}")
        print(f"Strategy: {strategy}  ({number_of_runs} runs)")
        print(f"{'='*50}")
        for i in tqdm(range(number_of_runs), desc=strategy):
            result = run_simulation(strategy, i, OUTPUT_BASE_DIR, config_dir)
            all_results.append(result)
            tqdm.write(
                f"  run {i}: {result.wall_time_s:.2f}s  |  peak RSS {result.peak_rss_mb:.1f} MB"
            )

    # ------------------------------------------------------------------
    # Aggregate
    # ------------------------------------------------------------------
    df = pd.DataFrame([asdict(r) for r in all_results])

    summary = (
        df.groupby("strategy")
        .agg(
            wall_time_mean=("wall_time_s",   "mean"),
            wall_time_std= ("wall_time_s",   "std"),
            wall_time_min= ("wall_time_s",   "min"),
            wall_time_max= ("wall_time_s",   "max"),
            peak_rss_mean= ("peak_rss_mb",   "mean"),
            peak_rss_std=  ("peak_rss_mb",   "std"),
            peak_rss_min=  ("peak_rss_mb",   "min"),
            peak_rss_max=  ("peak_rss_mb",   "max"),
            n_runs=        ("run_id",         "count"),
        )
        .reset_index()
    )

    # Compute speed-up and RSS-reduction relative to 'mem' baseline
    baseline_time = summary.loc[summary.strategy == "mem", "wall_time_mean"].values[0]
    baseline_rss  = summary.loc[summary.strategy == "mem", "peak_rss_mean"].values[0]
    summary["speedup_vs_mem"]       = baseline_time / summary["wall_time_mean"]
    summary["rss_reduction_pct"]    = (baseline_rss - summary["peak_rss_mean"]) / baseline_rss * 100

    # ------------------------------------------------------------------
    # Print
    # ------------------------------------------------------------------
    pd.set_option("display.max_columns", None)
    pd.set_option("display.width", 140)
    print("\n" + "=" * 100)
    print("SUMMARY")
    print("=" * 100)
    cols = ["strategy", "wall_time_mean", "wall_time_std",
            "peak_rss_mean", "peak_rss_std", "speedup_vs_mem", "rss_reduction_pct", "n_runs"]
    print(summary[cols].to_string(index=False, float_format="{:.2f}".format))

    # ------------------------------------------------------------------
    # Save
    # ------------------------------------------------------------------
    ts = datetime.datetime.now().strftime("%Y-%m-%d-%H-%M-%S")
    config_tag = config_dir.name
    out_csv = RESULTS_DIR / f"{ts}_{config_tag}_io_comparison.csv"
    summary.to_csv(out_csv, index=False)
    print(f"\nResults saved to {out_csv}")

    detail_csv = RESULTS_DIR / f"{ts}_{config_tag}_io_comparison_detail.csv"
    df.to_csv(detail_csv, index=False)
    print(f"Per-run detail saved to {detail_csv}")


if __name__ == "__main__":
    main()
