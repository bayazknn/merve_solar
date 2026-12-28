"""Paper figure: the final forecasting network and the uncertainty layer around it.

    uv run python scripts/19_final_architecture_figure.py

Writes outputs/methodology/figures/final_architecture.{png,pdf}. Every number is read from the
saved config of the final reference run (final_s42) and every parameter count from the model class
itself, so no checkpoint is needed. Panels:
(a) one network: province embedding, one LSTM layer, dense output head;
(b) bootstrap ensemble x MC Dropout, pooling, night rule, conformal scaling, outputs.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle

from merve_solar import paper_style as ps
from merve_solar.config import (
    CITIES,
    EXPERIMENTS_DIR,
    NUMERIC_FEATURE_COLUMNS,
    OUTPUTS_DIR,
    ExperimentConfig,
)
from merve_solar.model import SolarLSTM

REFERENCE_ID = "final_s42"
SAVE_PATH = OUTPUTS_DIR / "methodology" / "figures" / "final_architecture"

FEATURE_COLOR = ps.ACCENT
EMBED_COLOR = "#4a3aa7"
DROPOUT_COLOR = "#b8321f"
OUTPUT_COLOR = "#eb6834"
FACE = "#f6f6f2"
HEIGHT_IN = 5.0


def box(ax, x, y, w, h, title, sub=None, edge=ps.INK_MUTED, face=ps.WHITE, lw=0.9):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.05",
                                facecolor=face, edgecolor=edge, lw=lw))
    if sub is None:
        ax.text(x + w / 2, y + h / 2, title, ha="center", va="center", fontsize=7,
                fontweight="semibold", linespacing=1.2)
        return
    ax.text(x + w / 2, y + h - 0.08, title, ha="center", va="top", fontsize=7,
            fontweight="semibold", linespacing=1.2)
    # centre the description in the space the title leaves
    room = h - 0.08 - 0.12 * (title.count("\n") + 1)
    ax.text(x + w / 2, y + room / 2 + 0.01, sub, ha="center", va="center", fontsize=6.2,
            color=ps.INK_SECONDARY, linespacing=1.25)


def arrow(ax, start, end, color=ps.INK_SECONDARY, lw=0.9):
    ax.add_patch(FancyArrowPatch(start, end, arrowstyle="-|>", mutation_scale=7, lw=lw,
                                 color=color, shrinkA=0, shrinkB=0))


def note(ax, x, y, text, **kw):
    ax.text(x, y, text, **{"fontsize": 6.2, "color": ps.INK_SECONDARY, "linespacing": 1.25,
                           "va": "center", **kw})


def network_panel(ax, config, model):
    L, H = config.lookback_hours, config.horizon_hours
    hidden, dense = config.hidden_sizes
    n_feat, n_emb = len(NUMERIC_FEATURE_COLUMNS), config.city_embedding_dim
    params = {name: sum(p.numel() for p in m.parameters()) for name, m in model.named_children()}
    linears = [sum(p.numel() for p in m.parameters()) for m in model.head if hasattr(m, "weight")]

    ax.text(0, HEIGHT_IN, "(a) One network", fontsize=8, fontweight="semibold", va="top")

    # --- unrolled LSTM layer over the input window
    xs, labels = [0.85, 1.5, 2.15, 2.8, 3.45], [f"t−{L - 1}", f"t−{L - 2}", f"t−{L - 3}", "…", "t"]
    w, y_in, h_in, y_lstm, h_lstm = 0.5, 2.98, 0.2, 3.62, 0.44
    cell = w / (n_feat + n_emb)
    for x, label in zip(xs, labels):
        mid = x + w / 2
        if label == "…":
            for y in (y_in + h_in / 2, y_lstm + h_lstm / 2):
                ax.text(mid, y, "…", ha="center", va="center", fontsize=9)
            continue
        for i in range(n_feat + n_emb):
            ax.add_patch(Rectangle((x + i * cell, y_in), cell, h_in, lw=0.25, edgecolor=ps.WHITE,
                                   facecolor=FEATURE_COLOR if i < n_feat else EMBED_COLOR))
        note(ax, mid, y_in - 0.09, label, ha="center")
        box(ax, x, y_lstm, w, h_lstm, "LSTM", face=FACE)
        arrow(ax, (mid, y_in + h_in + 0.02), (mid, y_lstm - 0.02))
    for x0, x1 in zip(xs[:-1], xs[1:]):
        arrow(ax, (x0 + w + 0.01, y_lstm + h_lstm / 2), (x1 - 0.01, y_lstm + h_lstm / 2), lw=0.7)
    note(ax, 0, y_in + h_in / 2, f"Input\n{L} h × {n_feat + n_emb}")
    note(ax, 0, y_lstm + h_lstm / 2, f"LSTM layer\n{hidden} units")

    # --- what one input column contains
    y_key = 2.5
    for x, color, text in [
        (xs[0], FEATURE_COLOR, f"{n_feat} input features\n(one scaler, all provinces)"),
        (2.55, EMBED_COLOR, f"{n_emb}-value province embedding,\nlearned, same at every hour"),
    ]:
        ax.add_patch(Rectangle((x, y_key - 0.06), 0.12, 0.12, facecolor=color, lw=0))
        note(ax, x + 0.18, y_key, text)

    # --- output head
    hx, hw, hh = 4.72, 1.58, 0.42
    ys = [4.28, 3.6, 2.92, 2.24]
    last = xs[-1] + w / 2
    ax.plot([last, last], [y_lstm + h_lstm + 0.02, ys[0] + hh / 2], color=ps.INK_SECONDARY, lw=0.9)
    arrow(ax, (last, ys[0] + hh / 2), (hx - 0.02, ys[0] + hh / 2))
    box(ax, hx, ys[0], hw, hh, "Last hidden state", f"{hidden} values")
    box(ax, hx, ys[1], hw, hh, f"Dense layer, {dense} units", "ReLU")
    box(ax, hx, ys[2], hw, hh, "Linear output layer", f"{H} values")
    box(ax, hx, ys[3], hw, hh, f"ŷ(t+1), …, ŷ(t+{H})", f"next {H} hours, all at once",
        edge=OUTPUT_COLOR, lw=1.2)
    for i in range(3):
        arrow(ax, (hx + hw / 2, ys[i] - 0.02), (hx + hw / 2, ys[i + 1] + hh + 0.02))
        if i < 2:
            ax.text(hx + hw / 2 + 0.1, (ys[i] + ys[i + 1] + hh) / 2, f"dropout {config.dropout_rate}",
                    fontsize=6.2, color=DROPOUT_COLOR, va="center", fontweight="semibold")

    note(ax, 0, 2.1, f"Trainable parameters: {sum(params.values()):,} (LSTM {params['lstm']:,}, dense "
                     f"{linears[0]:,}, output {linears[1]:,}, embedding {params['city_embedding']}).")


def ensemble_panel(ax, config):
    B, T, H = config.n_bootstrap, config.mc_dropout_passes, config.horizon_hours
    ax.text(0, 1.78, "(b) From one network to a probabilistic forecast", fontsize=8,
            fontweight="semibold", va="top")
    y, h, w = 0.32, 1.12, 1.08
    xs = [i * (6.3 - w) / 4 for i in range(5)]
    mid = y + h / 2

    box(ax, xs[0], y, w, h, "Bootstrap",
        f"{B} resamples of\nthe training windows,\nin blocks of {config.bootstrap_block_length}\n"
        "hourly windows,\ndrawn per province")

    # the B networks as a stack: 1, 2, ..., B
    rows = ["Network 1", "Network 2", "…", f"Network {B}"]
    rh, gap = 0.235, 0.06
    for i, text in enumerate(rows):
        ry = y + h - (i + 1) * rh - i * gap
        if text == "…":
            ax.text(xs[1] + w / 2, ry + rh / 2, "…", ha="center", va="center", fontsize=9)
        else:
            box(ax, xs[1], ry, w, rh, text, face=FACE)
    ax.text(xs[1] + w / 2, y - 0.07, f"{T} passes each,\ndropout kept on", ha="center", va="top",
            fontsize=6.2, color=DROPOUT_COLOR, linespacing=1.2)

    box(ax, xs[2], y, w, h, "Pooled sample",
        f"{B} × {T} = {B * T}\nforecasts per hour,\nin W/m²; set to 0\nwhen the sun is\nbelow the horizon")
    box(ax, xs[3], y, w, h, "Conformal\nscaling",
        f"spread × k around\nthe mean; one k per\nprovince × forecast\nhour, fitted on\nvalidation data")
    oh = 0.5
    box(ax, xs[4], y + h - oh, w, oh, "Point forecast", "mean", edge=OUTPUT_COLOR, lw=1.2)
    box(ax, xs[4], y, w, oh, "95% interval", "2.5–97.5 percentile", edge=OUTPUT_COLOR, lw=1.2)

    for i in range(3):
        arrow(ax, (xs[i] + w + 0.02, mid), (xs[i + 1] - 0.02, mid))
    for target in (y + h - oh / 2, y + oh / 2):
        arrow(ax, (xs[3] + w + 0.02, target), (xs[4] - 0.02, target))


def main():
    raw = json.loads((EXPERIMENTS_DIR / REFERENCE_ID / "config.json").read_text())
    config = ExperimentConfig(**raw)
    # The drawing is specific to this shape; refuse to mislabel anything else.
    if (config.training_scope != "global" or config.n_lstm_layers != 1 or len(config.hidden_sizes) != 2
            or config.conformal_mode != "city_horizon"):
        raise ValueError(f"{REFERENCE_ID} no longer matches the drawn architecture")
    model = SolarLSTM(len(NUMERIC_FEATURE_COLUMNS), len(CITIES), config)

    with plt.rc_context(ps.PAPER_RC):
        fig = plt.figure(figsize=(ps.FULL_WIDTH_IN, HEIGHT_IN))
        ax = fig.add_axes([0, 0, 1, 1])
        ax.set(xlim=(-0.02, 6.32), ylim=(0, HEIGHT_IN + 0.02))
        ax.axis("off")
        network_panel(ax, config, model)
        ensemble_panel(ax, config)
        ps.save_figure(fig, SAVE_PATH)
    print(f"wrote {SAVE_PATH}.png and .pdf")


if __name__ == "__main__":
    main()
