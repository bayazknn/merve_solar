"""Validation-period charts: predicted and observed irradiance with both 95% intervals.

    uv run python scripts/22_validation_forecast_figures.py               # redraw from the CSVs
    uv run python scripts/22_validation_forecast_figures.py --run-metrics DIR   # rebuild them first

DIR is a run's metrics/ folder with calibration_predictions.npz (validation forecasts BEFORE the
conformal correction; not in git) and conformal_grid.csv (the correction factors). Two tables are
taken from it and committed in outputs/final_reference/, so the charts can be redrawn anywhere:
validation_days.csv and validation_interval_stats.csv.

Six charts (.png, .pdf) in "outputs/final_reference/figures/shown in the paper/validation/", each
covering EVERY day of the validation period, 5 September 2024 to 10 June 2025 (279 days):

    validation_all_provinces   the 12:00 value of every day on one unbroken axis per province;
    validation_<province>      every daylight hour of every day, running on over nine lines.

Each day is one 24 h forecast issued at 00:00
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
DAYS_CSV = FINAL_DIR / "validation_days.csv"
STATS_CSV = FINAL_DIR / "validation_interval_stats.csv"
LOOKBACK = 24
MIDDAY = 12
FIRST_HOUR, LAST_HOUR = 4, 20   # hours drawn per day; every daylight hour lies inside
LINE_DAYS = 31                  # 279 days = nine full lines
Y_TOP = 1300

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
    keep = issue.hour == 0
    n_days = pd.Series(issue[keep]).groupby(z["city_id"][keep]).agg(["nunique", "size", "min", "max"])
    span = (n_days["max"] - n_days["min"]).dt.days + 1
    if not (n_days["nunique"].eq(span) & n_days["size"].eq(span)).all() or span.nunique() != 1:
        raise RuntimeError(f"days missing or repeated:\n{n_days}")
    name_of = {i: c for c, i in CITY_TO_ID.items()}
    days = pd.DataFrame({
        "city": np.repeat([name_of[i] for i in z["city_id"][keep]], 24),
        "hour": (issue[keep].to_numpy()[:, None] + np.arange(24) * np.timedelta64(1, "h")).ravel(),
        "daylight": day[keep].ravel(), "observed": y[keep].ravel(), "predicted": mean[keep].ravel(),
        **{name: v[keep].ravel() for name, v in limits.items()}})
    outside = ~days["hour"].dt.hour.between(FIRST_HOUR, LAST_HOUR)
    if days.loc[outside, "daylight"].any():
        raise RuntimeError("a daylight hour falls outside the hours drawn")
    days[~outside].to_csv(DAYS_CSV, index=False, float_format="%.2f")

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


def draw(ax, x, block: pd.DataFrame, dot: float, line: float) -> None:
    ax.fill_between(x, block["conformal_lower"], block["conformal_upper"], color=CONFORMAL, lw=0)
    ax.fill_between(x, block["mc_lower"], block["mc_upper"], color=MC, lw=0)
    ax.plot(x, block["predicted"], color=LINE, lw=line, solid_joinstyle="round")
    seen = block["daylight"].to_numpy()
    ax.plot(x[seen], block["observed"].to_numpy()[seen], ls="", marker="o", ms=dot, color=OBSERVED,
            mec="white", mew=0.2, zorder=5)
    ax.set_ylim(0, Y_TOP)
    ax.yaxis.grid(True, color=HAIRLINE, lw=0.6)
    ax.set_axisbelow(True)


def header(fig, title: str, what: str, stats: pd.Series, height: float, left: float,
           hours: str = "all daylight hours") -> None:
    def at(inches):
        return 1 - inches / height
    fig.text(left, at(0.12), title, fontsize=15, fontweight="bold", va="top")
    fig.text(left, at(0.42), what,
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
    fig.text(left, at(0.85), f"Percentages: share of {hours} of the validation period whose "
             "observed value lies inside the interval.", fontsize=7.5, color=INK_2, va="top")


def save(fig, name: str) -> None:
    for ext in ("png", "pdf"):
        fig.savefig(FIG_DIR / f"{name}.{ext}")
    plt.close(fig)


def figure_province(d: pd.DataFrame, city: str, stats: pd.Series) -> None:
    width, height, left = 7.2, 9.6, 0.06
    d = d[d["city"] == city]
    day = (d["hour"].dt.normalize() - d["hour"].dt.normalize().min()).dt.days.to_numpy()
    slot = LAST_HOUR - FIRST_HOUR + 1
    n_lines = -(-(day.max() + 1) // LINE_DAYS)
    with plt.rc_context({**RC, "xtick.labelsize": 6.5, "ytick.labelsize": 6.5}):
        fig, axes = plt.subplots(n_lines, 1, figsize=(width, height), sharey=True)
        fig.subplots_adjust(left=left, right=0.99, top=1 - 1.1 / height, bottom=0.025, hspace=0.27)
        for i, ax in enumerate(axes):
            on = day // LINE_DAYS == i
            block = d[on]
            x = day[on] % LINE_DAYS + (block["hour"].dt.hour.to_numpy() - FIRST_HOUR + 0.5) / slot
            draw(ax, x, block, 2.1, 0.9)
            ax.set_xlim(0, LINE_DAYS)
            ax.set_yticks([0, 500, 1000])
            dates = pd.date_range(block["hour"].min().normalize(), periods=LINE_DAYS)
            ax.set_xticks(np.arange(0, LINE_DAYS, 2) + 0.5, [f"{t.day} {t:%b}" for t in dates[::2]])
        header(fig, city, "Predicted and observed solar irradiance (W/m²), every daylight hour of "
               "the validation period (nights left out)", stats, height, left)
        save(fig, f"validation_{city}")


def figure_all(d: pd.DataFrame) -> None:
    width, height, left = 7.2, 8.6, 0.06
    d = d[d["hour"].dt.hour == MIDDAY]
    # Coverage of the points drawn: at midday it is lower than over all daylight hours.
    stats = pd.Series({f"CP_{name}": d["observed"].between(d[f"{key}_lower"], d[f"{key}_upper"]).mean()
                       for name, key in (("mc_dropout", "mc"), ("conformal", "conformal"))})
    with plt.rc_context(RC):
        fig, axes = plt.subplots(len(CITIES), 1, figsize=(width, height), sharey=True)
        fig.subplots_adjust(left=left, right=0.985, top=1 - 1.35 / height, bottom=0.03, hspace=0.36)
        for ax, city in zip(axes, CITIES):
            block = d[d["city"] == city]
            date = block["hour"].dt.normalize()
            draw(ax, date.to_numpy(), block, 2.9, 1.1)
            ax.set_xlim(date.min(), date.max())
            ax.set_yticks([0, 400, 800, 1200])
            months = pd.date_range(date.min(), date.max(), freq="MS")
            ax.set_xticks(months, [f"{m:%b %Y}" if m.month in (1, 10) else f"{m:%b}" for m in months])
            ax.text(0, 1.04, city, transform=ax.transAxes, fontsize=10, fontweight="bold")
        header(fig, "All provinces", "Predicted and observed solar irradiance (W/m²) at 12:00 local "
               "solar time, every day of the validation period", stats, height, left,
               hours="the 12:00 values")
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
    figure_all(days)
    for city in CITIES:
        figure_province(days, city, stats.loc[city])
    print(f"wrote 6 charts to {FIG_DIR}")


if __name__ == "__main__":
    main()
