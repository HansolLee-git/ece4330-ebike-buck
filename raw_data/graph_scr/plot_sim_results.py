"""Re-plot the PLECS steady-state runs so the R1-R3 criteria read at a glance.

    Input:  raw_data/loadR9Ohm_rev.csv   (full load, 2 A)
            raw_data/loadR72Ohm_rev.csv  (light load, 0.25 A)
            PLECS scope export: "Time / s", "Vo:Measured voltage", "iL:Measured current"
    Output: raw_data/graph_scr/<name>.pdf / .png   one figure per load
            raw_data/graph_scr/metrics.csv          measured values vs limits
    Run:    python raw_data/graph_scr/plot_sim_results.py   (from the repo folder)
    Needs:  pip install matplotlib numpy

What each figure shows
    (a) V_o over the whole run with the R1 band (18 V +/- 5 %) shaded, and
        the V_in step points marked.
    (b) i_L over the whole run.
    (c) i_L ripple of the last periods of each V_in segment, overlaid, inside
        the R3 envelope (0.6 A p-p).
    (d) V_o ripple of the same periods, with the R2 limit (180 mV p-p).
    The margin of each criterion is reported in a table, from metrics.csv.

Assumptions (change them in 1. Inputs if the model differs)
    - V_in steps 21 V -> 24 V at 30 ms -> 29.4 V at 60 ms (90 ms run).
    - A CSV identical to one already plotted is skipped (guards against a
      run exported twice under two load names).
    - Steady state is taken as the last 2 ms of each segment; the first 3 ms
      are start-up and are not judged.
"""
import csv
import hashlib
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import MultipleLocator


# ============================================================================
# 1. Inputs
# ============================================================================
HERE = Path(__file__).resolve().parent
DATA_DIR = HERE.parent

RUNS = {                                    # csv file: (output name, title)
    "loadR9Ohm_rev.csv":  ("sim_full_load",  r"Full load, $R_{load}=9\,\Omega$ (2 A)"),
    "loadR72Ohm_rev.csv": ("sim_light_load", r"Light load, $R_{load}=72\,\Omega$ (0.25 A)"),
}

SEGMENTS = [                                # (V_in [V], start [s], end [s])
    (21.0, 0.000, 0.030),
    (24.0, 0.030, 0.060),
    (29.4, 0.060, 0.090),
]
STARTUP = 3e-3          # [s]  not judged
STEADY_WINDOW = 2e-3    # [s]  last part of each segment used for the metrics
F_S = 200e3             # [Hz] switching frequency
ZOOM_PERIODS = 3        # periods shown in the ripple panels

V_REF = 18.0            # [V]
R1_TOL = 0.05           # [-]  V_o = 18 V +/- 5 %
R2_LIMIT = 0.180        # [V]  output ripple p-p
R3_LIMIT = 0.6          # [A]  inductor ripple p-p


# ============================================================================
# 2. Figure style (same look as scripts/plot_component_losses.py)
# ============================================================================
FIG_WIDTH = 3.5         # [in] one IEEE column, placed at \columnwidth
FIG_HEIGHT = 4.6        # [in]
FONT_SIZE = 8           # [pt] IEEE caption size, the largest that fits one column
LIMIT_FONT_SIZE = 6.5   # [pt] the R1-R3 limit labels

INK, GRID = "#000000", "#dddddd"
PASS_FILL = "#009E73"                       # R-band shading
LIMIT = "#D55E00"                           # limit lines
SEG_COLOR = ["#0072B2", "#E69F00", "#CC79A7"]   # one colour per V_in (Okabe-Ito)

plt.rcParams.update({
    "font.family": "Times New Roman",
    "mathtext.fontset": "stix",
    "font.size": FONT_SIZE,
    "axes.linewidth": 0.6,
    "lines.linewidth": 0.8,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


# ============================================================================
# 3. Data and metrics
# ============================================================================
def load_run(path):
    """Return t [s], v_o [V], i_L [A] from a PLECS scope CSV."""
    t, v_o, i_l = np.loadtxt(path, delimiter=",", skiprows=1, unpack=True)
    return t, v_o, i_l


def steady_mask(t, end):
    return (t >= end - STEADY_WINDOW) & (t < end)


def time_mean(t, x):
    """Time-weighted mean: PLECS exports variable-step samples, so a plain
    mean over-weights the dense points around each switching edge."""
    return np.trapezoid(x, t) / (t[-1] - t[0])


def segment_metrics(t, v_o, i_l):
    """Steady-state V_o mean, V_o p-p and i_L p-p of each V_in segment."""
    rows = []
    for v_in, start, end in SEGMENTS:
        m = steady_mask(t, end)
        v_mean = time_mean(t[m], v_o[m])
        rows.append({
            "Vin_V": v_in,
            "Vo_mean_V": v_mean,
            "Vo_err_pct": 100 * (v_mean - V_REF) / V_REF,
            "Vo_pp_mV": 1e3 * np.ptp(v_o[m]),
            "iL_mean_A": time_mean(t[m], i_l[m]),
            "iL_pp_A": np.ptp(i_l[m]),
            "iL_min_A": i_l[m].min(),
        })
    return rows


def last_periods(t, x, end, n=ZOOM_PERIODS):
    """Samples of the last n switching periods before `end`, time from 0 [us]."""
    start = end - n / F_S
    m = (t >= start) & (t < end)
    return 1e6 * (t[m] - start), x[m]


# ============================================================================
# 4. Plotting
# ============================================================================
def mark_segments(ax, label=False):
    """Dotted lines at the V_in steps, grey start-up span, optional V_in labels."""
    ax.axvspan(0, STARTUP * 1e3, color="#eeeeee", zorder=0)
    for k, (v_in, start, end) in enumerate(SEGMENTS):
        if start > 0:
            ax.axvline(start * 1e3, color="#888888", ls=":", lw=0.7)
        if label:
            ax.text((start + end) / 2 * 1e3, 1.02, rf"$V_{{in}}$ = {v_in:g} V",
                    transform=ax.get_xaxis_transform(), ha="center", va="bottom",
                    color=SEG_COLOR[k], fontweight="bold")


def style(ax):
    ax.grid(True, color=GRID, lw=0.5)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


def plot_vo(ax, t, v_o, rows):
    lo, hi = V_REF * (1 - R1_TOL), V_REF * (1 + R1_TOL)
    ax.axhspan(lo, hi, color=PASS_FILL, alpha=0.12, lw=0)
    for y in (lo, hi):
        ax.axhline(y, color=LIMIT, ls="--", lw=0.8)
    ax.axhline(V_REF, color="#888888", lw=0.5)
    ax.plot(t * 1e3, v_o, color=INK)
    ax.text(0.995, hi + 0.04, f"R1 limit {hi:.1f} V", color=LIMIT, fontsize=LIMIT_FONT_SIZE, ha="right",
            va="bottom", transform=ax.get_yaxis_transform())
    ax.text(0.995, lo - 0.04, f"R1 limit {lo:.1f} V", color=LIMIT, fontsize=LIMIT_FONT_SIZE, ha="right", va="top",
            transform=ax.get_yaxis_transform())
    for k, ((v_in, start, end), r) in enumerate(zip(SEGMENTS, rows)):
        ax.annotate(f"{r['Vo_mean_V']:.2f} V ({r['Vo_err_pct']:+.1f} %)",
                    xy=((end - STEADY_WINDOW / 2) * 1e3, r["Vo_mean_V"]),
                    xytext=((start + end) / 2 * 1e3, r["Vo_mean_V"] + 0.35),
                    ha="center", color=SEG_COLOR[k],
                    arrowprops=dict(arrowstyle="-", color=SEG_COLOR[k], lw=0.5))
    mark_segments(ax, label=True)
    ax.set_ylim(lo - 0.5, hi + 0.5)
    ax.yaxis.set_major_locator(MultipleLocator(0.5))
    ax.set_ylabel(r"$V_o$ (V)")
    ax.tick_params(labelbottom=False)
    style(ax)


def plot_il(ax, t, i_l, rows):
    ax.plot(t * 1e3, i_l, color=INK, lw=0.5)
    mark_segments(ax)
    ax.set_ylim(0, i_l.max() * 1.08)
    ax.set_ylabel(r"$i_L$ (A)")
    ax.set_xlabel("Time (ms)")
    ax.set_xlim(0, SEGMENTS[-1][2] * 1e3)
    style(ax)


def plot_il_ripple(ax, t, i_l, rows):
    half = R3_LIMIT / 2
    ax.axhspan(-half, half, color=PASS_FILL, alpha=0.12, lw=0)
    for y in (-half, half):
        ax.axhline(y, color=LIMIT, ls="--", lw=0.8)
    for k, ((v_in, _, end), r) in enumerate(zip(SEGMENTS, rows)):
        x, y = last_periods(t, i_l, end)
        ax.plot(x, y - r["iL_mean_A"], color=SEG_COLOR[k],
                label=f"{v_in:g} V: {r['iL_pp_A']:.2f} A")
    ax.text(0.5, half, "R3 limit 0.6 A p-p", color=LIMIT, fontsize=LIMIT_FONT_SIZE, ha="center", va="bottom",
            transform=ax.get_yaxis_transform())
    ax.set_ylim(-half * 5.2, half * 1.5)
    ax.set_xlim(0, ZOOM_PERIODS / F_S * 1e6)
    ax.set_xlabel(r"Time ($\mu$s)")
    ax.set_ylabel(r"$i_L - \bar{i}_L$ (A)")
    ax.legend(loc="lower center", frameon=False,
              handlelength=1.2, ncol=1, borderaxespad=0.1)
    style(ax)


def plot_vo_ripple(ax, t, v_o, rows):
    for k, ((v_in, _, end), r) in enumerate(zip(SEGMENTS, rows)):
        x, y = last_periods(t, v_o, end)
        ax.plot(x, 1e3 * (y - r["Vo_mean_V"]), color=SEG_COLOR[k],
                label=f"{v_in:g} V: {r['Vo_pp_mV']:.1f} mV")
    worst = max(r["Vo_pp_mV"] for r in rows)
    ax.set_ylim(-worst * 4.2, worst * 2.2)
    ax.set_xlim(0, ZOOM_PERIODS / F_S * 1e6)
    ax.text(0.5, 0.97, "R2 limit 180 mV (off scale)", fontsize=LIMIT_FONT_SIZE,
            color=LIMIT, ha="center", va="top", transform=ax.transAxes)
    ax.set_xlabel(r"Time ($\mu$s)")
    ax.set_ylabel(r"$v_o - \bar{V}_o$ (mV)")
    ax.legend(loc="lower center", frameon=False,
              handlelength=1.2, borderaxespad=0.1)
    style(ax)


def plot_run(t, v_o, i_l, rows, title, out_stem):
    fig = plt.figure(figsize=(FIG_WIDTH, FIG_HEIGHT))
    # (a)-(b) share the time axis, so they sit closer than the ripple row below
    outer = fig.add_gridspec(2, 1, height_ratios=[1.35 + 0.85 + 0.25, 1.15], hspace=0.42)
    top = outer[0].subgridspec(2, 1, height_ratios=[1.35, 0.85], hspace=0.22)
    bottom = outer[1].subgridspec(1, 2, wspace=0.42)
    ax_vo = fig.add_subplot(top[0])
    ax_il = fig.add_subplot(top[1], sharex=ax_vo)
    ax_ilr = fig.add_subplot(bottom[0])
    ax_vor = fig.add_subplot(bottom[1])

    plot_vo(ax_vo, t, v_o, rows)
    plot_il(ax_il, t, i_l, rows)
    plot_il_ripple(ax_ilr, t, i_l, rows)
    plot_vo_ripple(ax_vor, t, v_o, rows)

    for ax, tag in zip((ax_vo, ax_il, ax_ilr, ax_vor), "abcd"):
        # sub-caption centred under each panel, below its x-axis label
        below = 6 if ax is ax_vo else 33     # [pt] (a) has no x tick labels or x label
        ax.annotate(f"({tag})", xy=(0.5, 0), xycoords="axes fraction",
                    xytext=(0, -below), textcoords="offset points", ha="center", va="top")
    fig.suptitle(title, y=0.995, fontsize=FONT_SIZE + 1)
    fig.subplots_adjust(left=0.165, right=0.975, top=0.905, bottom=0.125)
    fig.align_ylabels([ax_vo, ax_il])
    fig.savefig(out_stem.with_suffix(".pdf"))
    fig.savefig(out_stem.with_suffix(".png"), dpi=300)
    plt.close(fig)


# ============================================================================
# 5. Main
# ============================================================================
def main():
    all_rows = []
    seen = {}                                   # file hash -> csv name
    for csv_name, (out_name, title) in RUNS.items():
        digest = hashlib.md5((DATA_DIR / csv_name).read_bytes()).hexdigest()
        if digest in seen:
            print(f"!! {csv_name} is identical to {seen[digest]}: skipped, re-export it")
            continue
        seen[digest] = csv_name
        t, v_o, i_l = load_run(DATA_DIR / csv_name)
        rows = segment_metrics(t, v_o, i_l)
        for r in rows:
            r["run"] = csv_name
        all_rows += rows

        # V_o excursion at each V_in step (start-up excluded), against the R1 band
        after = t >= STARTUP
        print(f"== {csv_name}: V_o after start-up {v_o[after].min():.3f} .. {v_o[after].max():.3f} V "
              f"(R1 band {V_REF * (1 - R1_TOL):.2f} .. {V_REF * (1 + R1_TOL):.2f} V)")
        for r in rows:
            print(f"   Vin {r['Vin_V']:4.1f} V: Vo {r['Vo_mean_V']:.3f} V ({r['Vo_err_pct']:+.2f} %), "
                  f"Vo p-p {r['Vo_pp_mV']:.2f} mV, iL {r['iL_mean_A']:.3f} A, "
                  f"iL p-p {r['iL_pp_A']:.3f} A, iL min {r['iL_min_A']:.3f} A")
        plot_run(t, v_o, i_l, rows, title, HERE / out_name)
        print(f"   saved {HERE / out_name}.pdf / .png")

    keys = ["run", "Vin_V", "Vo_mean_V", "Vo_err_pct", "Vo_pp_mV", "iL_mean_A", "iL_pp_A", "iL_min_A"]
    with open(HERE / "metrics.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in all_rows:
            w.writerow({k: (round(r[k], 4) if isinstance(r[k], float) else r[k]) for k in keys})
    print(f"saved {HERE / 'metrics.csv'}")


if __name__ == "__main__":
    main()
