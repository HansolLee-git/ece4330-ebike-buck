"""Generate the COMPONENT LOSSES figure for the report.

    Output: results/loss_estimation/component_losses.pdf  (vector, for LaTeX)
            results/loss_estimation/component_losses.png  (300 dpi, for slides)
    Run:    python scripts/plot_component_losses.py   (from the repo folder)
    Needs:  pip install matplotlib numpy

What the figure shows
    A stacked bar chart of the power loss in each component of the
    synchronous buck at the thermal worst case (Vin = 29.4 V, full load):
    one bar per component (HS MOSFET, LS MOSFET, inductor, capacitor), split
    into its loss mechanisms. Each segment shows its value in mW, the bar
    total and its share of the converter loss sit above the bar, and a
    legend above the plot names the mechanisms. Sized for one IEEE column
    (3.5 in wide, 8 pt text): use \\includegraphics[width=\\columnwidth]{...}.

    R_DS(on) is evaluated at each MOSFET's own junction temperature:
    Tj = Ta + P * R_thJA is iterated until it changes by less than 2 degC
    (handout Section 5).

How the file is laid out
    1. Inputs        operating point, MOSFET data, inductor/capacitor losses
    2. Figure style  size, fonts, one colour per loss mechanism
    3. Loss model    buck currents, HS and LS MOSFET losses
    4. Plotting      the bar chart
    5. Main          compute, print a table, save the figure

Notes
    - Both MOSFETs use the onsemi NVTFS5C680NL datasheet (Rev. 3).
    - Gate drive loss is left out: it heats the gate driver and the gate
      resistance, not the MOSFET.
    - Values follow the report's TABLE III (component parameters used in
      loss estimation): Codaca SPRH127-820M inductor, TDK
      CAA573X7R1V157M670LJ output capacitor.
"""
import math
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Patch
from matplotlib.ticker import MultipleLocator


# ============================================================================
# 1. Inputs
# ============================================================================
# Operating point: thermal worst case (R6). Switching loss grows with V_in,
# so both MOSFETs and the converter total peak at the fully charged pack.
V_IN = 29.4        # [V]   input voltage (fully charged pack)
V_O = 18.0         # [V]   output voltage
I_O = 2.0          # [A]   output current (full load)
F_S = 200e3        # [Hz]  switching frequency
L = 82e-6          # [H]   inductance

# MOSFET: onsemi NVTFS5C680NL, same part for HS and LS
R_DS_ON_25C = 26.5e-3     # [Ohm] max, V_GS = 10 V, T_J = 25 degC
R_DS_ON_TC = 0.5 / 100    # [1/degC] R_DS(on) rise per degC above 25 degC: x1.5 at 125 degC. ASSUMED (datasheet Fig. 5)
T_A = 50.0                # [degC] ambient
R_TH_JA = 49.0            # [degC/W] junction to ambient, 650 mm^2 2-oz Cu pad
TJ_TOLERANCE = 2.0        # [degC] stop iterating when Tj changes by less than this
T_R = 25e-9               # [s]   rise time
T_F = 23e-9               # [s]   fall time
V_SD = 0.9                # [V]   body diode forward voltage
Q_RR = 7.0e-9             # [C]   body diode reverse recovery charge
T_DEAD = 40.2e-9          # [s]   dead time per edge, same as the PLECS model

Q_OSS = 7e-9              # [C]   output charge, 0 to V_in (TABLE III)

# C_oss vs V_DS, read off datasheet Fig. 7. Only used to print a cross-check
# of Q_OSS: integrating it from 0 to V_in gives the charge directly.
COSS_V = [0, 1, 2, 5, 10, 15, 20, 25, 30, 40, 50, 60]                    # [V]
COSS_PF = [380, 320, 295, 265, 228, 200, 175, 155, 135, 105, 80, 68]     # [pF]

# Inductor: Codaca SPRH127-820M (TABLE III)
R_DCR = 143e-3            # [Ohm] DC resistance, max
P_CORE = 11.71e-3         # [W]   core loss, vendor calculator

# Output capacitor: TDK CAA573X7R1V157M670LJ, 150 uF (TABLE III)
R_ESR = 2.2e-3            # [Ohm] ESR at f_s

OUT_STEM = Path(__file__).resolve().parent.parent / "results" / "loss_estimation" / "component_losses"


# ============================================================================
# 2. Figure style (IEEE single column)
# ============================================================================
FIG_WIDTH = 3.5           # [in] one IEEE column
FIG_HEIGHT = 2.8          # [in]
FONT_SIZE = 8             # [pt] same as the IEEEtran caption text
BAR_WIDTH = 0.62          # [x units] bars sit at x = 0, 1, 2, ...
Y_TICK_STEP = 100         # [mW]
OUTSIDE_LABEL_PITCH = 9   # [pt] vertical spacing of labels drawn beside a bar
LEGEND_COLUMNS = 4
INK, GRID = "#000000", "#dddddd"

plt.rcParams.update({
    "font.family": "Times New Roman",   # matches the IEEEtran body text
    "mathtext.fontset": "stix",         # Times-like math
    "font.size": FONT_SIZE,
    "pdf.fonttype": 42,                 # embed TrueType fonts in the PDF
    "ps.fonttype": 42,
    "hatch.linewidth": 0.6,
})

# One style per loss mechanism, the same on every bar. Okabe-Ito colours
# (colourblind-safe); hatching keeps the fills apart in a grayscale print.
#   label: legend text          text: colour of the value drawn inside the segment
MECHANISM_STYLE = {
    "Conduction": {"label": "Conduction",          "color": "#0072B2", "hatch": "",     "text": "white"},
    "Switching":  {"label": "Switching",           "color": "#D55E00", "hatch": "////", "text": "white"},
    "C_oss":      {"label": r"$C_{\mathrm{oss}}$", "color": "#56B4E9", "hatch": "",     "text": "black"},
    "Body diode": {"label": "Body diode",          "color": "#CC79A7", "hatch": "\\\\\\\\", "text": "black"},
    "DCR":        {"label": "DCR",                 "color": "#009E73", "hatch": "",     "text": "white"},
    "Core":       {"label": "Core",                "color": "#E69F00", "hatch": "...",  "text": "black"},
    "ESR":        {"label": "ESR",                 "color": "#F0E442", "hatch": "",     "text": "black"},
}


# ============================================================================
# 3. Loss model
# ============================================================================
def buck_currents(V_in, V_o, I_o, f_s, L):
    """Duty cycle and inductor current corners of a CCM buck.

    Returns (D, I_valley, I_peak): duty cycle [-], inductor current [A] when
    the HS switch turns on (valley) and when it turns off (peak).
    """
    D = V_o / V_in
    ripple = (V_in - V_o) * D / (L * f_s)    # peak to peak
    return D, I_o - ripple / 2, I_o + ripple / 2


def trapezoid_rms(I_a, I_b, duty):
    """RMS [A] of a current ramping from I_a to I_b, flowing for a fraction `duty` of the period."""
    return math.sqrt(duty * (I_a**2 + I_a * I_b + I_b**2) / 3)


def output_charge(V, curve_V, curve_pF):
    """Q_oss [C]: charge that swings the drain from 0 to V, from the C_oss(V_DS) curve."""
    v = np.linspace(0, V, 1000)
    return np.trapezoid(np.interp(v, curve_V, np.array(curve_pF) * 1e-12), v)


def hs_mosfet_losses(V_in, f_s, D, I_valley, I_peak, R_ds_on, t_r, t_f, Q_oss):
    """High-side MOSFET losses [W] by mechanism. Hard-switched at both edges.

    Switching: V-I overlap while the current rises (turn-on, at I_valley)
               and falls (turn-off, at I_peak).
    C_oss:     at turn-on the HS discharges its own C_oss and charges the LS
               C_oss through its channel. With the same part for HS and LS
               the energy lost in the HS is E_oss + (Q_oss*V_in - E_oss)
               = Q_oss*V_in per cycle. At turn-off the inductor current
               swings the switch node back without loss.
    """
    return {
        "Conduction": trapezoid_rms(I_valley, I_peak, D) ** 2 * R_ds_on,
        "Switching": 0.5 * V_in * f_s * (I_valley * t_r + I_peak * t_f),
        "C_oss": Q_oss * V_in * f_s,
    }


def ls_mosfet_losses(V_in, f_s, D, I_valley, I_peak, R_ds_on, V_sd, Q_rr, t_dead):
    """Low-side (synchronous) MOSFET losses [W] by mechanism.

    The body diode conducts during each dead time, so the LS turns on and off
    at V_DS ~ 0 (ZVS): no V-I switching loss and no C_oss loss of its own.

    Body diode: conduction during the two dead times per period, plus reverse
                recovery Q_rr*V_in*f_s (booked here; it mostly heats the HS).
    """
    dead_time = V_sd * (I_valley + I_peak) * t_dead * f_s
    reverse_recovery = Q_rr * V_in * f_s
    return {
        "Conduction": trapezoid_rms(I_peak, I_valley, 1 - D) ** 2 * R_ds_on,
        "Body diode": dead_time + reverse_recovery,
    }


def r_ds_on_at(T_j):
    """R_DS(on) [Ohm] at junction temperature T_j [degC]."""
    return R_DS_ON_25C * (1 + R_DS_ON_TC * (T_j - 25))


def iterate_tj(losses_at):
    """Solve Tj = Ta + P(R_DS(on)(Tj)) * R_thJA by fixed-point iteration.

    `losses_at(R_ds_on)` returns the loss dict for a given R_DS(on).
    Returns (losses, T_j) once T_j changes by less than TJ_TOLERANCE.
    """
    T_j = T_A + 25                      # first guess
    for _ in range(20):
        losses = losses_at(r_ds_on_at(T_j))
        T_new = T_A + sum(losses.values()) * R_TH_JA
        if abs(T_new - T_j) < TJ_TOLERANCE:
            return losses, T_new
        T_j = T_new
    raise RuntimeError("Tj iteration did not converge")


def inductor_losses(I_o, I_valley, I_peak, R_dcr, P_core):
    """Inductor losses [W]: copper (I_L,rms^2 * DCR) and core (vendor calculator)."""
    ripple = I_peak - I_valley
    I_rms_sq = I_o**2 + ripple**2 / 12          # DC plus triangular ripple
    return {"DCR": I_rms_sq * R_dcr, "Core": P_core}


def capacitor_losses(I_valley, I_peak, R_esr):
    """Output capacitor ESR loss [W]: it carries only the triangular ripple."""
    ripple = I_peak - I_valley
    return {"ESR": ripple**2 / 12 * R_esr}


# ============================================================================
# 4. Plotting
# ============================================================================
def plot_losses(component_losses, out_stem):
    """Draw the stacked bar chart and save it as <out_stem>.pdf and .png.

    component_losses  {component: {mechanism: loss [W]}}; bars appear in dict
                      order, segments stack bottom to top in dict order.
    """
    fig, ax = plt.subplots(figsize=(FIG_WIDTH, FIG_HEIGHT))
    fig.subplots_adjust(left=0.14, right=0.99, bottom=0.09, top=0.84)

    totals_mW = [sum(losses.values()) * 1e3 for losses in component_losses.values()]
    ax.set_xlim(-0.5, len(totals_mW) - 0.5 + 0.15)   # a little room right of the last bar
    ax.set_ylim(0, max(totals_mW) * 1.12)

    for x, losses in enumerate(component_losses.values()):
        draw_bar(fig, ax, x, losses, total_share=totals_mW[x] / sum(totals_mW))

    # Mechanisms in order of first appearance: HS, LS, inductor, capacitor
    mechanisms = list(dict.fromkeys(m for losses in component_losses.values() for m in losses))
    draw_legend(fig, mechanisms)
    style_axes(ax, list(component_losses))

    fig.savefig(f"{out_stem}.pdf")
    fig.savefig(f"{out_stem}.png", dpi=300)
    plt.close(fig)


def mW_text(value_mW):
    """Value label in mW: whole numbers, or '<1' for a loss too small to round."""
    return f"{value_mW:.0f}" if value_mW >= 1 else "<1"


def draw_bar(fig, ax, x, losses, total_share):
    """One stacked bar at x: segments, their values, and the total on top."""
    renderer = fig.canvas.get_renderer()
    px_per_mW = ax.transData.transform((0, 1))[1] - ax.transData.transform((0, 0))[1]
    bar_px = ax.transData.transform((BAR_WIDTH, 0))[0] - ax.transData.transform((0, 0))[0]

    bottom = 0.0
    too_small = []   # (segment centre [mW], value text): labelled beside the bar instead
    for mechanism, loss_W in losses.items():
        loss_mW = loss_W * 1e3
        style = MECHANISM_STYLE[mechanism]
        ax.bar(x, loss_mW, bottom=bottom, width=BAR_WIDTH, color=style["color"],
               hatch=style["hatch"], edgecolor="white", linewidth=0.8)
        centre = bottom + loss_mW / 2

        # Value inside the segment, if it fits
        label = ax.text(x, centre, mW_text(loss_mW), ha="center", va="center", color=style["text"])
        if style["hatch"]:   # solid patch behind the text so the hatch does not cross it
            label.set_bbox({"facecolor": style["color"], "edgecolor": "none", "pad": 0.5})
        box = label.get_window_extent(renderer)
        if box.width > 0.9 * bar_px or box.height > 0.9 * loss_mW * px_per_mW:
            label.remove()
            too_small.append((centre, mW_text(loss_mW)))
        bottom += loss_mW

    # Values of small segments: right of the bar with leader lines, pushed
    # apart so they do not overlap (the lowest one stays clear of the x axis)
    pitch_mW = OUTSIDE_LABEL_PITCH * fig.dpi / 72 / px_per_mW
    x_edge = x + BAR_WIDTH / 2
    label_y = -pitch_mW / 2
    for centre, text in too_small:
        label_y = max(centre, label_y + pitch_mW)
        ax.plot([x_edge, x_edge + 0.04, x_edge + 0.07], [centre, label_y, label_y],
                color=INK, linewidth=0.5)
        ax.text(x_edge + 0.09, label_y, text, ha="left", va="center", color=INK)

    # Total and share of the converter loss above the bar
    share = 100 * total_share
    if share >= 10:
        share_text = f"{share:.0f}%"
    elif share >= 0.1:
        share_text = f"{share:.1f}%"
    else:
        share_text = "<0.1%"
    ax.text(x, bottom + 0.02 * ax.get_ylim()[1], f"{mW_text(bottom)} mW\n({share_text})",
            ha="center", va="bottom", color=INK, fontweight="bold", linespacing=1.0)


def draw_legend(fig, mechanisms):
    """Legend above the plot, read row by row in the given order."""
    # Matplotlib fills legend columns top to bottom, so pass the entries column by column
    rows = math.ceil(len(mechanisms) / LEGEND_COLUMNS)
    order = [mechanisms[r * LEGEND_COLUMNS + c]
             for c in range(LEGEND_COLUMNS) for r in range(rows)
             if r * LEGEND_COLUMNS + c < len(mechanisms)]

    handles = [Patch(facecolor=MECHANISM_STYLE[m]["color"], hatch=MECHANISM_STYLE[m]["hatch"],
                     edgecolor="white", linewidth=0.5) for m in order]
    fig.legend(handles, [MECHANISM_STYLE[m]["label"] for m in order],
               loc="upper center", bbox_to_anchor=(0.55, 1.0), ncol=LEGEND_COLUMNS, frameon=False,
               handlelength=1.4, handleheight=1.0, handletextpad=0.4, columnspacing=1.0,
               borderaxespad=0.2)


def style_axes(ax, components):
    """Component names on x, light horizontal grid, only the bottom axis line."""
    ax.set_xticks(range(len(components)), components, color=INK)
    ax.set_ylabel("Power loss (mW)", color=INK)
    ax.yaxis.set_major_locator(MultipleLocator(Y_TICK_STEP))
    ax.tick_params(axis="both", colors=INK, length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.5)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(INK)
    ax.spines["bottom"].set_linewidth(0.6)
    ax.spines["bottom"].set_zorder(3)   # x-axis line drawn over the bars


# ============================================================================
# 5. Main
# ============================================================================
def main():
    D, I_valley, I_peak = buck_currents(V_IN, V_O, I_O, F_S, L)
    Q_oss = Q_OSS
    hs, T_j_hs = iterate_tj(lambda R: hs_mosfet_losses(V_IN, F_S, D, I_valley, I_peak, R,
                                                       t_r=T_R, t_f=T_F, Q_oss=Q_oss))
    ls, T_j_ls = iterate_tj(lambda R: ls_mosfet_losses(V_IN, F_S, D, I_valley, I_peak, R,
                                                       V_sd=V_SD, Q_rr=Q_RR, t_dead=T_DEAD))
    print(f"Tj HS = {T_j_hs:.1f} degC (R_DS(on) x{r_ds_on_at(T_j_hs) / R_DS_ON_25C:.2f}), "
          f"Tj LS = {T_j_ls:.1f} degC (R_DS(on) x{r_ds_on_at(T_j_ls) / R_DS_ON_25C:.2f})")

    component_losses = {
        "HS MOSFET": hs,
        "LS MOSFET": ls,
        "Inductor": inductor_losses(I_O, I_valley, I_peak, R_DCR, P_CORE),
        "Capacitor": capacitor_losses(I_valley, I_peak, R_ESR),
    }

    print(f"D = {D:.3f}, I_valley = {I_valley:.3f} A, I_peak = {I_peak:.3f} A, "
          f"Q_oss = {Q_oss * 1e9:.2f} nC "
          f"(C_oss curve 0-{V_IN:.0f} V gives {output_charge(V_IN, COSS_V, COSS_PF) * 1e9:.2f} nC)")
    for component, losses in component_losses.items():
        parts = ", ".join(f"{m} {p * 1e3:.1f} mW" for m, p in losses.items())
        print(f"{component:<10} {sum(losses.values()) * 1e3:7.1f} mW  ({parts})")
    total = sum(sum(losses.values()) for losses in component_losses.values())
    print(f"{'Total':<10} {total * 1e3:7.1f} mW")

    OUT_STEM.parent.mkdir(parents=True, exist_ok=True)
    plot_losses(component_losses, OUT_STEM)
    print(f"Saved {OUT_STEM}.pdf / .png")


if __name__ == "__main__":
    main()
