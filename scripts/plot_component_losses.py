"""Stacked bar chart of the power loss in each component of a synchronous buck.

x axis: component (HS MOSFET, LS MOSFET, inductor, capacitor)
y axis: loss [mW], each bar split into its loss mechanisms, labelled directly
        (no legend). The same mechanism has the same colour on every bar.

Both MOSFETs use real part data (onsemi NVTFS5C680NL datasheet, Rev. 3).
The inductor and capacitor losses are PLACEHOLDERS; replace them in
section 3 once those parts are chosen.

Saves docs/report/figures/component_losses.pdf (vector, fonts embedded, for LaTeX)
and    docs/report/figures/component_losses.png (for slides).

Run from the repo folder:  python scripts/plot_component_losses.py
Needs matplotlib:          pip install matplotlib
"""
import math
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator

# ----------------------------------------------------------------------------
# 1. Operating point: MOSFET worst case (R6), Vin = 21 V, full load
# ----------------------------------------------------------------------------
V_IN = 21.0        # [V]   input voltage (battery cutoff)
V_O = 18.0         # [V]   output voltage
I_O = 2.0          # [A]   output current (full load)
F_S = 200e3        # [Hz]  switching frequency (200 kHz main pick; 500 kHz also possible)
L = 82e-6          # [H]   inductance (200 kHz main pick)

# ----------------------------------------------------------------------------
# 2. MOSFET data: onsemi NVTFS5C680NL (same part for HS and LS)
# ----------------------------------------------------------------------------
R_DS_ON_25C = 26.5e-3     # [Ohm] max, V_GS = 10 V, T_J = 25 degC
R_DS_ON_HOT_FACTOR = 1.5  # [-]   R_DS(on)(T_J) / R_DS(on)(25 degC). ASSUMED; read from datasheet Fig. 5
T_R = 25e-9               # [s]   rise time (datasheet at V_GS = 4.5 V, R_G = 1 Ohm)
T_F = 23e-9               # [s]   fall time (same conditions)
Q_G = 6.0e-9              # [C]   total gate charge at V_GS = 10 V
V_DRIVE = 12.0            # [V]   gate driver supply
C_OSS = 161e-12           # [F]   output capacitance at V_DS = 25 V
V_SD = 0.9                # [V]   body diode forward voltage (typ, I_S = 10 A)
Q_RR = 7.0e-9             # [C]   body diode reverse recovery charge
T_DEAD = 20e-9            # [s]   dead time per edge. ASSUMED; set by the gate driver

# ----------------------------------------------------------------------------
# 3. Inductor and capacitor: PLACEHOLDER losses [W], to be replaced with real parts
# ----------------------------------------------------------------------------
INDUCTOR_LOSSES = {"Copper (DCR)": 0.20, "Core": 0.08}   # DCR * IL_rms^2, core loss
CAPACITOR_LOSSES = {"ESR": 0.01}                         # ESR * IC_rms^2

# ----------------------------------------------------------------------------
# Plot style (IEEE double column)
# ----------------------------------------------------------------------------
FIG_WIDTH = 7.16          # [in] IEEE double column (3.5 in single column is too narrow for in-bar labels)
FIG_HEIGHT = 2.6          # [in]
FONT_SIZE = 8             # [pt]
BAR_WIDTH = 0.55          # [x units]
Y_TICK_STEP = 100         # [mW]
MIN_LABEL_GAP = 10        # [pt] vertical spacing between stacked outside labels

plt.rcParams.update({
    "font.family": "Times New Roman",   # matches the IEEEtran body text
    "mathtext.fontset": "stix",         # Times-like math
    "font.size": FONT_SIZE,
    "pdf.fonttype": 42,                 # embed TrueType fonts in the PDF
    "ps.fonttype": 42,
    "hatch.linewidth": 0.6,
})

# One style per loss mechanism, shared by every component.
# Okabe-Ito colours (colourblind-safe); Okabe-Ito yellow replaced by sky blue,
# which is too light on white. Ohmic (I^2 R) losses share the Conduction blue.
# Hatching tells the mid-grey fills apart in a grayscale print.
#   label: text drawn on the chart (math text allowed)
#   text:  label colour when drawn inside the segment
MECHANISM_STYLE = {
    "Conduction":   {"label": "Conduction",              "color": "#0072B2", "hatch": "",     "text": "white"},
    "Copper (DCR)": {"label": "Copper (DCR)",            "color": "#0072B2", "hatch": "",     "text": "white"},
    "ESR":          {"label": "ESR",                     "color": "#0072B2", "hatch": "",     "text": "white"},
    "Switching":    {"label": "Switching",               "color": "#D55E00", "hatch": "///",  "text": "white"},
    "Gate drive":   {"label": "Gate drive",              "color": "#009E73", "hatch": "",     "text": "white"},
    "C_oss":        {"label": r"$C_{\mathrm{oss}}$",     "color": "#56B4E9", "hatch": "",     "text": "black"},
    "Body diode":   {"label": "Body diode",              "color": "#CC79A7", "hatch": "\\\\", "text": "black"},
    "Core":         {"label": "Core",                    "color": "#E69F00", "hatch": "...",  "text": "black"},
}
INK, GRID = "#000000", "#dddddd"

OUT_DIR = Path(__file__).resolve().parent.parent / "docs" / "report" / "figures"


# ----------------------------------------------------------------------------
# 4. Functions
# ----------------------------------------------------------------------------
def buck_currents(V_in, V_o, I_o, f_s, L):
    """Duty cycle and inductor current corners of a CCM buck.

    V_in  [V]   input voltage
    V_o   [V]   output voltage
    I_o   [A]   output current (= average inductor current)
    f_s   [Hz]  switching frequency
    L     [H]   inductance

    Returns (D, I_valley, I_peak):
    D         [-]  duty cycle (ideal)
    I_valley  [A]  inductor current when the HS switch turns on
    I_peak    [A]  inductor current when the HS switch turns off
    """
    D = V_o / V_in
    delta_i_L = (V_in - V_o) * D / (L * f_s)    # ripple, peak to peak
    return D, I_o - delta_i_L / 2, I_o + delta_i_L / 2


def hs_mosfet_losses(V_in, f_s, D, I_valley, I_peak, R_ds_on, t_r, t_f, Q_g, V_drive, C_oss):
    """High-side MOSFET losses. Hard-switched at both edges.

    V_in      [V]    input voltage (= V_DS while off)
    f_s       [Hz]   switching frequency
    D         [-]    duty cycle
    I_valley  [A]    current at turn-on
    I_peak    [A]    current at turn-off
    R_ds_on   [Ohm]  on-resistance at the operating junction temperature
    t_r       [s]    current rise time at turn-on
    t_f       [s]    current fall time at turn-off
    Q_g       [C]    total gate charge
    V_drive   [V]    gate drive voltage
    C_oss     [F]    output capacitance

    Returns {mechanism: loss [W]}.
    """
    # RMS of a trapezoid from I_valley to I_peak over the on-time D
    I_rms = math.sqrt(D * (I_valley**2 + I_valley * I_peak + I_peak**2) / 3)

    return {
        "Conduction": I_rms**2 * R_ds_on,
        "Switching": 0.5 * V_in * f_s * (I_valley * t_r + I_peak * t_f),
        "Gate drive": Q_g * V_drive * f_s,
        "C_oss": 0.5 * C_oss * V_in**2 * f_s,
    }


def ls_mosfet_losses(V_in, f_s, D, I_valley, I_peak, R_ds_on, Q_g, V_drive, V_sd, Q_rr, t_dead):
    """Low-side (synchronous) MOSFET losses.

    It turns on and off at ~0 V (the body diode conducts in the dead time),
    so it has no V-I switching loss and no C_oss loss of its own.

    V_in      [V]    input voltage
    f_s       [Hz]   switching frequency
    D         [-]    HS duty cycle (LS conducts for 1 - D)
    I_valley  [A]    current at the end of the LS on-time
    I_peak    [A]    current at the start of the LS on-time
    R_ds_on   [Ohm]  on-resistance at the operating junction temperature
    Q_g       [C]    total gate charge
    V_drive   [V]    gate drive voltage
    V_sd      [V]    body diode forward voltage
    Q_rr      [C]    body diode reverse recovery charge
    t_dead    [s]    dead time per edge

    Returns {mechanism: loss [W]}.
    """
    # RMS of a trapezoid from I_peak down to I_valley over the off-time 1 - D
    I_rms = math.sqrt((1 - D) * (I_valley**2 + I_valley * I_peak + I_peak**2) / 3)

    P_dead_time = V_sd * (I_valley + I_peak) * t_dead * f_s   # body diode conducts at both edges
    P_reverse_recovery = Q_rr * V_in * f_s                      # booked here; mostly heats the HS switch

    return {
        "Conduction": I_rms**2 * R_ds_on,
        "Gate drive": Q_g * V_drive * f_s,
        "Body diode": P_dead_time + P_reverse_recovery,
    }


def plot_losses(component_losses, out_stem):
    """Stacked bar chart in mW, one bar per component, every segment labelled.

    component_losses  {component: {mechanism: loss [W]}}, each inner dict in
                      stacking order (bottom to top); mechanisms must be keys
                      of MECHANISM_STYLE
    out_stem          output path without extension; writes .pdf and .png
    """
    fig, ax = plt.subplots(figsize=(FIG_WIDTH, FIG_HEIGHT))
    fig.subplots_adjust(left=0.08, right=0.99, bottom=0.11, top=0.97)

    components = list(component_losses)
    totals_mW = [sum(losses.values()) * 1e3 for losses in component_losses.values()]
    converter_total_mW = sum(totals_mW)
    y_top = max(totals_mW) * 1.12

    ax.set_xlim(-0.5, len(components) - 0.5 + 0.25)   # extra room right of the last bar for its labels
    ax.set_ylim(0, y_top)
    # Pixel sizes, to test whether a label fits inside its segment
    renderer = fig.canvas.get_renderer()
    px_per_mW = ax.transData.transform((0, 1))[1] - ax.transData.transform((0, 0))[1]
    bar_px = ax.transData.transform((BAR_WIDTH, 0))[0] - ax.transData.transform((0, 0))[0]

    for x, component in enumerate(components):
        bottom = 0.0
        outside = []   # (segment centre [mW], label text) for segments too small to hold text
        for mechanism, loss_W in component_losses[component].items():
            loss_mW = loss_W * 1e3
            style = MECHANISM_STYLE[mechanism]
            ax.bar(x, loss_mW, bottom=bottom, width=BAR_WIDTH, color=style["color"],
                   hatch=style["hatch"], edgecolor="white", linewidth=0.8)
            centre = bottom + loss_mW / 2
            segment_px = loss_mW * px_per_mW

            # Try one line, then two lines; if neither fits, label it outside the bar
            label = ax.text(x, centre, f"{style['label']} {loss_mW:.0f}",
                            ha="center", va="center", color=style["text"])
            if style["hatch"]:   # solid patch behind the text so the hatch does not cross it
                label.set_bbox({"facecolor": style["color"], "edgecolor": "none", "pad": 0.5})
            box = label.get_window_extent(renderer)
            if box.width > 0.9 * bar_px:
                label.set_text(f"{style['label']}\n{loss_mW:.0f}")
                box = label.get_window_extent(renderer)
            if box.width > 0.9 * bar_px or box.height > 0.9 * segment_px:
                label.remove()
                outside.append((centre, f"{style['label']} {loss_mW:.0f}"))
            bottom += loss_mW

        # Outside labels: right of the bar, pushed apart vertically, with leader lines
        min_gap_mW = MIN_LABEL_GAP * fig.dpi / 72 / px_per_mW
        label_y = None
        x_edge = x + BAR_WIDTH / 2
        for centre, text in outside:   # already bottom to top
            label_y = centre if label_y is None else max(centre, label_y + min_gap_mW)
            ax.plot([x_edge, x_edge + 0.06, x_edge + 0.10], [centre, label_y, label_y],
                    color=INK, linewidth=0.5)
            ax.text(x_edge + 0.12, label_y, text, ha="left", va="center", color=INK)

        # Total and share of the converter loss above the bar
        share = 100 * totals_mW[x] / converter_total_mW
        share_text = f"{share:.0f}%" if share >= 10 else f"{share:.1f}%"
        ax.text(x, totals_mW[x] + 0.02 * y_top, f"{totals_mW[x]:.0f} mW ({share_text})",
                ha="center", va="bottom", color=INK, fontweight="bold")

    ax.text(0.995, 0.97, f"Total converter loss: {converter_total_mW:.0f} mW",
            transform=ax.transAxes, ha="right", va="top", color=INK)

    ax.set_xticks(range(len(components)), components, color=INK)
    ax.set_ylabel("Power loss (mW)", color=INK)
    ax.yaxis.set_major_locator(MultipleLocator(Y_TICK_STEP))
    ax.tick_params(axis="y", colors=INK)
    ax.tick_params(axis="x", length=0)
    ax.grid(axis="y", color=GRID, linewidth=0.5)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(INK)
    ax.spines["bottom"].set_linewidth(0.6)

    fig.savefig(f"{out_stem}.pdf")
    fig.savefig(f"{out_stem}.png", dpi=300)
    plt.close(fig)


# ----------------------------------------------------------------------------
# 5. Main
# ----------------------------------------------------------------------------
if __name__ == "__main__":
    R_ds_on_hot = R_DS_ON_25C * R_DS_ON_HOT_FACTOR
    D, I_valley, I_peak = buck_currents(V_in=V_IN, V_o=V_O, I_o=I_O, f_s=F_S, L=L)

    component_losses = {
        "HS MOSFET": hs_mosfet_losses(
            V_in=V_IN, f_s=F_S, D=D, I_valley=I_valley, I_peak=I_peak,
            R_ds_on=R_ds_on_hot, t_r=T_R, t_f=T_F, Q_g=Q_G, V_drive=V_DRIVE, C_oss=C_OSS,
        ),
        "LS MOSFET": ls_mosfet_losses(
            V_in=V_IN, f_s=F_S, D=D, I_valley=I_valley, I_peak=I_peak,
            R_ds_on=R_ds_on_hot, Q_g=Q_G, V_drive=V_DRIVE, V_sd=V_SD, Q_rr=Q_RR, t_dead=T_DEAD,
        ),
        "Inductor": INDUCTOR_LOSSES,
        "Capacitor": CAPACITOR_LOSSES,
    }

    print(f"D = {D:.3f}, I_valley = {I_valley:.3f} A, I_peak = {I_peak:.3f} A")
    for component, losses in component_losses.items():
        parts = ", ".join(f"{m} {p * 1e3:.1f} mW" for m, p in losses.items())
        print(f"{component:<10} {sum(losses.values()) * 1e3:7.1f} mW  ({parts})")
    total = sum(sum(losses.values()) for losses in component_losses.values())
    print(f"{'Total':<10} {total * 1e3:7.1f} mW")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    plot_losses(component_losses, out_stem=OUT_DIR / "component_losses")
    print(f"Saved {OUT_DIR / 'component_losses'}.png / .pdf")
