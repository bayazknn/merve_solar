"""Paper figures: predicted against observed irradiance, with the MC-Dropout interval.

    uv run python scripts/21_forecast_interval_figures.py                    # redraw from the CSVs
    uv run python scripts/21_forecast_interval_figures.py --predictions PATH # rebuild the CSVs first

PATH is a run's metrics/test_predictions.npz (not in git). Two small tables are taken from it and
committed in outputs/final_reference/, so the figures can be redrawn on any machine:

    forecast_example_days.csv   hourly forecast, observation and both intervals for the days shown;
    forecast_scatter_bins.csv   number of test daylight hours per 25 x 25 W/m2 cell.

Figures (.png and .pdf, "outputs/final_reference/figures/shown in the paper/"):

    forecast_days               four days in winter and in summer, one row per province;
    predicted_vs_observed       density of predicted against observed values, per province and pooled.

The days are fixed by the calendar (15-18 of January and July, the middle of the two extreme
seasons), never by how well the model did. Each day is one 24 h forecast issued at 00:00 local
solar time. The MC-Dropout interval is the 2.5-97.5 percentile range of the pooled passes of all
bootstrap networks BEFORE the conformal correction, recovered from the stored interval and factor.

The committed tables come from a rebuild of final_s42 (same config, seeds and resamples, 2026-12-28)
because the original prediction file stayed on the machine that trained it. The rebuild gives the
same best epoch for all 6 networks and daylight RMSE, MAE and CRPS within 0.03 W/m2 of the published
final_s42 values, overall and in every province.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LogNorm
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from merve_solar import paper_style as ps
from merve_solar.config import CITIES, CITY_TO_ID, OUTPUTS_DIR

FINAL_DIR = OUTPUTS_DIR / "final_reference"
FIG_DIR = FINAL_DIR / "figures" / "shown in the paper"
DAYS_CSV = FINAL_DIR / "forecast_example_days.csv"
BINS_CSV = FINAL_DIR / "forecast_scatter_bins.csv"
LOOKBACK = 24
PERIODS = {"Winter": "2026-01-15", "Summer": "2025-07-15"}
N_DAYS = 4
BIN = 25
OBSERVED = "#e65a10"  # as in script 22
OUTER, INNER = "#d6e5f7", "#8fbaec"
ALL = "All provinces"


def extract(path: Path) -> None:
    z = {k: v for k, v in np.load(path).items()}
    k = z["conformal_k"]
    mean = z["mean"]
    mc_lower, mc_upper = (mean + (z[s] - mean) / k for s in ("lower", "upper"))
    issue = pd.to_datetime(z["window_start"], unit="h") + pd.Timedelta(hours=LOOKBACK)

    rows = []
    for season, first in PERIODS.items():
        for city in CITIES:
            for day in pd.date_range(first, periods=N_DAYS):
                hit = np.flatnonzero((z["city_id"] == CITY_TO_ID[city]) & (issue == day))
                if len(hit) != 1:
                    raise RuntimeError(f"{city} {day}: {len(hit)} forecasts, expected 1")
                i = hit[0]
                rows.append(pd.DataFrame({
                    "season": season, "city": city, "issued": day,
                    "hour": pd.date_range(day, periods=mean.shape[1], freq="h"),
                    "horizon_step": np.arange(1, mean.shape[1] + 1), "daylight": z["daylight"][i],
                    "observed": z["y_true"][i], "predicted": mean[i],
                    "mc_lower": mc_lower[i], "mc_upper": mc_upper[i],
                    "final_lower": z["lower"][i], "final_upper": z["upper"][i],
                }))
    pd.concat(rows).to_csv(DAYS_CSV, index=False, float_format="%.3f")

    day = z["daylight"]
    city_id = np.repeat(z["city_id"][:, None], mean.shape[1], axis=1)[day]
    y, p = z["y_true"][day].astype(np.float64), mean[day].astype(np.float64)
    name_of = {i: c for c, i in CITY_TO_ID.items()}
    cells = pd.DataFrame({"city": pd.Series(city_id).map(name_of),
                          "observed_from": np.floor(y / BIN) * BIN,
                          "predicted_from": np.floor(p / BIN) * BIN})
    counts = cells.groupby(["city", "observed_from", "predicted_from"]).size().rename("n_hours")
    counts.reset_index().to_csv(BINS_CSV, index=False)

    cp = [np.mean((y >= lo[day]) & (y <= hi[day]))
          for lo, hi in ((mc_lower, mc_upper), (z["lower"], z["upper"]))]
    print(f"daylight hours={len(y)} RMSE={np.sqrt(np.mean((p - y) ** 2)):.2f} "
          f"MAE={np.abs(p - y).mean():.2f} CP MC-Dropout={cp[0]:.4f} CP final={cp[1]:.4f}")


def figure_days(d: pd.DataFrame) -> None:
    with plt.rc_context(ps.PAPER_RC):
        fig, axes = plt.subplots(len(CITIES), len(PERIODS), sharey=True, layout="constrained",
                                 figsize=(ps.FULL_WIDTH_IN, 7.6))
        for j, season in enumerate(PERIODS):
            for i, city in enumerate(CITIES):
                ax = axes[i, j]
                block = d[(d["season"] == season) & (d["city"] == city)]
                x = block["hour"]
                ax.fill_between(x, block["final_lower"], block["final_upper"], color=OUTER, lw=0)
                ax.fill_between(x, block["mc_lower"], block["mc_upper"], color=INNER, lw=0)
                ax.plot(x, block["predicted"], color="#184f95", lw=1.2)
                # Broken at night, where both lines are zero and would only cover each other.
                ax.plot(x, block["observed"].where(block["daylight"]), color=OBSERVED, lw=1.2)
                ax.set_ylim(0, 1300)
                ax.set_yticks([0, 400, 800, 1200])
                start = x.iloc[0]
                ax.set_xlim(start, start + pd.Timedelta(days=N_DAYS))
                # No tick at the right end: its label would touch the next panel's first one.
                ax.set_xticks(pd.date_range(start, periods=N_DAYS))
                ax.xaxis.set_major_formatter(mdates.DateFormatter("%-d %b"))
                ax.grid(True, axis="both")
                for side in ("top", "right"):
                    ax.spines[side].set_visible(False)
                ax.set_title(f"({'abcdefghij'[2 * i + j]}) {city}, {season.lower()} "
                             f"({start.year})")
        fig.supylabel("ALLSKY_SFC_SW_DWN (W/m²)", color=ps.INK_SECONDARY)
        fig.supxlabel("Date (ticks at 00:00 local solar time)", color=ps.INK_SECONDARY)
        fig.legend(handles=[Line2D([], [], color=OBSERVED, lw=1.2, label="observed"),
                            Line2D([], [], color="#184f95", lw=1.2, label="predicted (mean)"),
                            Patch(color=INNER, label="95% interval from MC-Dropout"),
                            Patch(color=OUTER, label="95% interval after conformal correction")],
                   loc="outside upper center", ncols=4, fontsize=7)
        ps.save_figure(fig, FIG_DIR / "forecast_days")


def figure_scatter(b: pd.DataFrame) -> None:
    top = 1200
    edges = np.arange(0, top + BIN, BIN)
    grids = {}
    for name in [*CITIES, ALL]:
        part = b if name == ALL else b[b["city"] == name]
        g = np.zeros((len(edges) - 1, len(edges) - 1))
        col = (part["observed_from"] // BIN).astype(int).to_numpy()
        # A daylight mean can be slightly below zero; it is drawn in the lowest cell.
        row = (part["predicted_from"].clip(lower=0) // BIN).astype(int).to_numpy()
        np.add.at(g, (row, col), part["n_hours"].to_numpy())
        grids[name] = g
    # Shares, not counts, so the pooled panel (five times the hours) uses the same colour scale.
    shares = {n: 100 * g / g.sum() for n, g in grids.items()}
    norm = LogNorm(1e-3, max(s.max() for s in shares.values()))
    with plt.rc_context(ps.PAPER_RC):
        fig, axes = plt.subplots(2, 3, figsize=(ps.FULL_WIDTH_IN, 4.5), layout="constrained",
                                 sharex=True, sharey=True)
        for letter, (name, s), ax in zip("abcdef", shares.items(), axes.flat):
            mesh = ax.pcolormesh(edges, edges, np.ma.masked_equal(s, 0), cmap=ps.radiation_cmap(),
                                 norm=norm, rasterized=True)
            ax.plot([0, top], [0, top], color=ps.INK, lw=0.8, ls="--")
            ax.set_aspect("equal")
            ax.set_xticks([0, 400, 800, 1200])
            ax.set_yticks([0, 400, 800, 1200])
            ax.tick_params(labelbottom=True)
            ax.set_title(f"({letter}) {name}")
        fig.supxlabel("Observed ALLSKY_SFC_SW_DWN (W/m²)", color=ps.INK_SECONDARY)
        fig.supylabel("Predicted ALLSKY_SFC_SW_DWN (W/m²)", color=ps.INK_SECONDARY)
        ps.style_colorbar(fig.colorbar(mesh, ax=axes, shrink=0.8, pad=0.01,
                                       label="Share of the panel's daylight hours (%)"))
        ps.save_figure(fig, FIG_DIR / "predicted_vs_observed")


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--predictions", type=Path, help="a run's test_predictions.npz")
    args = parser.parse_args()
    if args.predictions:
        extract(args.predictions)
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    figure_days(pd.read_csv(DAYS_CSV, parse_dates=["issued", "hour"]))
    figure_scatter(pd.read_csv(BINS_CSV))
    print(f"wrote {FIG_DIR}/{{forecast_days,predicted_vs_observed}}.{{png,pdf}}")


if __name__ == "__main__":
    main()
