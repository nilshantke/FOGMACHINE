# tools/daily_alive_trend_simple.py
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
BASE_PATH = Path("results/wenningstedt/run_00") # <-- set this
CSV_PATH   = BASE_PATH/"gt_objects.csv"   
PER_TYPE   = True
SHOW_PLOTS = True
SAVE_DIR   = BASE_PATH/"plots"
SKIP_FIRST_N_DAYS = 2  # Exclude the first N full days (warm-up)

DAY, HOUR = 24 * 3600, 3600


def _accumulate_overlap_per_hod(start_s: float, end_s: float, out24: np.ndarray) -> None:
    """
    Accumulate overlap (in seconds) with each hour-of-day [0..23] for the
    half-open interval [start_s, end_s). Results are added into out24 in place.
    """
    if not (np.isfinite(start_s) and np.isfinite(end_s)) or end_s <= start_s:
        return
    day0 = int(np.floor(start_s / DAY))
    day1 = int(np.floor((end_s - 1e-12) / DAY))
    for d in range(day0, day1 + 1):
        d0 = max(start_s, d * DAY)
        d1 = min(end_s, (d + 1) * DAY)
        h0 = int(np.floor((d0 - d * DAY) / HOUR))
        h1 = int(np.floor((d1 - d * DAY - 1e-12) / HOUR))
        for h in range(h0, h1 + 1):
            hb = d * DAY + h * HOUR
            he = hb + HOUR
            overlap = max(0.0, min(d1, he) - max(d0, hb))
            if overlap > 0:
                out24[h % 24] += overlap


def _load_intervals(csv_path: Path) -> pd.DataFrame:
    """
    Read CSV and return a cleaned DataFrame with valid (spawn_time, deletion_time) intervals.
    """
    df = pd.read_csv(csv_path)
    for c in ("spawn_time", "deletion_time"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["spawn_time", "deletion_time"])
    df = df[df["deletion_time"] > df["spawn_time"]]
    if df.empty:
        raise ValueError("No valid (spawn_time, deletion_time) intervals found.")
    return df


def _spawn_based_window(df: pd.DataFrame, skip_days: int) -> tuple[float, float]:
    """
    Define the analysis window solely from spawn times (as requested):
      - win_start: max(min_spawn_time, skip_days * DAY)
      - win_end:   end of the day that contains max_spawn_time
                   i.e., (floor(max_spawn_time/DAY) + 1) * DAY
    """
    smin = float(df["spawn_time"].min())
    smax = float(df["spawn_time"].max())
    win_start = max(skip_days * DAY, smin)
    win_end = (np.floor(smax / DAY) + 1.0) * DAY
    if win_end <= win_start:
        raise ValueError("Analysis window is empty after spawn-based trimming.")
    return float(win_start), float(win_end)


def _denom_for_window(win_start: float, win_end: float) -> np.ndarray:
    """
    Compute exposure per hour-of-day for the analysis window [win_start, win_end).
    The effective number of days based on spawn time is (win_end - win_start)/DAY.
    """
    denom_sec = np.zeros(24, dtype=float)
    _accumulate_overlap_per_hod(win_start, win_end, denom_sec)
    return denom_sec


def _trend_from_intervals_window(sub: pd.DataFrame,
                                 win_start: float,
                                 win_end: float,
                                 denom_sec: np.ndarray) -> pd.DataFrame:
    """
    Clip each interval to [win_start, win_end) and compute mean_alive(h) = occ(h)/denom(h).
    Additionally, if deletion_time exceeds the last spawn day, cap it at win_end
    (i.e., treat it as 'up to 24h of the max spawn day').
    """
    occ_sec = np.zeros(24, dtype=float)
    s_arr = sub["spawn_time"].to_numpy(float)
    e_arr = sub["deletion_time"].to_numpy(float)

    for s, e in zip(s_arr, e_arr):
        s2 = max(s, win_start)
        # Enforce the rule: cap deletions beyond the last spawn day to the day end (win_end)
        e2 = min(e, win_end)
        if e2 > s2:
            _accumulate_overlap_per_hod(s2, e2, occ_sec)

    mean_alive = np.divide(occ_sec, denom_sec, out=np.zeros_like(occ_sec), where=denom_sec > 0)
    return pd.DataFrame({"hour": np.arange(24, dtype=int), "mean_alive": mean_alive})


def compute_daily_alive_trend_and_days(csv_path: Path,
                                       per_type: bool = False,
                                       skip_days: int = SKIP_FIRST_N_DAYS):
    """
    Return (res, n_days_spawn_based, window_info) where:
      - res: DataFrame (if per_type=False) or dict[type -> DataFrame] (if per_type=True),
             each DataFrame has columns ['hour', 'mean_alive'].
      - n_days_spawn_based: number of days derived from spawn_time only:
             (win_end - win_start) / DAY, where win_end is the end of the max spawn day.
      - window_info: dict with window metadata.

    Intervals are clipped to the spawn-based window. Deletion times beyond the last
    spawn day are capped at the last spawn-day boundary (win_end).
    """
    df = _load_intervals(csv_path)
    win_start, win_end = _spawn_based_window(df, skip_days)
    denom_sec = _denom_for_window(win_start, win_end)

    if per_type:
        res = {str(t): _trend_from_intervals_window(s, win_start, win_end, denom_sec)
               for t, s in df.groupby("type", dropna=False)}
    else:
        res = _trend_from_intervals_window(df, win_start, win_end, denom_sec)

    n_days_spawn_based = (win_end - win_start) / DAY
    window_info = {
        "win_start": win_start,
        "win_end": win_end,
        "skip_days": skip_days,
        "n_days_spawn_based": n_days_spawn_based,
        "based_on": "spawn_time",
    }
    return res, n_days_spawn_based, window_info


def plot_trend(df: pd.DataFrame, title: str, show: bool = True,
               save_dir: Path | None = None, stem: str = "daily_trend"):
    """
    Single-series plot (bar chart) for one trend DataFrame.
    """
    plt.figure(figsize=(9, 5))
    plt.bar(df["hour"], df["mean_alive"], edgecolor="black")
    plt.xlabel("Hour of day")
    plt.ylabel("Mean # objects alive")
    plt.title(title)
    plt.xticks(range(24))
    plt.grid(True, linestyle="--", alpha=0.5)
    plt.tight_layout()
    if save_dir:
        save_dir.mkdir(parents=True, exist_ok=True)
        plt.savefig(save_dir / f"{stem}.svg", bbox_inches="tight")
        plt.savefig(save_dir / f"{stem}.png", dpi=200, bbox_inches="tight")
    if show:
        plt.show()
    plt.close()


def _trends_dict_to_wide(trends: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """
    Convert dict[type -> DataFrame(hour, mean_alive)] into a wide table
    with columns ['hour', type1, type2, ...].
    """
    wide = pd.DataFrame({"hour": np.arange(24, dtype=int)})
    for typ, d in trends.items():
        wide = wide.merge(d[["hour", "mean_alive"]].rename(columns={"mean_alive": str(typ)}),
                          on="hour", how="left")
    return wide


def plot_multi_trend(trends: dict[str, pd.DataFrame], n_days: float,
                     skip_days: int,
                     title: str = "Mean # objects alive per hour-of-day (by type)",
                     show: bool = True, save_dir: Path | None = None,
                     stem: str = "daily_trend_all_types"):
    """
    Overlay all object types in a single figure (distinct colors/legend).
    """
    plt.figure(figsize=(10.5, 6))
    for typ, d in sorted(trends.items(), key=lambda kv: kv[0]):
        plt.plot(d["hour"].to_numpy(),
                 d["mean_alive"].to_numpy(),
                 marker="o", linewidth=1.8, label=str(typ))
    plt.xlabel("Hour of day")
    plt.ylabel("Mean # objects alive")
    plt.title(f"{title}\nAveraged over ≈{n_days:.2f} day(s) (spawn-time based), "
              f"after skipping first {skip_days} day(s)")
    plt.xticks(range(24))
    plt.grid(True, linestyle="--", alpha=0.5)
    plt.legend(title="Object type", ncols=2, frameon=True)
    plt.tight_layout()

    if save_dir:
        save_dir.mkdir(parents=True, exist_ok=True)
        plt.savefig(save_dir / f"{stem}.svg", bbox_inches="tight")
        plt.savefig(save_dir / f"{stem}.png", dpi=200, bbox_inches="tight")
        _trends_dict_to_wide(trends).to_csv(save_dir / f"{stem}.csv", index=False)

    if show:
        plt.show()
    plt.close()


if __name__ == "__main__":
    res, n_days, info = compute_daily_alive_trend_and_days(
        CSV_PATH, per_type=PER_TYPE, skip_days=SKIP_FIRST_N_DAYS
    )

    print(f"Analysis window (spawn-based): [{info['win_start']:.1f}s, {info['win_end']:.1f}s), "
          f"skipped first {info['skip_days']} day(s); effective days: {n_days:.3f}")

    if isinstance(res, dict):
        for typ, d in res.items():
            print(f"\nType: {typ}")
            print(d.to_string(index=False, float_format=lambda x: f"{x:.3f}"))
        plot_multi_trend(res, n_days=n_days, skip_days=SKIP_FIRST_N_DAYS,
                         show=SHOW_PLOTS, save_dir=SAVE_DIR, stem="daily_trend_all_types")
        if SAVE_DIR:
            _trends_dict_to_wide(res).to_csv(SAVE_DIR / "daily_trend_all_types.csv", index=False)
    else:
        d = res
        print(d.to_string(index=False, float_format=lambda x: f"{x:.3f}"))
        plot_trend(d, title=f"Mean alive per HOD — all types (≈{n_days:.2f} d after skip, spawn-based)",
                   show=SHOW_PLOTS, save_dir=SAVE_DIR, stem="daily_trend")
        if SAVE_DIR:
            d.to_csv(SAVE_DIR / "daily_trend.csv", index=False)
