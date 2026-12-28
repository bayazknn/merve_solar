"""Validation-period charts: predicted and observed irradiance with both 95% intervals.

    uv run python scripts/22_validation_forecast_figures.py               # redraw from the CSVs
    uv run python scripts/22_validation_forecast_figures.py --run-metrics DIR   # rebuild them first

DIR is a run's metrics/ folder with calibration_predictions.npz (validation forecasts BEFORE the
conformal correction; not in git) and conformal_grid.csv (the correction factors). Two tables are
taken from it and committed in outputs/final_reference/, so the charts can be redrawn anywhere:
validation_example_days.csv and validation_interval_stats.csv.

Six charts (.png, .pdf) in "outputs/final_reference/figures/shown in the paper/validation/":
validation_all_provinces, and validation_<province> for each province.

Days are fixed by the calendar: 15-21 of the middle month of each season the validation period
covers (2024-09-03 to 2025-06-11, so no summer). Each day is one 24 h forecast issued at 00:00
local solar time. The conformal factors were FITTED on this same period, so the corrected interval
covers about 95% here by construction; the independent check is the test period (script 21).

These charts have their own look on purpose and do not use paper_style.py.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from merve_solar.config import CITIES, CITY_TO_ID, OUTPUTS_DIR

FINAL_DIR = OUTPUTS_DIR / "final_reference"
FIG_DIR = FINAL_DIR / "figures" / "shown in the paper" / "validation"
DAYS_CSV = FINAL_DIR / "validation_example_days.csv"
STATS_CSV = FINAL_DIR / "validation_interval_stats.csv"
LOOKBACK = 24
WEEKS = {"Autumn": "2024-10-15", "Winter": "2025-01-15", "Spring": "2025-04-15"}
N_DAYS, N_DAYS_ALL = 7, 3
Y_TOP = 1240

INK, INK_2, HAIRLINE = "#191919", "#666666", "#e8e8e8"
CONFORMAL, MC, LINE, OBSERVED = "#cfe3fc", "#86b9f3", "#1757ac", "#e65a10"
RC = {
    "font.family": "sans-serif", "font.sans-serif": ["Arial", "DejaVu Sans"], "font.size": 8,
    "text.color": INK, "axes.edgecolor": "#bdbdbd", "axes.linewidth": 0.7,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "xtick.color": INK_2, "ytick.color": INK_2, "xtick.labelsize": 7.5, "ytick.labelsize": 7.5,
    "xtick.major.size": 0, "ytick.major.size": 0, "pdf.fonttype": 42, "savefig.dpi": 300,
    "savefig.facecolor": "white",
}


def extract(metrics_dir: Path) -> None:
    z = {k: v for k, v in np.load(metrics_dir / "calibration_predictions.npz").items()}
    grid = pd.read_csv(metrics_dir / "conformal_grid.csv")
    if set(grid["mode"]) != {"city_horizon"}:
        raise ValueError("expected one factor per province and forecast hour")
    table = grid.pivot(index="city", columns="horizon_step", values="k_applied")
    k = np.empty_like(z["mean"], dtype=np.float64)
    for city in CITIES:
        k[z["city_id"] == CITY_TO_ID[city]] = table.loc[city].to_numpy()
    mean, y, day = z["mean"].astype(np.float64), z["y_true"], z["daylight"]
    limits = {"mc_lower": z["lower"], "mc_upper": z["upper"],
              "conformal_lower": mean + k * (z["lower"] - mean),
              "conformal_upper": mean + k * (z["upper"] - mean)}

    issue = pd.to_datetime(z["window_start"], unit="h") + pd.Timedelta(hours=LOOKBACK)
    rows = []
    for season, first in WEEKS.items():
        for city in CITIES:
            for n, date in enumerate(pd.date_range(first, periods=N_DAYS)):
                hit = np.flatnonzero((z["city_id"] == CITY_TO_ID[city]) & (issue == date))
                if len(hit) != 1:
                    raise RuntimeError(f"{city} {date}: {len(hit)} forecasts, expected 1")
                i = hit[0]
                rows.append(pd.DataFrame({
                    "season": season, "city": city, "day": n,
                    "hour": pd.date_range(date, periods=24, freq="h"), "daylight": day[i],
                    "observed": y[i], "predicted": mean[i],
                    **{name: v[i] for name, v in limits.items()}}))
    pd.concat(rows).to_csv(DAYS_CSV, index=False, float_format="%.3f")

    stats = []
    for name in ["All provinces", *CITIES]:
        m = day if name == "All provinces" else day & (z["city_id"] == CITY_TO_ID[name])[:, None]
        inside = {p: np.mean((y[m] >= limits[f"{p}_lower"][m]) & (y[m] <= limits[f"{p}_upper"][m]))
                  for p in ("mc", "conformal")}
        stats.append({"group": name, "daylight_hours": int(m.sum()),
                      "RMSE": np.sqrt(np.mean((mean[m] - y[m]) ** 2)),
                      "MAE": np.abs(mean[m] - y[m]).mean(),
                      "CP_mc_dropout": inside["mc"], "CP_conformal": inside["conformal"]})
    pd.DataFrame(stats).to_csv(STATS_CSV, index=False, float_format="%.5f")


def draw(ax, block: pd.DataFrame, n_days: int, dot: float) -> None:
    block = block[block["day"] < n_days]
    x = block["day"] + block["hour"].dt.hour / 24
    ax.fill_between(x, block["conformal_lower"], block["conformal_upper"], color=CONFORMAL, lw=0)
    ax.fill_between(x, block["mc_lower"], block["mc_upper"], color=MC, lw=0)
    ax.plot(x, block["predicted"], color=LINE, lw=1.5, solid_joinstyle="round")
    # Night values are zero by definition; dots there would only hide the baseline.
    seen = block["daylight"]
    ax.plot(x[seen], block.loc[seen, "observed"], ls="", marker="o", ms=dot, color=OBSERVED,
            mec="white", mew=0.45, clip_on=False, zorder=5)
    ax.set_xlim(0, n_days)
    ax.set_ylim(0, Y_TOP)
    ax.set_yticks([0, 400, 800, 1200])
    ax.yaxis.grid(True, color=HAIRLINE, lw=0.7)
    ax.set_axisbelow(True)
    dates = block.groupby("day")["hour"].first()
    ax.set_xticks(np.arange(n_days) + 0.5, [f"{d.day} {d:%b}" for d in dates])


def header(fig, title: str, stats: pd.Series, height: float, left: float) -> None:
    def at(inches):
        return 1 - inches / height
    fig.text(left, at(0.12), title, fontsize=15, fontweight="bold", va="top")
    fig.text(left, at(0.42), "Predicted and observed solar irradiance (W/m²), validation period",
             fontsize=9, color=INK_2, va="top")
    fig.legend(handles=[
        Line2D([], [], ls="", marker="o", ms=5, color=OBSERVED, mec="white", mew=0.5,
               label="Observed"),
        Line2D([], [], color=LINE, lw=1.8, label="Predicted"),
        Patch(color=MC, label=f"95% interval, MC-Dropout (contains "
                              f"{100 * stats['CP_mc_dropout']:.0f}%)"),
        Patch(color=CONFORMAL, label=f"After conformal correction (contains "
                                     f"{100 * stats['CP_conformal']:.0f}%)")],
        loc="upper left", bbox_to_anchor=(left, at(0.64)), ncols=4, frameon=False, fontsize=8,
        borderaxespad=0, borderpad=0, handlelength=1.4, handletextpad=0.5, columnspacing=1.5)
    fig.text(left, at(0.85), "Percentages: share of all daylight hours of the validation period whose "
             "observed value lies inside the interval.", fontsize=7.5, color=INK_2, va="top")


def save(fig, name: str) -> None:
    for ext in ("png", "pdf"):
        fig.savefig(FIG_DIR / f"{name}.{ext}")
    plt.close(fig)


def figure_province(d: pd.DataFrame, city: str, stats: pd.Series) -> None:
    width, height, left = 7.2, 6.4, 0.065
    with plt.rc_context(RC):
        fig, axes = plt.subplots(len(WEEKS), 1, figsize=(width, height), sharey=True)
        fig.subplots_adjust(left=left, right=0.985, top=1 - 1.25 / height, bottom=0.045, hspace=0.42)
        for ax, (season, first) in zip(axes, WEEKS.items()):
            draw(ax, d[(d["season"] == season) & (d["city"] == city)], N_DAYS, 4.2)
            start = pd.Timestamp(first)
            name = ax.text(0, 1.06, season, transform=ax.transAxes, fontsize=10, fontweight="bold")
            ax.annotate(f"  {start.day}–{start.day + N_DAYS - 1} {start:%B %Y}", (1, 0),
                        xycoords=name, fontsize=9, color=INK_2, va="bottom")
        header(fig, city, stats, height, left)
        save(fig, f"validation_{city}")


def figure_all(d: pd.DataFrame, stats: pd.Series) -> None:
    width, height, left = 7.2, 8.2, 0.098
    with plt.rc_context(RC):
        fig, axes = plt.subplots(len(CITIES), len(WEEKS), figsize=(width, height), sharey=True)
        fig.subplots_adjust(left=left, right=0.985, top=1 - 1.3 / height, bottom=0.035,
                            hspace=0.3, wspace=0.07)
        for i, city in enumerate(CITIES):
            for j, (season, first) in enumerate(WEEKS.items()):
                ax = axes[i, j]
                draw(ax, d[(d["season"] == season) & (d["city"] == city)], N_DAYS_ALL, 3.4)
                if i == 0:
                    name = ax.text(0, 1.08, season, transform=ax.transAxes, fontsize=10,
                                   fontweight="bold")
                    ax.annotate(f"  {pd.Timestamp(first).year}", (1, 0), xycoords=name, fontsize=9,
                                color=INK_2, va="bottom")
            box = axes[i, 0].get_position()
            fig.text(0.012, (box.y0 + box.y1) / 2, city, fontsize=10, fontweight="bold",
                     rotation=90, va="center")
        header(fig, "All provinces", stats, height, 0.012)
        save(fig, "validation_all_provinces")


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run-metrics", type=Path, help="a run's metrics/ folder")
    args = parser.parse_args()
    if args.run_metrics:
        extract(args.run_metrics)
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    days = pd.read_csv(DAYS_CSV, parse_dates=["hour"])
    stats = pd.read_csv(STATS_CSV).set_index("group")
    figure_all(days, stats.loc["All provinces"])
    for city in CITIES:
        figure_province(days, city, stats.loc[city])
    print(f"wrote 6 charts to {FIG_DIR}")


if __name__ == "__main__":
    main()
