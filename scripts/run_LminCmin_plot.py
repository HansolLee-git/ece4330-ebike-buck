"""Minimum L and C for the six operating points at one switching frequency.

Hand calculation only (PLECS is not needed). Step by step:

  1. For each operating point (3 battery voltages x 2 loads), calculate the
     smallest L that meets R3 (inductor ripple <= 0.6 A pk-pk).
  2. From the list of standard inductor values, take the first N_VALUES that are
     at least MARGIN above that L_min. If the list is too short at either end,
     print a flag and carry on.
  3. Calculate L_crit of the operating point, the L below which the diode buck
     runs in DCM. If L_crit is below the smallest chosen L, every chosen L is in
     CCM and L_crit is not drawn. Otherwise each chosen L is either
       CCM (L >= L_crit): C_min from the CCM ripple formulas, or
       DCM (L <  L_crit): the fixed duty cycle makes Vo rise above 18 V, so
           calculate Vo,dcm, Iout, the inductor ripple and C_min from the DCM
           formulas, then check Vo,dcm (R1) and the ripple (R3).
  4. Round each C_min up to the next standard capacitor value, then plot that C
     against L: one plot per operating point. CCM points are blue,
     DCM points that pass are green, DCM points that fail are red crosses, and
     L_crit is a vertical dashed line. Under each plot, a small table lists the
     chosen L values with their mode, Vo, Iout, ripple, C_min and DCM check.
  5. Plot the same six plots again with a vertical line at L_min + 20 %
     (NOMINAL_MARGIN x L_min) and a light gray area over the L values below it.
     A nominal design should not use those values; the points there show that
     the converter would still meet R1 if L came out low. Under each of these
     plots, the best point is listed: the lowest standard L at or above
     L_min + 20 %, with its C_min (C_min is nearly flat there).

The load enters the CCM formulas not at all, but the DCM formulas through Vo,dcm
and Iout. Ideal, lossless converter (no switch or diode drop, no pack resistance).

Output: one HTML report, reports/buck_report.html (the same file as
archive/scripts/run_buck_test.py, so running either script replaces the other's report).
Nothing else is saved. Uses the standard library only.
"""
import html
import math
from datetime import datetime
from pathlib import Path

# ----------------------------------------------------------------------------
# 1. Settings
# ----------------------------------------------------------------------------
REPO_DIR = Path(__file__).resolve().parent.parent
REPORT_PATH = REPO_DIR / "reports" / "buck_report.html"

FS = 100e3          # switching frequency [Hz]
VO_REF = 18.0       # output voltage target [V]
ESR = 0.0           # capacitor ESR [Ohm]; 0 = ideal capacitor

# Operating points (Vin, Rload): D = Vo / Vin (ideal feedforward duty)
OPERATING_POINTS = [(21.0, 9.0), (24.0, 9.0), (29.4, 9.0),      # full load, 2.0 A
                    (21.0, 72.0), (24.0, 72.0), (29.4, 72.0)]   # light load, 0.25 A

# Requirement limits
R1_MIN, R1_MAX = 17.1, 18.9     # Vo average [V] (checked for DCM points)
R2_MAX = 0.180                  # Vo ripple [V pk-pk]
R3_MAX = 0.6                    # iL ripple [A pk-pk]

# Standard (real-world) inductor values [uH], smallest first: E12 values, 1 to 1000 uH
L_STANDARD_UH = [1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2,
                 10, 12, 15, 18, 22, 27, 33, 39, 47, 56, 68, 82,
                 100, 120, 150, 180, 220, 270, 330, 390, 470, 560, 680, 820, 1000]
L_STANDARD = [value * 1e-6 for value in L_STANDARD_UH]          # [H]

# Standard (real-world) capacitor values [uF], smallest first. C_min is rounded up to these.
# E12 values, 0.1 to 1000 uF.
C_STANDARD_UF = [0.10, 0.12, 0.15, 0.18, 0.22, 0.27, 0.33, 0.39, 0.47, 0.56, 0.68, 0.82,
                 1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2,
                 10, 12, 15, 18, 22, 27, 33, 39, 47, 56, 68, 82,
                 100, 120, 150, 180, 220, 270, 330, 390, 470, 560, 680, 820, 1000]
C_STANDARD = [value * 1e-6 for value in C_STANDARD_UF]          # [F]

MARGIN = 1.0        # take standard values at least this far above L_min (1.2 = 20 % above)
N_VALUES = 5        # how many standard values to take for each operating point
NOMINAL_MARGIN = 1.2    # the "L_min + 20 %" line of the second set of plots

TICKS_PER_AXIS = 6      # labelled ticks per axis; small unlabelled dashes are added between them

# Frequency sweep (worst-case operating point: highest Vin, full load)
SWEEP_FREQS = [f * 1e3 for f in range(50, 501, 50)]     # [Hz]
SWEEP_VIN, SWEEP_RLOAD = 29.4, 9.0
SWEEP_CUTOFF = 200e3            # [Hz] frequencies below this are cut off after the sweep

# Load step (R4): the load steps between full load and light load, at the nominal battery voltage
R_FULL, R_LIGHT = 9.0, 72.0     # [Ohm] 2.0 A and 0.25 A at 18 V
NOM_VIN = 24.0                  # [V]
R4_MAX = 0.10 * VO_REF          # allowed output deviation [V pk]: 18 V +/- 10 %
TOL_L, TOL_C = 0.20, 0.20       # component tolerance: L at +20 %, C at -20 % is the worst case for R4

ASTERISK_NOTE = ("For some operating points, Lcrit is below the Lmin needed to limit the "
                 "current ripple, so DCM operation is not an option.")


# ----------------------------------------------------------------------------
# 2. Calculation
# ----------------------------------------------------------------------------
def duty_cycle(vin):
    """Ideal duty cycle D = Vo / Vin."""
    return VO_REF / vin


def l_min(vin, fs=FS):
    """Smallest L that meets R3: L_min = Vo (1 - D) / (R3_MAX * fs)."""
    return VO_REF * (1 - duty_cycle(vin)) / (R3_MAX * fs)


def l_crit(vin, rload, fs=FS):
    """L below which the diode buck is in DCM: L_crit = (1 - D) R / (2 fs)."""
    return (1 - duty_cycle(vin)) * rload / (2 * fs)


def il_ripple(vin, L, fs=FS):
    """CCM inductor ripple [A pk-pk]: diL = Vo (1 - D) / (L fs)."""
    return VO_REF * (1 - duty_cycle(vin)) / (L * fs)


def c_min_ccm(vin, L, fs=FS):
    """Smallest C that meets R2 in CCM: dVo = diL / (8 C fs) + diL ESR <= R2_MAX."""
    ripple = il_ripple(vin, L, fs)
    room = R2_MAX - ripple * ESR
    return ripple / (8 * fs * room) if room > 0 else math.inf


def vo_dcm(vin, rload, L):
    """Output voltage in DCM with the duty cycle fixed at D = Vo_ref / Vin.

    Vo,dcm = Vin / 2 * (-M + sqrt(M (M + 4))), with M = D^2 R / (2 L fs).
    (M is not defined in the course formula; this is the value that follows from
    the charge balance of the DCM buck, M = D^2 / K with K = 2 L fs / R.)
    """
    m = duty_cycle(vin) ** 2 * rload / (2 * L * FS)
    return vin / 2 * (-m + math.sqrt(m * (m + 4)))


def round_up_to_standard(c):
    """Smallest standard capacitor value >= c (math.inf if c is above the list)."""
    return next((value for value in C_STANDARD if value >= c * (1 - 1e-9)), math.inf)


def analyse(vin, rload, L, lcrit):
    """CCM or DCM numbers for one standard L value (a dictionary).

    "cmin" is the calculated C_min; "cstd" is C_min rounded up to a standard value.
    CCM (L >= L_crit): Vo = Vo_ref, Iout = Vo / R, CCM ripple, CCM C_min.
    DCM (L <  L_crit): Vo,dcm, Iout = Vo,dcm / R, ripple = (Vin - Vo,dcm) D / (L fs)
        (the inductor current peak), and
        dVo = Iout (1 - Iout / Ipk)^2 / (C fs) + Ipk ESR  ->  C_min.
        "ok" is True when Vo,dcm is within R1 and the ripple is within R3.
    """
    if L >= lcrit:
        cmin = c_min_ccm(vin, L)
        return {"L": L, "mode": "CCM", "vo": VO_REF, "io": VO_REF / rload,
                "ripple": il_ripple(vin, L), "cmin": cmin,
                "cstd": round_up_to_standard(cmin), "ok": None}

    vo = vo_dcm(vin, rload, L)
    io = vo / rload
    ripple = (vin - vo) * duty_cycle(vin) / (L * FS)
    room = R2_MAX - ripple * ESR
    cmin = io * (1 - io / ripple) ** 2 / (FS * room) if room > 0 else math.inf
    return {"L": L, "mode": "DCM", "vo": vo, "io": io, "ripple": ripple, "cmin": cmin,
            "cstd": round_up_to_standard(cmin),
            "ok": R1_MIN <= vo <= R1_MAX and ripple <= R3_MAX}


def pick_standard_values(vin, rload):
    """First N_VALUES standard inductors at least MARGIN above L_min.

    Prints a flag (and carries on) when MARGIN x L_min is below the first list
    entry, or when the list runs out before N_VALUES values are found.
    """
    wanted = MARGIN * l_min(vin)
    name = f"Vin = {vin:g} V, {rload:g} Ohm"
    if wanted < L_STANDARD[0]:
        print(f"FLAG ({name}): {MARGIN:g} x L_min = {wanted * 1e6:.1f} uH is below the "
              f"first list entry ({L_STANDARD_UH[0]} uH).")
    candidates = [L for L in L_STANDARD if L >= wanted]
    picked = candidates[:N_VALUES]
    if len(picked) < N_VALUES:
        print(f"FLAG ({name}): the list ran out, only {len(picked)} of {N_VALUES} "
              f"values are at least {wanted * 1e6:.1f} uH.")
    return picked


def calculate():
    """One result per operating point: L_min, L_crit and the analysed L values."""
    results = []
    for vin, rload in OPERATING_POINTS:
        picked = pick_standard_values(vin, rload)
        lcrit = l_crit(vin, rload)                       # before any C_min is calculated
        below_all = bool(picked) and lcrit < picked[0]   # every chosen L is CCM
        if below_all:
            print(f"* (Vin = {vin:g} V, {rload:g} Ohm): L_crit = {lcrit * 1e6:.1f} uH is below "
                  f"the smallest chosen L ({picked[0] * 1e6:g} uH); all chosen values are CCM.")
        # Best point: the lowest standard L at or above L_min + 20 % (None if the list has none)
        best_l = next((L for L in L_STANDARD
                       if L >= NOMINAL_MARGIN * l_min(vin) * (1 - 1e-9)), None)
        for p in (analysed := [analyse(vin, rload, L, lcrit) for L in picked]):
            if math.isfinite(p["cmin"]) and not math.isfinite(p["cstd"]):
                print(f"FLAG (Vin = {vin:g} V, {rload:g} Ohm, L = {p['L'] * 1e6:g} uH): C_min = "
                      f"{p['cmin'] * 1e6:.1f} uF is above the largest standard value "
                      f"({C_STANDARD_UF[-1]} uF), so it is not plotted.")
        results.append({
            "vin": vin, "rload": rload, "duty": duty_cycle(vin),
            "l_min": l_min(vin), "l_wanted": MARGIN * l_min(vin),
            "l_nominal": NOMINAL_MARGIN * l_min(vin), "l_crit": lcrit,
            "best": analyse(vin, rload, best_l, lcrit) if best_l else None,
            "asterisk": below_all, "show_lcrit": bool(picked) and not below_all,
            "points": analysed,
        })
    return results


def sweep_frequencies():
    """Minimum steady state (L, C) point at each sweep frequency for the worst-case operating point.

    L = lowest standard value at or above NOMINAL_MARGIN x L_min(fs); C = C_min of that L
    rounded up to a standard value. Prints a flag and carries on when a list is too short
    or the point would not be in CCM.
    """
    rows = []
    for fs in SWEEP_FREQS:
        lmin = l_min(SWEEP_VIN, fs)
        wanted = NOMINAL_MARGIN * lmin
        L = next((v for v in L_STANDARD if v >= wanted * (1 - 1e-9)), None)
        name = f"fs = {fs / 1e3:g} kHz"
        if L is None:
            print(f"FLAG ({name}): {NOMINAL_MARGIN:g} x L_min = {wanted * 1e6:.1f} uH is above the "
                  f"largest list entry ({L_STANDARD_UH[-1]} uH).")
            rows.append({"fs": fs, "l_min": lmin, "l_wanted": wanted, "L": None,
                         "cmin": math.inf, "cstd": math.inf, "ripple": math.nan, "ccm": False})
            continue
        if wanted < L_STANDARD[0]:
            print(f"FLAG ({name}): {NOMINAL_MARGIN:g} x L_min = {wanted * 1e6:.1f} uH is below the "
                  f"first list entry ({L_STANDARD_UH[0]} uH), so the first entry is used.")
        ccm = L >= l_crit(SWEEP_VIN, SWEEP_RLOAD, fs)
        if not ccm:
            print(f"FLAG ({name}): L = {L * 1e6:g} uH is below L_crit, so the CCM formula does not apply.")
        cmin = c_min_ccm(SWEEP_VIN, L, fs)
        cstd = round_up_to_standard(cmin)
        if math.isfinite(cmin) and not math.isfinite(cstd):
            print(f"FLAG ({name}): C_min = {cmin * 1e6:.1f} uF is above the largest standard value.")
        elif cstd == C_STANDARD[0] and cmin < C_STANDARD[0]:
            print(f"FLAG ({name}): C_min = {cmin * 1e6:.2f} uF is below the first list entry "
                  f"({C_STANDARD_UF[0]:g} uF), so the first entry is used.")
        rows.append({"fs": fs, "l_min": lmin, "l_wanted": wanted, "L": L, "cmin": cmin,
                     "cstd": cstd, "ripple": il_ripple(SWEEP_VIN, L, fs), "ccm": ccm})
    return rows


def transient_rows(sweep):
    """R4 sizing for each sweep point at or above SWEEP_CUTOFF: C_R4 >= L (dI / dV)^2, with L at +TOL_L.

    Neglecting damping the peak deviation is dV = dI sqrt(L / C), so C_R4 = L (dI / dV)^2 with
    dV = R4_MAX. The nominal C is the next standard value at or above C_R4 / (1 - TOL_C), so it
    still meets R4 with C at -TOL_C; the undamped peak is then checked with L at +TOL_L and
    C at -TOL_C. The deviation does not depend on Vin in CCM; L only has to stay above L_crit
    at 72 Ohm.
    """
    di = VO_REF / R_FULL - VO_REF / R_LIGHT                  # load current step [A]
    rows = []
    for r in sweep:
        L = r["L"]
        if r["fs"] < SWEEP_CUTOFF * (1 - 1e-9):               # frequencies below the cutoff are dropped
            continue
        if L is None or not math.isfinite(r["cstd"]):
            continue
        name = f"fs = {r['fs'] / 1e3:g} kHz"
        if L < l_crit(NOM_VIN, R_LIGHT, r["fs"]):
            print(f"FLAG ({name}): L = {L * 1e6:g} uH is below L_crit at {R_LIGHT:g} Ohm, "
                  f"so the CCM step model does not apply.")
        l_hi = L * (1 + TOL_L)
        c_r4 = l_hi * (di / R4_MAX) ** 2
        c_nom = round_up_to_standard(c_r4 / (1 - TOL_C))
        if not math.isfinite(c_nom):
            print(f"FLAG ({name}): C_R4 / {1 - TOL_C:g} = {c_r4 / (1 - TOL_C) * 1e6:.0f} uF is above "
                  f"the largest standard value ({C_STANDARD_UF[-1]:g} uF).")
            continue
        c_lo = c_nom * (1 - TOL_C)
        rows.append({"fs": r["fs"], "L": L, "l_hi": l_hi, "cmin": r["cmin"], "cstd": r["cstd"],
                     "di": di, "c_r4": c_r4, "c_nom": c_nom, "c_lo": c_lo,
                     "simple": di * math.sqrt(l_hi / c_lo)})
    return rows


# ----------------------------------------------------------------------------
# 3. Report
# ----------------------------------------------------------------------------
def nice_ticks(lo, hi, count=5):
    span = (hi - lo) or 1.0
    raw = span / count
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 5, 10) if m * mag >= raw)
    first = math.ceil(lo / step - 1e-9) * step
    ticks = []
    while first <= hi + 1e-9 * span:
        ticks.append(round(first, 10))
        first += step
    return ticks


def minor_ticks(lo, hi, major):
    """Unlabelled tick positions between the labelled ones (5 per step, 4 if the step starts with 2)."""
    if len(major) < 2:
        return []
    step = major[1] - major[0]
    n = 4 if round(step / 10 ** math.floor(math.log10(step))) == 2 else 5
    sub = step / n
    ticks = []
    k = math.ceil(lo / sub - 1e-9)
    while k * sub <= hi + 1e-9 * sub:
        if k % n != 0:                                      # skip the labelled positions
            ticks.append(round(k * sub, 10))
        k += 1
    return ticks


def point_tip(p):
    """Hover text of one point; '|' separates the lines."""
    text = (f"L = {p['L'] * 1e6:g} µH|C_min = {p['cmin'] * 1e6:.4f} µF (calculated)|"
            f"C = {cstd_text(p)} (standard, rounded up)|")
    if p["mode"] == "CCM":
        return text + "CCM"
    result = "PASS" if p["ok"] else f"FAIL ({', '.join(fail_reasons(p))})"
    return text + f"DCM: Vo = {p['vo']:.3f} V, ripple = {p['ripple']:.3f} A|{result}"


def fail_reasons(p):
    """Which DCM checks a point fails: 'Vo' (R1) and/or 'ripple' (R3)."""
    return [name for name, bad in (("Vo", not R1_MIN <= p["vo"] <= R1_MAX),
                                   ("ripple", p["ripple"] > R3_MAX)) if bad]


def svg_plot(points, title, y_max, lcrit_um=None, lnom_um=None, width=350, height=250):
    """C_min (uF) against L (uH) for one operating point, as an inline SVG string.

    The plotted C is C_min rounded up to a standard value (points above the list are skipped).
    Blue dot = CCM, green dot = DCM and passes, red cross = DCM and fails.
    Hovering over a point shows its L and C_min (see TOOLTIP_SCRIPT).
    lcrit_um: L_crit in uH, drawn as a vertical dashed line (None = not drawn).
    lnom_um: L_min + 20 % in uH (None = not drawn): a vertical line, with a light
        gray area over the L values below it. The points stay fully visible.
    """
    ml, mr, mt, mb = 52, 14, 28, 38
    pw, ph = width - ml - mr, height - mt - mb
    out = [f'<svg viewBox="0 0 {width} {height}" width="{width}" role="img" '
           f'aria-label="{html.escape(title)}: standard C versus L">',
           f'<text x="{ml}" y="16" class="ptitle">{html.escape(title)}</text>']
    shown = [p for p in points if math.isfinite(p["cstd"])]
    if not shown:
        out.append(f'<text x="{ml}" y="{mt + 20}">no standard values found</text></svg>')
        return "".join(out)

    x = [p["L"] * 1e6 for p in shown]                   # [uH]
    y = [p["cstd"] * 1e6 for p in shown]                # [uF]
    extra = [v for v in (lcrit_um, lnom_um) if v]          # lines that must stay on the plot
    x0, x1 = min(x + extra), max(x + extra)
    pad = 0.1 * ((x1 - x0) or x0)
    x0, x1 = x0 - pad, x1 + pad
    y0, y1 = 0.0, y_max

    def px(v):
        return ml + (v - x0) / (x1 - x0) * pw

    def py(v):
        return mt + (y1 - v) / (y1 - y0) * ph

    y_ticks = nice_ticks(y0, y1, TICKS_PER_AXIS)
    for tick in y_ticks:                                    # labelled y ticks, with a grid line
        out.append(f'<line x1="{ml}" x2="{ml + pw}" y1="{py(tick):.1f}" y2="{py(tick):.1f}" class="grid"/>')
        out.append(f'<line x1="{ml - 5}" x2="{ml}" y1="{py(tick):.1f}" y2="{py(tick):.1f}" class="axis"/>')
        out.append(f'<text x="{ml - 8}" y="{py(tick) + 4:.1f}" text-anchor="end">{tick:g}</text>')
    for tick in minor_ticks(y0, y1, y_ticks):               # small dashes between them
        out.append(f'<line x1="{ml - 3}" x2="{ml}" y1="{py(tick):.1f}" y2="{py(tick):.1f}" class="axis"/>')
    x_ticks = nice_ticks(x0, x1, TICKS_PER_AXIS)
    for tick in x_ticks:                                    # labelled x ticks
        out.append(f'<line x1="{px(tick):.1f}" x2="{px(tick):.1f}" y1="{mt + ph}" y2="{mt + ph + 5}" class="axis"/>')
        out.append(f'<text x="{px(tick):.1f}" y="{mt + ph + 18}" text-anchor="middle">{tick:g}</text>')
    for tick in minor_ticks(x0, x1, x_ticks):               # small dashes between them
        out.append(f'<line x1="{px(tick):.1f}" x2="{px(tick):.1f}" y1="{mt + ph}" y2="{mt + ph + 3}" class="axis"/>')
    out.append(f'<rect x="{ml}" y="{mt}" width="{pw}" height="{ph}" class="frame"/>')

    if lnom_um:
        xn = px(lnom_um)
        if xn > ml:                                         # gray area: L below L_min + 20 %
            out.append(f'<rect x="{ml}" y="{mt}" width="{min(xn, ml + pw) - ml:.1f}" height="{ph}" '
                       f'fill="#6b7280" fill-opacity="0.16"/>')
        side = "end" if xn > ml + 0.6 * pw else "start"
        out.append(f'<line x1="{xn:.1f}" x2="{xn:.1f}" y1="{mt}" y2="{mt + ph}" '
                   f'stroke="#555" stroke-width="1.4"/>')
        out.append(f'<text x="{xn + (-4 if side == "end" else 4):.1f}" y="{mt + ph - 6}" '
                   f'text-anchor="{side}" fill="#555">'
                   f'Lmin + {(NOMINAL_MARGIN - 1) * 100:.0f}% = {lnom_um:.0f} µH</text>')

    if lcrit_um:
        xl = px(lcrit_um)
        side = "end" if xl > ml + 0.6 * pw else "start"
        out.append(f'<line x1="{xl:.1f}" x2="{xl:.1f}" y1="{mt}" y2="{mt + ph}" '
                   f'stroke="#e67e22" stroke-width="1.4" stroke-dasharray="5,4"/>')
        out.append(f'<text x="{xl + (-4 if side == "end" else 4):.1f}" y="{mt + 12}" '
                   f'text-anchor="{side}" fill="#e67e22">Lcrit = {lcrit_um:.0f} µH</text>')

    line = " ".join(f"{px(a):.1f},{py(b):.1f}" for a, b in zip(x, y))
    out.append(f'<polyline points="{line}" fill="none" stroke="#8aa4cf" stroke-width="1.4"/>')
    for p, a, b in zip(shown, x, y):
        cx, cy = px(a), py(b)
        if p["mode"] == "CCM":
            mark = f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4" fill="#1f5fbf"/>'
        elif p["ok"]:
            mark = f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4.5" fill="#0a6b2d"/>'
        else:
            mark = (f'<path d="M{cx - 5:.1f},{cy - 5:.1f} L{cx + 5:.1f},{cy + 5:.1f} '
                    f'M{cx - 5:.1f},{cy + 5:.1f} L{cx + 5:.1f},{cy - 5:.1f}" '
                    f'stroke="#b00020" stroke-width="2.2" fill="none"/>')
        # The group carries the hover text; the invisible circle makes the point easy to hit.
        out.append(f'<g class="pt" data-tip="{html.escape(point_tip(p), quote=True)}">'
                   f'<circle class="hit" cx="{cx:.1f}" cy="{cy:.1f}" r="10"/>{mark}</g>')
    out.append(f'<text x="{ml + pw / 2}" y="{height - 4}" text-anchor="middle">L (µH)</text>')
    out.append(f'<text transform="translate(13 {mt + ph / 2}) rotate(-90)" text-anchor="middle">'
               f'C, standard (µF)</text>')
    out.append("</svg>")
    return "".join(out)


def status_cell(p):
    """Pass/fail text for a point: blank for CCM, PASS or FAIL (reason) for DCM."""
    if p["mode"] == "CCM":
        return "-"
    if p["ok"]:
        return '<span class="pass">PASS</span>'
    return f'<span class="fail">FAIL ({", ".join(fail_reasons(p))})</span>'


# Hover tooltip: shows the data-tip text of the point under the mouse (no libraries).
TOOLTIP_SCRIPT = """<div id="tip"></div>
<script>
const tip = document.getElementById("tip");
document.querySelectorAll(".pt").forEach(pt => {
  pt.addEventListener("mousemove", e => {
    tip.textContent = pt.dataset.tip.split("|").join("\\n");
    tip.style.display = "block";
    const nearRight = e.clientX > window.innerWidth - tip.offsetWidth - 30;
    tip.style.left = (nearRight ? e.pageX - tip.offsetWidth - 14 : e.pageX + 14) + "px";
    tip.style.top = (e.pageY + 14) + "px";
  });
  pt.addEventListener("mouseleave", () => { tip.style.display = "none"; });
});
</script>"""


def point_table(r):
    """Small table (HTML) of one operating point: one row per chosen L."""
    rows = "".join(
        f"<tr><td>{p['L'] * 1e6:g}</td><td>{p['mode']}</td><td>{p['vo']:.3f}</td>"
        f"<td>{p['io']:.3f}</td><td>{p['ripple']:.3f}</td><td>{cmin_text(p)}</td>"
        f"<td>{cstd_text(p)}</td>"
        f"<td>{status_cell(p)}</td></tr>"
        for p in r["points"])
    return ("<table class='small'><tr><th>L (µH)</th><th>Mode</th><th>Vo (V)</th><th>Iout (A)</th>"
            "<th>ΔiL (A pk-pk)</th><th>C_min (µF)</th><th>C std (µF)</th><th>DCM check</th></tr>" + rows + "</table>")


def best_text(r):
    """Text (HTML) under a plot: the lowest standard L at or above L_min + 20 %, with its C."""
    percent = f"{(NOMINAL_MARGIN - 1) * 100:.0f} %"
    b = r["best"]
    if b is None:
        return f"<p class='best'>Best point: no standard value at or above L_min + {percent}.</p>"
    if not math.isfinite(b["cmin"]):
        c = "no C works"
    elif not math.isfinite(b["cstd"]):
        c = f"C_min = {b['cmin'] * 1e6:.2f} µF, above list"
    else:
        c = f"C = {cstd_text(b)} µF</b> (C_min {b['cmin'] * 1e6:.2f} µF, {b['mode']})<b>"
    return f"<p class='best'>Best point: <b>L = {b['L'] * 1e6:g} µH, {c}</b></p>"


def make_figures(results, y_max, show_nominal=False, with_tables=False, with_best=False):
    """The six plots (HTML), each in its own cell.

    show_nominal adds the L_min + 20 % line and gray area; with_tables adds the
    small table of that operating point under its plot; with_best adds the best point.
    """
    cells = []
    for r in results:
        plot = svg_plot(r["points"],
                        f"Vin = {r['vin']:g} V, {r['rload']:g} Ω, D = {r['duty']:.3f}"
                        + (" *" if r["asterisk"] else ""),
                        y_max, r["l_crit"] * 1e6 if r["show_lcrit"] else None,
                        r["l_nominal"] * 1e6 if show_nominal else None)
        cells.append(f"<div class='cell'>{plot}{point_table(r) if with_tables else ''}"
                     f"{best_text(r) if with_best else ''}</div>")
    return "".join(cells)


def chosen_text(r):
    """The chosen standard L values of one operating point, in uH."""
    return ", ".join(f"{p['L'] * 1e6:g}" for p in r["points"]) or "-"


def cstd_text(p):
    """The standard C of one point in uF (or a message when C_min is above the list)."""
    return f"{p['cstd'] * 1e6:g}" if math.isfinite(p["cstd"]) else "above list"


def cmin_text(p):
    """C_min of one point in uF, or a message when the ESR alone is too large."""
    return f"{p['cmin'] * 1e6:.2f}" if math.isfinite(p["cmin"]) else "no C works"


def svg_sweep(rows, key, ylabel, title, tip, ref=None, width=520, height=270):
    """One value of the frequency sweep against fs (kHz), as an inline SVG string.

    key: "L" or "cstd" (value in H or F, plotted in uH or uF); tip(row) gives the hover text.
    ref: optional (label, key) of a dashed gray curve, e.g. the calculated 1.2 x L_min.
    """
    ml, mr, mt, mb = 52, 14, 28, 38
    pw, ph = width - ml - mr, height - mt - mb
    shown = [r for r in rows if r[key] is not None and math.isfinite(r[key])]
    out = [f'<svg viewBox="0 0 {width} {height}" width="{width}" role="img" '
           f'aria-label="{html.escape(title)}">',
           f'<text x="{ml}" y="16" class="ptitle">{html.escape(title)}</text>']
    if not shown:
        out.append(f'<text x="{ml}" y="{mt + 20}">no standard values found</text></svg>')
        return "".join(out)
    xs = [r["fs"] / 1e3 for r in shown]                                  # [kHz]
    ys = [r[key] * 1e6 for r in shown]                                   # [uH] or [uF]
    ref_ys = [r[ref[1]] * 1e6 for r in rows] if ref else []
    fs_list = [r["fs"] for r in rows]
    x0, x1 = min(fs_list) / 1e3 - 25, max(fs_list) / 1e3 + 25
    y0, y1 = 0.0, max(ys + ref_ys) * 1.1

    def px(v):
        return ml + (v - x0) / (x1 - x0) * pw

    def py(v):
        return mt + (y1 - v) / (y1 - y0) * ph

    y_ticks = nice_ticks(y0, y1, TICKS_PER_AXIS)
    for tick in y_ticks:
        out.append(f'<line x1="{ml}" x2="{ml + pw}" y1="{py(tick):.1f}" y2="{py(tick):.1f}" class="grid"/>')
        out.append(f'<line x1="{ml - 5}" x2="{ml}" y1="{py(tick):.1f}" y2="{py(tick):.1f}" class="axis"/>')
        out.append(f'<text x="{ml - 8}" y="{py(tick) + 4:.1f}" text-anchor="end">{tick:g}</text>')
    for tick in minor_ticks(y0, y1, y_ticks):
        out.append(f'<line x1="{ml - 3}" x2="{ml}" y1="{py(tick):.1f}" y2="{py(tick):.1f}" class="axis"/>')
    for f in fs_list:                                                    # one labelled tick per sweep point
        a = px(f / 1e3)
        out.append(f'<line x1="{a:.1f}" x2="{a:.1f}" y1="{mt + ph}" y2="{mt + ph + 5}" class="axis"/>')
        out.append(f'<text x="{a:.1f}" y="{mt + ph + 18}" text-anchor="middle">{f / 1e3:g}</text>')
    out.append(f'<rect x="{ml}" y="{mt}" width="{pw}" height="{ph}" class="frame"/>')
    if ref:
        line = " ".join(f"{px(r['fs'] / 1e3):.1f},{py(r[ref[1]] * 1e6):.1f}" for r in rows)
        out.append(f'<polyline points="{line}" fill="none" stroke="#888" stroke-width="1.4" '
                   f'stroke-dasharray="5,4"/>')
        out.append(f'<text x="{ml + pw - 6}" y="{mt + 14}" text-anchor="end" fill="#666">'
                   f'- - {html.escape(ref[0])}</text>')
    line = " ".join(f"{px(a):.1f},{py(b):.1f}" for a, b in zip(xs, ys))
    out.append(f'<polyline points="{line}" fill="none" stroke="#8aa4cf" stroke-width="1.4"/>')
    for r, a, b in zip(shown, xs, ys):
        cx, cy = px(a), py(b)
        out.append(f'<g class="pt" data-tip="{html.escape(tip(r), quote=True)}">'
                   f'<circle class="hit" cx="{cx:.1f}" cy="{cy:.1f}" r="10"/>'
                   f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4" fill="#1f5fbf"/></g>')
    out.append(f'<text x="{ml + pw / 2}" y="{height - 4}" text-anchor="middle">fs (kHz)</text>')
    out.append(f'<text transform="translate(13 {mt + ph / 2}) rotate(-90)" text-anchor="middle">'
               f'{html.escape(ylabel)}</text>')
    out.append("</svg>")
    return "".join(out)


def sweep_tip(r):
    """Hover text of one sweep point; '|' separates the lines."""
    if r["L"] is None:
        return f"fs = {r['fs'] / 1e3:g} kHz|no standard L"
    return (f"fs = {r['fs'] / 1e3:g} kHz|L = {r['L'] * 1e6:g} µH|"
            f"C_min = {r['cmin'] * 1e6:.3f} µF (calculated)|C = {cstd_text(r)} µF (standard)")


def sweep_table(rows):
    """Table (HTML) of the sweep: one row per frequency."""
    body = "".join(
        f"<tr><td>{r['fs'] / 1e3:g}</td><td>{r['l_min'] * 1e6:.1f}</td><td>{r['l_wanted'] * 1e6:.1f}</td>"
        f"<td>{r['L'] * 1e6:g}</td><td>{r['ripple']:.3f}</td><td>{cmin_text(r)}</td>"
        f"<td>{cstd_text(r)}</td></tr>" if r["L"] is not None else
        f"<tr><td>{r['fs'] / 1e3:g}</td><td>{r['l_min'] * 1e6:.1f}</td><td>{r['l_wanted'] * 1e6:.1f}</td>"
        f"<td colspan='4'>no standard L</td></tr>"
        for r in rows)
    return ("<table><tr><th>fs (kHz)</th><th>L_min (µH)</th><th>L_min × "
            f"{NOMINAL_MARGIN:g} (µH)</th><th>L (µH)</th><th>ΔiL (A pk-pk)</th>"
            "<th>C_min (µF)</th><th>C std (µF)</th></tr>" + body + "</table>")


def frac(num, den):
    """A fraction (HTML): numerator over denominator."""
    return f'<span class="frac"><span>{num}</span><span>{den}</span></span>'


def sqrt_of(x):
    """A square root (HTML) with a bar over its argument."""
    return f'<span class="sqrt">√<span class="rad">{x}</span></span>'


def deriv_row(eq, why):
    """One line of a derivation: the equation, and a short reason beside it."""
    return f'<div class="drow"><div class="eqn">{eq}</div><div class="why">{why}</div></div>'


def transient_tip(r):
    """Hover text of one transient point; '|' separates the lines."""
    return (f"fs = {r['fs'] / 1e3:g} kHz|L = {r['L'] * 1e6:g} µH (L + tol check, +{TOL_L * 100:.0f} %: {r['l_hi'] * 1e6:g} µH)|"
            f"C_R4 = {r['c_r4'] * 1e6:.1f} µF|C nominal = {r['c_nom'] * 1e6:g} µF|"
            f"C for R2 = {r['cstd'] * 1e6:g} µF")


def transient_chapter(rows):
    """The chapter on the load step (HTML): the R4 sizing of C, in a short worked form."""
    if not rows:
        return ""
    ex = next((r for r in rows if r["fs"] == SWEEP_CUTOFF), rows[0])   # example: the cutoff frequency (200 kHz)
    di = ex["di"]
    ratio = (di / R4_MAX) ** 2
    root_lc = sqrt_of("L / C")
    eq1 = (f"ΔV ≈ ΔI · {root_lc} &nbsp;&nbsp;⇒&nbsp;&nbsp; C<sub>R4</sub> ≥ L · "
           f"({frac('ΔI', 'ΔV')})<sup>2</sup>")
    lo, hi = min(r["c_r4"] / r["cmin"] for r in rows), max(r["c_r4"] / r["cmin"] for r in rows)
    body = "".join(
        f"<tr><td>{r['fs'] / 1e3:g}</td><td>{r['L'] * 1e6:g}</td><td>{r['l_hi'] * 1e6:.0f}</td>"
        f"<td>{r['cmin'] * 1e6:.2f}</td><td>{r['c_r4'] * 1e6:.1f}</td>"
        f"<td><b>{r['c_nom'] * 1e6:g}</b></td>"
        f"<td class='{'pass' if r['simple'] <= R4_MAX * (1 + 1e-9) else 'fail'}'>{r['simple']:.2f}</td>"
        f"</tr>"
        for r in rows)
    table = ("<table><tr><th>fs (kHz)</th><th>L (µH)</th>"
             f"<th>L + tol check, +{TOL_L * 100:.0f} % (µH)</th><th>C for R2 (µF)</th><th>C<sub>R4</sub> (µF)</th>"
             f"<th>C nominal, E12 ≥ C<sub>R4</sub>/{1 - TOL_C:g} (µF)</th>"
             f"<th>ΔV at L + tol check, C −{TOL_C * 100:.0f} % (V)</th></tr>{body}</table>")
    plot = svg_sweep(rows, "c_nom", "C, standard (µF)", "Nominal C for R4 against frequency",
                     transient_tip, ref=("C for the steady-state ripple (R2)", "cstd"))
    first, last = rows[0], rows[-1]
    return f"""<h1 class="chapter">Transient Response - A Larger Capacitor Is Needed</h1>

<h2>1. Capacitor sizing for the load step (R4)</h2>
<p class="prose">For the load step (R4), the converter is open loop: nothing corrects V<sub>o</sub> after the load
changes. When the load current steps by ΔI = {di:.2f} A ({VO_REF / R_LIGHT:.2f} A to {VO_REF / R_FULL:.1f} A and back,
{R_LIGHT:g} Ω ↔ {R_FULL:g} Ω), the inductor current cannot follow instantly, the capacitor supplies or absorbs the
difference, and the LC filter rings. Neglecting damping, the peak deviation is</p>
<div class="eqn center">{eq1}</div>
<p class="prose">with ΔV = {R4_MAX:g} V (the ±10 % band, {VO_REF - R4_MAX:g} to {VO_REF + R4_MAX:g} V), and C<sub>R4</sub> being the capacitance needed to limit the transient voltage response to {R4_MAX:g} V in accordance with R4. Since
(ΔI / ΔV)² = {ratio:.3f} ≈ {ratio:.2f}, R4 requires roughly 1 µF of capacitance per µH of inductance. Evaluating at the nominal L values found from the steady state analysis, plus a potential
+{TOL_L * 100:.0f} % tolerance in the inductor values (the L + tol check in the table below) that would add to the
voltage overshoot, the new required capacitance, C<sub>R4</sub>, is about {lo:.0f} to {hi:.0f} times larger than the
capacitance that the steady-state ripple needs, C<sub>R2</sub>. In this way, <i>R4, not the ripple, sizes the capacitor</i>.</p>
<p class="prose">Again, we should add a safety factor of {TOL_C * 100:.0f} % to the newly calculated C<sub>R4</sub> values
(C<sub>R4</sub> / {1 - TOL_C:g}), to account for manufacturing tolerances, then round up to the next standard E12 value.</p>

<h2>2. Capacitance needed from {first['fs'] / 1e3:g} kHz to {last['fs'] / 1e3:g} kHz</h2>
<p class="prose">Two different {TOL_L * 100:.0f} % factors are used, for two different reasons. In the steady state analysis,
the nominal L is rounded up to at least L_min × {NOMINAL_MARGIN:g} so that it sufficiently limits the inductor current
ripple (R3). The L in the table below is that nominal value from the sweep. The <b>L + tol check</b> column is a
separate tolerance check: if the nominal L varied up by {TOL_L * 100:.0f} %, the voltage overshoot would still have to
stay within {R4_MAX:g} V, so C<sub>R4</sub> is calculated with that larger L. Likewise, C is taken
{TOL_C * 100:.0f} % low. The deviation does not depend on V<sub>in</sub> in CCM, so each row holds at every battery
voltage.</p>
{table}
<div class="figs">{plot}</div>
<p class="prose">At {ex['fs'] / 1e3:g} kHz, for example, L = {ex['L'] * 1e6:g} µH becomes {ex['l_hi'] * 1e6:.0f} µH in the L + tol check
(+{TOL_L * 100:.0f} %), C<sub>R4</sub> = {ex['l_hi'] * 1e6:.0f} µH × {ratio:.2f} = {ex['c_r4'] * 1e6:.0f} µF, and the nominal
value is the next E12 value at or above {ex['c_r4'] * 1e6:.0f} / {1 - TOL_C:g} = {ex['c_r4'] / (1 - TOL_C) * 1e6:.0f} µF,
which is <b>{ex['c_nom'] * 1e6:g} µF</b>. Across the sweep the nominal C runs from {last['c_nom'] * 1e6:g} µF at
{last['fs'] / 1e3:g} kHz (L = {last['L'] * 1e6:g} µH) to {first['c_nom'] * 1e6:g} µF at {first['fs'] / 1e3:g} kHz
(L = {first['L'] * 1e6:g} µH): a smaller L needs less C, so the higher frequencies need the smaller capacitors.</p>
"""


def build_report(results, sweep, transient):
    # Table of L_min, L_crit and the chosen standard values
    lmin_rows = "".join(
        f"<tr><td>{r['vin']:g}</td><td>{r['rload']:g}</td><td>{r['duty']:.3f}</td>"
        f"<td>{r['l_min'] * 1e6:.1f}</td><td>{r['l_wanted'] * 1e6:.1f}</td>"
        f"<td>{chosen_text(r)}</td>"
        f"<td>{r['l_crit'] * 1e6:.1f}{'*' if r['asterisk'] else ''}</td></tr>"
        for r in results)

    # One plot per operating point, all with the same standard-C axis
    finite = [p["cstd"] * 1e6 for r in results for p in r["points"] if math.isfinite(p["cstd"])]
    y_max = max(finite, default=1.0) * 1.1
    figures = make_figures(results, y_max, with_tables=True)
    figures_nominal = make_figures(results, y_max, show_nominal=True, with_best=True)
    # Result: the best point of the worst case (highest Vin, full load)
    worst = max((r for r in results if r["rload"] == min(x["rload"] for x in results)),
                key=lambda r: r["vin"])
    b = worst["best"]
    result = (f"L = {b['L'] * 1e6:g} µH, C = {cstd_text(b)} µF" if b and math.isfinite(b["cstd"])
              else "no standard (L, C) point found")
    vin_worst = f"{worst['vin']:g}"
    worst_point = (f"L = {b['L'] * 1e6:g} µH and C = {cstd_text(b)} µF" if b and math.isfinite(b["cstd"])
                   else "no standard (L, C) point (none found in the lists)")
    # Equations of the calculation tables, in the same style as the transient chapter
    vo_s, vin_s, fs_s, il_s = "V<sub>o</sub>", "V<sub>in</sub>", "f<sub>s</sub>", "Δi<sub>L</sub>"
    eq_d = f"D = {frac(vo_s, vin_s)}"
    eq_lmin = f"L<sub>min</sub> = {frac(f'{vo_s} (1 − D)', f'{R3_MAX:g} A · {fs_s}')}"
    eq_lcrit = f"L<sub>crit</sub> = {frac(f'(1 − D) · R', f'2 {fs_s}')}"
    eq_ripple = f"{il_s} = {frac(f'{vo_s} (1 − D)', f'L · {fs_s}')}"
    eq_cmin = f"C<sub>min</sub> = {frac(il_s, f'8 {fs_s} (ΔV<sub>o,max</sub> − {il_s} · ESR)')}"
    eq_m = f"M = {frac('D² R', f'2 L {fs_s}')}"
    eq_vdcm = f"V<sub>o,dcm</sub> = {frac(vin_s, '2')} · ( −M + {sqrt_of('M (M + 4)')} )"
    eq_iout = f"I<sub>out</sub> = {frac('V<sub>o,dcm</sub>', 'R')}"
    eq_ipk = f"I<sub>pk</sub> = {frac(f'({vin_s} − V<sub>o,dcm</sub>) · D', f'L · {fs_s}')}"
    eq_dv = (f"ΔV<sub>o</sub> = {frac(f'I<sub>out</sub> (1 − I<sub>out</sub> / I<sub>pk</sub>)²', f'C · {fs_s}')}"
             f" + I<sub>pk</sub> · ESR")
    sweep_l_plot = svg_sweep(sweep, "L", "L (µH)", "Minimum L against frequency", sweep_tip,
                             ref=(f"L_min × {NOMINAL_MARGIN:g}", "l_wanted"))
    sweep_c_plot = svg_sweep(sweep, "cstd", "C, standard (µF)", "Minimum C against frequency", sweep_tip)
    sweep_tbl = sweep_table(sweep)
    transient_html = transient_chapter(transient)
    footnote = (f"<p class='meta'>*{ASTERISK_NOTE}</p>"
                if any(r["asterisk"] for r in results) else "")

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>Minimum L and C report</title>
<style>
 body {{ font: 14px/1.5 "Segoe UI", Arial, sans-serif; color: #1a1a1a; background: #fff;
        max-width: 1120px; margin: 24px auto; padding: 0 16px; }}
 h1 {{ font-size: 22px; margin-bottom: 2px; }} h2 {{ font-size: 17px; margin-top: 28px; }}
 .meta {{ color: #555; }}
 h1.chapter {{ font-size: 20px; margin-top: 44px; padding-top: 14px; border-top: 2px solid #1a1a1a; }}
 table {{ border-collapse: collapse; font-variant-numeric: tabular-nums; }}
 th, td {{ border: 1px solid #ccc; padding: 4px 8px; text-align: right; white-space: nowrap; }}
 th {{ background: #f1f3f5; }} .left td, .left th {{ text-align: left; }}
 .pass {{ color: #0a6b2d; font-weight: 600; }} .fail {{ color: #b00020; font-weight: 600; }}
 .figs {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: flex-start; }}
 .cell {{ width: 350px; }}
 .result {{ font-size: 20px; font-weight: 700; margin: 8px 0; padding: 10px 14px;
          background: #eef4ff; border-left: 5px solid #1a56c4; }}
 .eqn {{ font: 18px/1.9 "Cambria Math", "STIX Two Math", Georgia, serif; }}
 .frac {{ display: inline-block; vertical-align: middle; text-align: center; }}
 .frac > span {{ display: block; padding: 0 4px; line-height: 1.35; }}
 .frac > span:first-child {{ border-bottom: 1px solid #1a1a1a; }}
 .sqrt .rad {{ border-top: 1px solid #1a1a1a; padding: 0 2px; }}
 .prose {{ max-width: 1040px; }}
 .left td.eqn {{ white-space: normal; font-size: 17px; line-height: 2.1; }}
 .eqn.center {{ text-align: center; max-width: 1040px; font-size: 22px; margin: 6px 0; }}
 .derivation {{ max-width: 1040px; }}
 .drow {{ display: grid; grid-template-columns: minmax(0, 1.5fr) minmax(0, 1fr); gap: 20px;
         align-items: center; border-top: 1px solid #e3e3e3; padding: 4px 0; }}
 .why {{ color: #555; font-size: 13px; }}
 .hl {{ background: #fff6e5; border-left: 5px solid #e67e22; padding: 8px 14px; margin: 12px 0; max-width: 1012px; }}
 .best {{ font-size: 12px; margin: 4px 0 0; }}
 .small {{ width: 100%; font-size: 11px; }}
 .small th, .small td {{ padding: 2px 4px; }} .small th {{ white-space: normal; }}
 .small td:last-child {{ white-space: normal; text-align: left; }}
 svg {{ max-width: 100%; height: auto; }} svg text {{ font-size: 11px; fill: #333; }}
 .ptitle {{ font-weight: 600; font-size: 12px; }}
 .grid {{ stroke: #e3e3e3; }} .axis {{ stroke: #666; }} .frame {{ fill: none; stroke: #666; }}
 .hit {{ fill: #000; fill-opacity: 0; }} .pt:hover .hit {{ fill-opacity: 0.14; }}
 #tip {{ position: absolute; display: none; z-index: 10; pointer-events: none; white-space: pre;
        background: #1a1a1a; color: #fff; padding: 6px 9px; border-radius: 4px; font-size: 12px; }}
</style></head><body>
<h1>E-bike 24 V → 18 V buck converter: minimum L and C</h1>
<div class="meta">generated {datetime.now():%Y-%m-%d %H:%M} by cmin_vs_L_basic.py · hand calculation, no simulation</div>

<h1 class="chapter">Steady State Analysis at {FS / 1e3:g} kHz</h1>

<h2>1. Calculation</h2>
<table class="left">
<tr><th>Switching frequency</th><td>{FS / 1e3:g} kHz</td></tr>
<tr><th>Duty cycle</th><td class="eqn">{eq_d} ,&nbsp; V<sub>o</sub> = {VO_REF:g} V</td></tr>
<tr><th>Minimum L (R3)</th><td class="eqn">{eq_lmin}</td></tr>
<tr><th>Standard values</th><td>First {N_VALUES} from the list at least {MARGIN:g} × L_min</td></tr>
<tr><th>Critical L</th><td class="eqn">{eq_lcrit} ,&nbsp; L ≥ L<sub>crit</sub> is CCM, L &lt; L<sub>crit</sub> is DCM</td></tr>
<tr><th>CCM</th><td class="eqn">{eq_ripple} ,&nbsp;&nbsp; {eq_cmin}</td></tr>
<tr><th>DCM</th><td class="eqn">{eq_vdcm} ,&nbsp; {eq_m} ,&nbsp;&nbsp; {eq_iout} ,&nbsp;&nbsp; {eq_ipk}<br>
{eq_dv} , solved for C = C<sub>min</sub> at ΔV<sub>o</sub> = ΔV<sub>o,max</sub></td></tr>
<tr><th>Standard C</th><td>C_min is rounded up to the next value in the standard capacitor list
 ({C_STANDARD_UF[0]:g} to {C_STANDARD_UF[-1]:g} µF); that value is plotted</td></tr>
<tr><th>Nominal limit</th><td>L_min × {NOMINAL_MARGIN:g} (second set of plots only)</td></tr>
<tr><th>DCM check</th><td>Vo,dcm within {R1_MIN:g} to {R1_MAX:g} V and Ipk ≤ {R3_MAX:g} A</td></tr>
<tr><th>Capacitor</th><td>R2: ΔVo ≤ {R2_MAX * 1e3:g} mV, ESR = {ESR * 1e3:g} mΩ</td></tr>
</table>

<h2>2. L_min, L_crit and the chosen standard values</h2>
<table>
<tr><th>Vin (V)</th><th>Rload (Ω)</th><th>D</th><th>L_min (µH)</th><th>{MARGIN:g} × L_min (µH)</th>
<th>Standard L chosen (µH)</th><th>L_crit (µH)</th></tr>
{lmin_rows}
</table>

<h2>3. Standard C against L, one plot per operating point</h2>
<p class="meta">Blue dot: CCM. Green dot: DCM, and Vo,dcm and the ripple are within limits.
Red cross: DCM, and Vo,dcm or the ripple is out of range. Dashed orange line: L_crit.
Plotted C is C_min rounded up to a standard value. Hover over a point to see its L, C_min and C. The table under each plot lists its chosen L values.</p>
<div class="figs">{figures}</div>
{footnote}

<h2>4. The same plots with the L_min + {(NOMINAL_MARGIN - 1) * 100:.0f} % line</h2>
<p class="meta">Same points and axes. Solid gray line: L_min + {(NOMINAL_MARGIN - 1) * 100:.0f} %
(L_min × {NOMINAL_MARGIN:g}). Gray area: L values below it, which a nominal design should not use.
The points there show whether the converter would still meet R1 and the ripple limit
if L came out low. Under each plot: the best point, the lowest standard L at or above
L_min + {(NOMINAL_MARGIN - 1) * 100:.0f} %, with its standard C.</p>
<div class="figs">{figures_nominal}</div>
{footnote}

<h2>5. Result</h2>
<p class="result">Minimum Steady State L and C point for {FS / 1e3:g} kHz: ({result})</p>
<p class="meta">Vin = {worst['vin']:g} V, Rload = {worst['rload']:g} Ω; lowest standard L at or above
L_min × {NOMINAL_MARGIN:g}, with C_min rounded up to a standard value.</p>

<h2>6. Conclusions</h2>
<p>Based on the steady state analysis above, it is clear that Vin = {vin_worst} V is the operating point that
requires the highest L value to maintain Requirements 1, 2, and 3. In this way, Vin = {vin_worst} V is our
"worst case" steady state operating point. The L and C_min values do not vary significantly between
Rload = {R_FULL:g} Ω and {R_LIGHT:g} Ω, because they are the same in CCM, and the L values that are in DCM fall below the
safety factor limit of L_min × {NOMINAL_MARGIN:g}. Thus, {vin_worst} V is the worst-case input voltage for limiting the
current and voltage ripple.</p>
<p>Under worst case conditions for f = {FS / 1e3:g} kHz, we see that we should use {worst_point}. We can extend this
understanding of {vin_worst} V as the "worst case" voltage to simplify the analysis when sweeping other frequencies. We will only analyze
the Vin = {vin_worst} V cases. All six operating points will be verified only at the end. The next section will
cover frequency sweeps in steady state, and plot the minimum required L and C across the frequency range of
{SWEEP_FREQS[0] / 1e3:g} kHz to {SWEEP_FREQS[-1] / 1e3:g} kHz.</p>

<h1 class="chapter">Frequency Sweep from {SWEEP_FREQS[0] / 1e3:g} kHz to {SWEEP_FREQS[-1] / 1e3:g} kHz</h1>

<h2>1. Calculation</h2>
<table class="left">
<tr><th>Operating point</th><td>Vin = {SWEEP_VIN:g} V, Rload = {SWEEP_RLOAD:g} Ω (worst case from the steady state analysis)</td></tr>
<tr><th>Frequencies</th><td>{", ".join(f"{f / 1e3:g}" for f in SWEEP_FREQS)} kHz</td></tr>
<tr><th>L</th><td class="eqn">Lowest standard L at or above L<sub>min</sub> × {NOMINAL_MARGIN:g} ,&nbsp; {eq_lmin}</td></tr>
<tr><th>C</th><td class="eqn">{eq_cmin} in CCM, rounded up to a standard value</td></tr>
</table>

<h2>2. Minimum (L, C) point against frequency</h2>
<p class="meta">Hover over a point to see its values. The dashed gray curve is L_min × {NOMINAL_MARGIN:g},
before it is rounded up to a standard value.</p>
<div class="figs">{sweep_l_plot}{sweep_c_plot}</div>

<h2>3. Values</h2>
{sweep_tbl}

<h2>4. Result</h2>
<p class="result">Cutting off frequencies below {SWEEP_CUTOFF / 1e3:g} kHz</p>

<h2>5. Conclusions</h2>
<p>Based on the frequency sweep, we can see the required inductance and capacitance values start to increase more rapidly once the
frequency falls below {SWEEP_CUTOFF / 1e3:g} kHz. We move forward with the rest of our analysis focusing on the region from {SWEEP_CUTOFF / 1e3:g} kHz to {SWEEP_FREQS[-1] / 1e3:g} kHz, where the L and C values change slowly. </p>

<p> In steady state, any of these sets of fs, L, C values would fulfill R1, R2, and R3.  However, to analyze further, we need to look at the transient behavior of the converter. This may allow us to differentiate between these solution sets of fs, L, and C. 
Design constraints for the transient response are described under R4 in the design requirements. </p>

{transient_html}

{TOOLTIP_SCRIPT}
</body></html>
"""


# ----------------------------------------------------------------------------
# 4. Main
# ----------------------------------------------------------------------------
def main():
    results = calculate()

    print(f"fs = {FS / 1e3:g} kHz, Vo = {VO_REF:g} V")
    print("  Vin  Rload      D  L_min uH  L_crit uH  mode  L (uH) -> C_min (uF) -> C std (uF)")
    for r in results:
        cells = ", ".join(
            f"{p['L'] * 1e6:g}{'' if p['mode'] == 'CCM' else '(DCM' + (' ok' if p['ok'] else ' FAIL') + ')'}"
            f" -> {p['cmin'] * 1e6:.2f} -> {cstd_text(p)}" for p in r["points"])
        print(f"{r['vin']:5.1f}  {r['rload']:5.1f}  {r['duty']:.3f}  {r['l_min'] * 1e6:8.1f}  "
              f"{r['l_crit'] * 1e6:9.1f}   {cells}")

    sweep = sweep_frequencies()
    print(f"Sweep at Vin = {SWEEP_VIN:g} V, Rload = {SWEEP_RLOAD:g} Ohm:")
    for r in sweep:
        print(f"  {r['fs'] / 1e3:5g} kHz  L = {r['L'] * 1e6 if r['L'] else float('nan'):g} uH"
              f"  C_min = {r['cmin'] * 1e6:.2f} uF -> C = {cstd_text(r)} uF")

    transient = transient_rows(sweep)
    print("Load step (R4): L at +20 %, C_R4 = L (dI / dV)^2, nominal C = next E12 >= C_R4 / 0.8:")
    for r in transient:
        print(f"  {r['fs'] / 1e3:5g} kHz  L = {r['L'] * 1e6:g} uH  C_R4 = {r['c_r4'] * 1e6:6.1f} uF  "
              f"C = {r['c_nom'] * 1e6:g} uF  dV = {r['simple']:.2f} V")

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(build_report(results, sweep, transient), encoding="utf-8")
    print(f"Report written to {REPORT_PATH}")


if __name__ == "__main__":
    main()
