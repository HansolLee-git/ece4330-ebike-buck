"""Plot the R4 load-step test and print its metrics.

    Input:  results/load_step/load_step_24V.csv  (from archive/models/buck_load_step_r4.plecs)
            V_in = 24 V; load 72 ohm -> 9 ohm at 30 ms, 9 ohm -> 72 ohm at 60 ms
    Output: results/load_step/load_step_24V.pdf / .png  (one IEEE column)
    Run:    python results/load_step/plot_load_step.py   (from the repo folder)

Hand estimate for comparison: an undamped LC filter answers a current step
dI with a peak deviation of about dI * sqrt(L / C).
"""
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
T_UP, T_DOWN = 0.030, 0.060          # [s] load steps
V_REF, R4_TOL = 18.0, 0.10           # R4: 16.2 to 19.8 V
L, C = 82e-6, 150e-6                 # [H], [F]
I_LIGHT, I_FULL = 0.25, 2.0          # [A]

FONT_SIZE, LIMIT_FONT_SIZE = 8, 6.5
LIMIT, PASS_FILL, INK, GRID = "#D55E00", "#009E73", "#000000", "#dddddd"
plt.rcParams.update({"font.family": "Times New Roman", "mathtext.fontset": "stix",
                     "font.size": FONT_SIZE, "axes.linewidth": 0.6, "lines.linewidth": 0.8,
                     "pdf.fonttype": 42, "ps.fonttype": 42})


def main():
    t, v_o, i_l = np.loadtxt(HERE / "load_step_24V.csv", delimiter=",", skiprows=1, unpack=True)
    lo, hi = V_REF * (1 - R4_TOL), V_REF * (1 + R4_TOL)
    up = (t >= T_UP) & (t < T_DOWN)
    down = t >= T_DOWN
    v_min, v_max = v_o[up].min(), v_o[down].max()
    dv_hand = (I_FULL - I_LIGHT) * np.sqrt(L / C)
    print(f"0.25 -> 2 A: V_o min {v_min:.3f} V (limit {lo:.1f} V), margin {v_min - lo:.2f} V")
    print(f"2 -> 0.25 A: V_o max {v_max:.3f} V (limit {hi:.1f} V), margin {hi - v_max:.2f} V")
    print(f"hand estimate dI*sqrt(L/C) = {dv_hand:.2f} V")

    fig, (ax_v, ax_i) = plt.subplots(2, 1, figsize=(3.5, 3.4), sharex=True,
                                     gridspec_kw={"height_ratios": [1.4, 1], "hspace": 0.45})
    win = t >= 0.020
    ax_v.axhspan(lo, hi, color=PASS_FILL, alpha=0.12, lw=0)
    for y, va, txt in ((hi, "top", f"R4 limit {hi:.1f} V"), (lo, "bottom", f"R4 limit {lo:.1f} V")):
        ax_v.axhline(y, color=LIMIT, ls="--", lw=0.8)
        ax_v.text(0.99, y + (-0.06 if va == "top" else 0.06), txt, color=LIMIT, ha="right", va=va,
                  fontsize=LIMIT_FONT_SIZE, transform=ax_v.get_yaxis_transform())
    ax_v.plot(t[win] * 1e3, v_o[win], color=INK)
    ax_v.annotate(f"{v_min:.2f} V", xy=(t[up][np.argmin(v_o[up])] * 1e3, v_min),
                  xytext=(40, 16.75), ha="left", va="center",
                  arrowprops=dict(arrowstyle="-", lw=0.5))
    ax_v.annotate(f"{v_max:.2f} V", xy=(t[down][np.argmax(v_o[down])] * 1e3, v_max),
                  xytext=(70, 19.2), ha="left", va="center",
                  arrowprops=dict(arrowstyle="-", lw=0.5))
    ax_v.set_ylim(15.9, 20.1)
    ax_v.set_ylabel(r"$V_o$ (V)")
    ax_i.plot(t[win] * 1e3, i_l[win], color=INK, lw=0.5)
    ax_i.set_ylabel(r"$i_L$ (A)")
    ax_i.set_xlabel("Time (ms)")
    ax_i.set_xlim(20, 90)
    for ax, tag in ((ax_v, "(a)"), (ax_i, "(b)")):
        ax.grid(True, color=GRID, lw=0.5)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for x in (T_UP, T_DOWN):
            ax.axvline(x * 1e3, color="#888888", ls=":", lw=0.7)
        below = 6 if ax is ax_v else 33
        ax.annotate(tag, xy=(0.5, 0), xycoords="axes fraction", xytext=(0, -below),
                    textcoords="offset points", ha="center", va="top")
    fig.subplots_adjust(left=0.15, right=0.97, top=0.97, bottom=0.17)
    fig.savefig(HERE / "load_step_24V.pdf")
    fig.savefig(HERE / "load_step_24V.png", dpi=300)


if __name__ == "__main__":
    main()
