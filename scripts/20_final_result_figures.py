"""Paper figures: results of the final model, overall and per province.

    uv run python scripts/20_final_result_figures.py

Reads the committed result tables only (no checkpoint, no prediction file) and writes, as .png
and .pdf, into "outputs/final_reference/figures/shown in the paper/":

    final_by_horizon    error, coverage and interval width against the forecast hour, five
                        provinces pooled (final_by_horizon.csv, mean of 5 seeds);
    final_by_province   RMSE, MAE, CRPS, R2, coverage and interval width per province
                        (final_by_city.csv, mean of 5 seeds, error bars = sd over seeds);
    own_vs_shared       one model per province minus the shared model, per province
                        (outputs/ablation/ablation_paired.csv, 2 seeds, 95% block-bootstrap CI).

All values are test period, daylight hours.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

from merve_solar import paper_style as ps
from merve_solar.config import CITIES, OUTPUTS_DIR

FINAL_DIR = OUTPUTS_DIR / "final_reference"
FIG_DIR = FINAL_DIR / "figures" / "shown in the paper"
BLUE, ORANGE, PURPLE = ps.ACCENT, "#eb6834", "#4a3aa7"
NOMINAL = 0.95


def _clean(ax, grid_axis):
    ax.grid(False)
    ax.grid(True, axis=grid_axis)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


def figure_by_horizon(h: pd.DataFrame) -> None:
    x = h["horizon_step"]
    with plt.rc_context(ps.PAPER_RC):
        fig = plt.figure(figsize=(ps.FULL_WIDTH_IN, 4.5), layout="constrained")
        grid = fig.add_gridspec(2, 2)
        top, left, right = (fig.add_subplot(g) for g in (grid[0, :], grid[1, 0], grid[1, 1]))

        for metric, color, marker in (("RMSE", BLUE, "o"), ("MAE", ORANGE, "s"),
                                      ("CRPS", PURPLE, "^")):
            top.plot(x, h[f"{metric}_mean"], color=color, marker=marker, ms=3.5)
            top.annotate(metric, (24, h[f"{metric}_mean"].iloc[-1]), xytext=(6, 0),
                         textcoords="offset points", va="center", fontsize=7)
        top.set_ylim(0, 110)
        top.set_ylabel("Error (W/m²)")
        top.set_title("(a) Forecast error")

        for ax, col, scale_top in ((left, "CP", None), (right, "MPIW", 450)):
            ax.plot(x, h[f"{col}_raw_mean"], color=ORANGE, marker="s", ms=3,
                    label="before conformal correction")
            ax.plot(x, h[f"{col}_mean"], color=BLUE, marker="o", ms=3, label="final model")
        left.axhline(NOMINAL, color=ps.INK_SECONDARY, lw=0.8, ls="--", zorder=1)
        left.text(24, NOMINAL + 0.012, "target 0.95", ha="right", va="bottom", fontsize=6.2,
                  color=ps.INK_SECONDARY)
        left.set_ylim(0.7, 1.0)
        left.set_ylabel("Coverage probability CP")
        left.set_title("(b) Coverage of the 95% interval")
        left.legend(loc="lower left")
        right.set_ylim(0, 450)
        right.set_ylabel("Mean width MPIW (W/m²)")
        right.set_title("(c) Width of the 95% interval")
        for ax in (top, left, right):
            _clean(ax, "y")
            ax.set_xticks([1, 6, 12, 18, 24])
            ax.set_xlabel("Forecast hour ahead")
        top.set_xlim(0.3, 25.6)
        ps.save_figure(fig, FIG_DIR / "final_by_horizon")


def figure_by_province(t: pd.DataFrame) -> None:
    rows = [*CITIES, "Aggregate"]
    t = t.set_index("group").loc[rows]
    y = np.arange(len(rows))[::-1].astype(float)
    y[-1] -= 0.35  # set the pooled row apart from the provinces
    names = [*CITIES, "All five"]
    colors = [BLUE] * len(CITIES) + [ps.INK_MUTED]

    with plt.rc_context(ps.PAPER_RC):
        fig, axes = plt.subplots(2, 3, figsize=(ps.FULL_WIDTH_IN, 4.1), layout="constrained",
                                 sharey=True)
        bars = [("RMSE", "RMSE (W/m²)", "{:.1f}"), ("MAE", "MAE (W/m²)", "{:.1f}"),
                ("CRPS", "CRPS (W/m²)", "{:.1f}"), ("MPIW", "MPIW (W/m²)", "{:.0f}")]
        panel = {"RMSE": axes[0, 0], "MAE": axes[0, 1], "CRPS": axes[0, 2],
                 "R2": axes[1, 0], "CP": axes[1, 1], "MPIW": axes[1, 2]}
        for metric, label, fmt in bars:
            ax, v, sd = panel[metric], t[f"{metric}_mean"], t[f"{metric}_sd"]
            ax.barh(y, v, height=0.62, color=colors, xerr=sd,
                    error_kw=dict(elinewidth=0.8, capsize=1.5, ecolor=ps.INK))
            for yi, vi, si in zip(y, v, sd):
                ax.text(vi + si + 0.02 * v.max(), yi, fmt.format(vi), va="center", fontsize=6.5)
            ax.set_xlim(0, v.max() * 1.22)
            ax.set_xlabel(label)

        ax = panel["R2"]
        ax.scatter(t["R2_mean"], y, s=26, color=colors, zorder=3)
        for yi, vi in zip(y, t["R2_mean"]):
            ax.text(vi - 0.007, yi, f"{vi:.3f}", va="center", ha="right", fontsize=6.5)
        ax.set_xlim(0.78, 0.95)
        ax.set_xlabel("R² (axis does not start at 0)")

        ax = panel["CP"]
        ax.axvline(NOMINAL, color=ps.INK_SECONDARY, lw=0.8, ls="--", zorder=1)
        ax.hlines(y, t["CP_raw_mean"], t["CP_mean"], color=ps.AXIS, lw=1.5, zorder=2)
        ax.scatter(t["CP_raw_mean"], y, s=26, marker="s", color=ORANGE, zorder=3)
        ax.scatter(t["CP_mean"], y, s=26, color=BLUE, zorder=3)
        for yi, raw, vi in zip(y, t["CP_raw_mean"], t["CP_mean"]):
            ax.text(raw - 0.012, yi, f"{raw:.2f}", va="center", ha="right", fontsize=6.5)
            ax.text(vi + 0.012, yi, f"{vi:.3f}", va="center", ha="left", fontsize=6.5)
        ax.set_xlim(0.64, 1.05)
        ax.set_xticks([0.7, 0.8, 0.9, 1.0])
        ax.set_xlabel("CP (dashed: target 0.95)")

        for key, letter in zip(("RMSE", "MAE", "CRPS", "R2", "CP", "MPIW"), "abcdef"):
            panel[key].set_title(f"({letter}) " + {"R2": "R²", "CP": "Coverage",
                                                    "MPIW": "Interval width"}.get(key, key))
            _clean(panel[key], "x")
        axes[0, 0].set_yticks(y, names)
        for ax in axes.flat:
            ax.tick_params(axis="y", length=0)
        fig.legend(handles=[Line2D([], [], marker="s", ls="", color=ORANGE, ms=5,
                                   label="coverage before conformal correction"),
                            Line2D([], [], marker="o", ls="", color=BLUE, ms=5,
                                   label="final model"),
                            Line2D([], [], marker="o", ls="", color=ps.INK_MUTED, ms=5,
                                   label="all five provinces pooled")],
                   loc="outside lower center", ncols=3)
        ps.save_figure(fig, FIG_DIR / "final_by_province")


def figure_own_vs_shared(p: pd.DataFrame) -> None:
    p = p[(p["arm"] == "per_city_mc_dropout") & (p["reference"] == "global_mc_dropout")]
    rows = [*CITIES, "Aggregate"]
    y = np.arange(len(rows))[::-1].astype(float)
    y[-1] -= 0.35
    with plt.rc_context(ps.PAPER_RC):
        fig, axes = plt.subplots(1, 3, figsize=(ps.FULL_WIDTH_IN, 2.6), layout="constrained",
                                 sharey=True, sharex=True)
        for ax, metric, letter in zip(axes, ("RMSE", "MAE", "CRPS"), "abc"):
            block = p[p["metric"] == metric].set_index("group").loc[rows]
            for yi, (_, r) in zip(y, block.iterrows()):
                ax.errorbar(r["diff_mean"], yi, fmt="o" if r["real"] else "D", ms=4.5,
                            mfc=BLUE if r["real"] else ps.WHITE,
                            color=BLUE if r["real"] else ps.INK_MUTED, elinewidth=1.3,
                            xerr=[[r["diff_mean"] - r["ci_low"]], [r["ci_high"] - r["diff_mean"]]])
            ax.axvline(0, color=ps.INK, lw=0.8, zorder=1)
            _clean(ax, "x")
            ax.set_title(f"({letter}) {metric}")
            ax.set_xlabel(f"Difference in {metric} (W/m²)")
            ax.tick_params(axis="y", length=0)
        axes[0].set_yticks(y, [*CITIES, "All five"])
        axes[0].set_xlim(-3, 5)
        fig.legend(handles=[Line2D([], [], marker="o", color=BLUE, ms=4.5, lw=1.3,
                                   label="real difference"),
                            Line2D([], [], marker="D", color=ps.INK_MUTED, mfc=ps.WHITE, ms=4.5,
                                   lw=1.3, label="not a real difference")],
                   loc="outside lower center", ncols=2,
                   title="Own model minus shared model; right of zero: the shared model is better")
        ps.save_figure(fig, FIG_DIR / "own_vs_shared")


def main():
    figure_by_horizon(pd.read_csv(FINAL_DIR / "final_by_horizon.csv"))
    figure_by_province(pd.read_csv(FINAL_DIR / "final_by_city.csv"))
    figure_own_vs_shared(pd.read_csv(OUTPUTS_DIR / "ablation" / "ablation_paired.csv"))
    print(f"wrote {FIG_DIR}/{{final_by_horizon,final_by_province,own_vs_shared}}.{{png,pdf}}")


if __name__ == "__main__":
    main()
