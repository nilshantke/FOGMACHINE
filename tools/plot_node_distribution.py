#!/usr/bin/env python3
# tools/plot_distributions_from_manifest.py
"""
Load models listed in one or more CSV manifests and plot/save their 1D PDFs.

Key additions:
- Accept multiple --csv files (e.g., GT and OBS manifests).
- Optional --csv-labels to tag curves per manifest (shown in legend).
- Overlay by node_id to compare the same node across folders.

Typical usage
-------------
# Compare same node across two folders (two manifests), overlay in one plot:
python tools/plot_distributions_from_manifest.py \
  --csv estimator/results/gt/gmm/models_manifest.csv \
  --csv estimator/results/obs/gmm/models_manifest.csv \
  --csv-labels GT OBS \
  --group-by node_id --node-id 002c62af-c072-4df4-b6b4-74e2ae614ef0 \
  --x-unit hours --period 86400 --grid 2048 --save-svg --show

# Per-row plots from multiple manifests (source label in title/filename):
python tools/plot_distributions_from_manifest.py \
  --csv A.csv --csv B.csv --csv-labels A B --save-png

Notes
-----
- Each manifest must have: node_id,obj_type,run_idx,method,model_file.
- Models can be stored as (model, meta/mean_arrivals, ...) tuples; we unpack via estimator.utils.unpack_tuple().
- The variable is 1D; change --period/--xmin as needed.
"""

from __future__ import annotations
from pathlib import Path
import argparse
import sys
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

# add project root to sys.path to import helper
sys.path.append(str(Path(__file__).resolve().parents[1]))
from estimator.utils import unpack_tuple  # expects joblib payloads like (model, ...)

try:
    import joblib
except Exception as e:
    print("ERROR: joblib is required to load model files. pip install joblib", file=sys.stderr)
    raise


# --------------------------- Evaluation helpers --------------------------------

def evaluate_logpdf(model, x: np.ndarray) -> np.ndarray:
    """
    Evaluate log-pdf for a 1D model supporting .score_samples.
    Falls back to model['model'] if a dict wrapper is used.
    """
    m = model["model"] if isinstance(model, dict) and "model" in model else model
    if not hasattr(m, "score_samples"):
        raise TypeError(f"Model type {type(model)} does not expose .score_samples().")
    X = np.atleast_2d(x).T  # shape (n, 1)
    return m.score_samples(X)  # log-density


def evaluate_pdf(model, x: np.ndarray) -> np.ndarray:
    """pdf = exp(logpdf)."""
    return np.exp(evaluate_logpdf(model, x))


# --------------------------- Plotting utilities --------------------------------

def _unit_scale(x: np.ndarray, unit: str, period: float) -> tuple[np.ndarray, str]:
    """Convert abscissa to requested unit for plotting."""
    if unit == "seconds":
        return x, "Seconds"
    if unit == "hours":
        return x / 3600.0, "Hours"
    if unit == "unit":
        return (x - x.min()) / (period if period > 0 else max(x.max() - x.min(), 1.0)), "Normalized unit interval"
    raise ValueError(f"Unknown x-unit: {unit}")


def plot_single(x: np.ndarray, y: np.ndarray, title: str,
                x_label: str, output_base: Path | None,
                save_png: bool, save_svg: bool, show: bool,
                csv_meta: dict | None = None, save_csv: bool = False):
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(x, y, linewidth=1.8)
    ax.set_xlabel(x_label)
    ax.set_ylabel("Probability density")
    ax.set_title(title)
    ax.grid(True, linestyle="--", alpha=0.5)
    fig.tight_layout()

    if output_base is not None:
        output_base.parent.mkdir(parents=True, exist_ok=True)
        if save_png:
            fig.savefig(output_base.with_suffix(".png"), dpi=200, bbox_inches="tight")
        if save_svg:
            fig.savefig(output_base.with_suffix(".svg"), bbox_inches="tight")
        if save_csv:
            dfc = pd.DataFrame({"x": x, "pdf": y})
            if csv_meta:
                for k, v in csv_meta.items():
                    dfc[k] = v
            dfc.to_csv(output_base.with_suffix(".csv"), index=False)

    if show:
        plt.show()
    plt.close(fig)


def plot_overlay(curves: list[tuple[str, np.ndarray, np.ndarray]],
                 title: str, x_label: str, output_base: Path | None,
                 save_png: bool, save_svg: bool, show: bool):
    fig, ax = plt.subplots(figsize=(10.5, 6))
    for label, x, y in curves:
        ax.plot(x, y, linewidth=1.8, label=label)
    ax.set_xlabel(x_label)
    ax.set_ylabel("Probability density")
    ax.set_title(title)
    ax.grid(True, linestyle="--", alpha=0.5)
    ax.legend(title="Series", ncols=2, frameon=True)
    fig.tight_layout()

    if output_base is not None:
        output_base.parent.mkdir(parents=True, exist_ok=True)
        if save_png:
            fig.savefig(output_base.with_suffix(".png"), dpi=200, bbox_inches="tight")
        if save_svg:
            fig.savefig(output_base.with_suffix(".svg"), bbox_inches="tight")

    if show:
        plt.show()
    plt.close(fig)

def export_model_to_csv(model, node_id, obj_type, run_idx, method, output_base: Path, mean_arrivals):
    """Export model parameters (supports sklearn GaussianMixture)."""
    m = model["model"] if isinstance(model, dict) and "model" in model else model

    rows = []
    if hasattr(m, "means_") and hasattr(m, "covariances_") and hasattr(m, "weights_"):
        for k in range(m.n_components):
            rows.append({
                "node_id": node_id,
                "obj_type": obj_type,
                "run_idx": run_idx,
                "method": method,
                "component": k,
                "weight": m.weights_[k],
                "mean": m.means_[k][0],
                "variance": m.covariances_[k][0][0] if m.covariances_.ndim == 3 else m.covariances_[k],
                "mean_arrivals": mean_arrivals,
            })
    else:
        raise TypeError(f"Unsupported model type: {type(m)}")

    df = pd.DataFrame(rows)
    output_base.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_base.with_suffix(".csv"), index=False)




# --------------------------- Main routine --------------------------------------

def main():
    p = argparse.ArgumentParser(description="Plot PDFs from one or more manifests of joblib models.")
    p.add_argument("--csv", action="append", required=True, type=Path,
                   help="Path to models_and_manifest.csv. Pass multiple times to compare folders.")
    p.add_argument("--csv-labels", nargs="*", default=None,
                   help="Optional labels (same length/order as --csv). Defaults to CSV stem names.")
    p.add_argument("--output-dir", type=Path, default=Path("tools/plots"),
                   help="Directory to store figures/CSVs")
    p.add_argument("--group-by", choices=["none", "node_id", "obj_type", "run_idx", "method", "source"],
                   default="none", help="Overlay all entries sharing this key into one figure")
    p.add_argument("--node-id", type=str, default=None, help="Filter to a specific node_id")
    p.add_argument("--types", nargs="*", default=None, help="Filter by obj_type(s)")
    p.add_argument("--methods", nargs="*", default=None, help="Filter by method(s), e.g., gmm")
    p.add_argument("--xmin", type=float, default=0.0, help="Domain start (same unit as the model input)")
    p.add_argument("--period", type=float, default=24*3600.0,
                   help="Domain period; x runs from xmin to xmin+period")
    p.add_argument("--grid", type=int, default=2048, help="Number of evaluation points")
    p.add_argument("--x-unit", choices=["seconds", "hours", "unit"], default="hours",
                   help="Abscissa unit for plotting")
    p.add_argument("--save-png", action="store_true")
    p.add_argument("--save-svg", action="store_true")
    p.add_argument("--save-csv", action="store_true",
                   help="Save (x,pdf) for each curve next to the figure")
    p.add_argument("--show", action="store_true", help="Display figures interactively")
    args = p.parse_args()

    if args.period <= 0 or args.grid < 8:
        raise ValueError("Choose period > 0 and grid >= 8.")

    # Load all manifests and tag with 'source'
    dfs = []
    for idx, csv_path in enumerate(args.csv):
        if not csv_path.exists():
            print(f"[WARN] Missing CSV: {csv_path}", file=sys.stderr)
            continue
        df_i = pd.read_csv(csv_path)
        required = {"node_id", "obj_type", "run_idx", "method", "model_file"}
        missing = required - set(df_i.columns)
        if missing:
            raise ValueError(f"{csv_path} missing required columns: {sorted(missing)}")
        label = (args.csv_labels[idx] if args.csv_labels and idx < len(args.csv_labels)
                 else csv_path.stem)
        df_i = df_i.copy()
        df_i["source"] = str(label)
        dfs.append(df_i)

    if not dfs:
        print("No manifests could be loaded.", file=sys.stderr)
        return

    df = pd.concat(dfs, ignore_index=True)

    # Apply filters across the combined table
    if args.node_id:
        df = df[df["node_id"] == args.node_id]
    if args.types:
        df = df[df["obj_type"].isin(args.types)]
    if args.methods:
        df = df[df["method"].isin(args.methods)]
    if df.empty:
        print("No rows left after filtering.", file=sys.stderr)
        return

    # Evaluation grid (one period)
    x = np.linspace(args.xmin, args.xmin + args.period, args.grid, endpoint=False)
    x_plot, xlab = _unit_scale(x, args.x_unit, args.period)

    outdir = args.output_dir

    if args.group_by == "none":
        # One figure per row (include 'source' in title/stem)
        for i, row in df.reset_index(drop=True).iterrows():
            model_path = Path(row["model_file"])
            if not model_path.exists():
                print(f"[WARN] Missing model file: {model_path}", file=sys.stderr)
                continue
            try:
                payload = joblib.load(model_path)
                model, mean_arrivals = unpack_tuple(payload)
                pdf = evaluate_pdf(model, x)
            except Exception as e:
                print(f"[ERROR] Failed to load/evaluate {model_path}: {e}", file=sys.stderr)
                continue

            title = (f"PDF — [{row['source']}] node={row['node_id'][:8]}… | "
                     f"type={row['obj_type']} | run={row['run_idx']} | method={row['method']}")
            stem = (f"{i:05d}_{row['source']}_{row['obj_type']}_{row['method']}_"
                    f"{row['node_id'][:8]}_run_{row['run_idx']}")
            output_base = outdir / "per_row" / stem

            meta = {
                "source": row["source"],
                "node_id": row["node_id"],
                "obj_type": row["obj_type"],
                "run_idx": row["run_idx"],
                "method": row["method"],
                "model_file": str(model_path)
            }
            plot_single(x_plot, pdf, title, xlab, output_base,
                        save_png=args.save_png, save_svg=args.save_svg,
                        show=args.show, csv_meta=meta, save_csv=args.save_csv)
            if args.save_csv:
                export_model_to_csv(model,
                                    node_id=row["node_id"],
                                    obj_type=row["obj_type"],
                                    run_idx=row["run_idx"],
                                    method=row["method"],
                                    output_base=output_base,
                                    mean_arrivals=mean_arrivals)
    else:
        # Overlay by a grouping key (e.g., node_id), mixing sources inside the group
        group_key = args.group_by
        for gval, sub in df.groupby(group_key):
            curves = []
            for _, row in sub.iterrows():
                model_path = Path(row["model_file"])
                if not model_path.exists():
                    print(f"[WARN] Missing model file: {model_path}", file=sys.stderr)
                    continue
                try:
                    payload = joblib.load(model_path)
                    model, mean_arrivals = unpack_tuple(payload)
                    pdf = evaluate_pdf(model, x)
                except Exception as e:
                    print(f"[ERROR] Failed to load/evaluate {model_path}: {e}", file=sys.stderr)
                    continue
                # Include the manifest label to distinguish folders
                label = f"[{row['source']}] {row['obj_type']} (run {row['run_idx']}, {row['method']})"
                curves.append((label, x_plot, pdf))

            if not curves:
                continue

            title = f"PDF overlay by {group_key} = {gval}"
            stem = f"groupby_{group_key}_{str(gval).replace('/', '_')}"
            output_base = outdir / f"overlay_by_{group_key}" / stem
            plot_overlay(curves, title, xlab, output_base,
                         save_png=args.save_png, save_svg=args.save_svg,
                         show=args.show)

            if args.save_csv:
                export_model_to_csv(model,
                                    node_id=row["node_id"],
                                    obj_type=row["obj_type"],
                                    run_idx=row["run_idx"],
                                    method=row["method"],
                                    output_base=output_base,
                                    mean_arrivals=mean_arrivals)

if __name__ == "__main__":
    main()
