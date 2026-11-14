"""Parametric study of buck_param.plecs (step 2 of 2: judge and report).

Reads data/runs/<run_id>/results.csv written by run_param_study.py, checks R1
to R3 for every (fs, L, C) combination, picks the minimum L and C at each
switching frequency and writes reports/<run_id>/param_study_report.html.

Usage:
    python scripts/summarize_param_study.py                 # the newest run
    python scripts/summarize_param_study.py <run_id>        # a specific run

This script does not need PLECS. It assumes the CSV file holds one battery
voltage and the two loads (9 and 72 Ohm). Uses the standard library only.
"""
import csv
import html
import math
import sys
from datetime import datetime
from pathlib import Path

# ----------------------------------------------------------------------------
# 1. Settings
# ----------------------------------------------------------------------------
REPO_DIR = Path(__file__).resolve().parent.parent
RUNS_DIR = REPO_DIR / "data" / "runs"
REPORTS_DIR = REPO_DIR / "reports"
REPORT_NAME = "param_study_report.html"

VO_REF = 18.0                       # output voltage target [V]
RLOAD_FULL, RLOAD_LIGHT = 9.0, 72.0     # [Ohm]

# Requirement limits
R1_MIN, R1_MAX = 17.1, 18.9         # Vo average [V]
R2_MAX = 0.180                      # Vo ripple [V pk-pk]
R3_MAX = 0.6                        # iL ripple [A pk-pk]

DCM_THRESHOLD = 1e-3                # [A] iL minimum below this counts as DCM
GAP_LIMIT = 5.0                     # [%] calculated-vs-simulated gap that gets flagged

# One line colour per switching frequency (defined in the CSS of the report).
SERIES_COLORS = ["var(--series-1)", "var(--series-2)", "var(--series-3)"]


# ----------------------------------------------------------------------------
# 2. Read the CSV file
# ----------------------------------------------------------------------------
def pick_run_dir():
    """The run named on the command line, or the newest run folder."""
    if len(sys.argv) > 1:
        run_dir = RUNS_DIR / Path(sys.argv[1]).name     # accepts "<run_id>" or "data/runs/<run_id>/"
        if not (run_dir / "results.csv").exists():
            sys.exit(f"No results.csv in {run_dir}. Check the run_id (folder name in data/runs/).")
        return run_dir
    runs = [d for d in RUNS_DIR.iterdir() if (d / "results.csv").exists()] if RUNS_DIR.exists() else []
    if not runs:
        sys.exit("No runs found in data/runs/. Run scripts/run_param_study.py first.")
    return max(runs, key=lambda d: (d / "results.csv").stat().st_mtime)


def read_cells(csv_path):
    """Return {(fs, L, C): {"full": row, "light": row}} with numeric rows."""
    cells = {}
    with open(csv_path, newline="") as csv_file:
        for text_row in csv.DictReader(csv_file):
            row = {name: float(value) for name, value in text_row.items()}
            key = (row["fs_Hz"], row["L_H"], row["C_F"])
            load = "full" if row["Rload_ohm"] == RLOAD_FULL else "light"
            cells.setdefault(key, {})[load] = row
    return cells


# ----------------------------------------------------------------------------
# 3. Judge the results
# ----------------------------------------------------------------------------
def judge(cell):
    """Check R1 to R3 for one (fs, L, C) combination."""
    full, light = cell["full"], cell["light"]
    r1 = R1_MIN <= full["Vo_avg_V"] <= R1_MAX and R1_MIN <= light["Vo_avg_V"] <= R1_MAX
    r2 = full["Vo_pp_V"] <= R2_MAX and light["Vo_pp_V"] <= R2_MAX
    r3 = full["iL_pp_A"] <= R3_MAX
    return {
        "R1": r1, "R2": r2, "R3": r3,
        "passed": r1 and r2 and r3,
        "ccm": light["iL_min_A"] >= DCM_THRESHOLD,     # CCM at light load
    }


def find_design_point(cells, fs, L_values, C_values, need_ccm):
    """Smallest L, then smallest C at that L, that passes R1 to R3.

    With need_ccm = True the light-load point must also stay in CCM.
    Returns (L, C), or None when nothing in the grid qualifies.
    """
    for L in L_values:              # both lists are sorted from small to large
        for C in C_values:
            verdict = judge(cells[(fs, L, C)])
            if verdict["passed"] and (verdict["ccm"] or not need_ccm):
                return (L, C)
    return None


def hand_calc(fs, L, C, Vin):
    """Ideal CCM ripple formulas: returns (iL ripple [A], Vo ripple [V])."""
    D = VO_REF / Vin
    iL_pp = VO_REF * (1 - D) / (L * fs)
    Vo_pp = iL_pp / (8 * C * fs)
    return iL_pp, Vo_pp


def gap_percent(simulated, calculated):
    return (simulated - calculated) / calculated * 100


# ----------------------------------------------------------------------------
# 4. Report tables
# ----------------------------------------------------------------------------
def summary_table(cells, design_points):
    """One row per design point: the main result of the study."""
    rows = []
    for fs, kind, point in design_points:
        if point is None:
            rows.append(f"<tr><td>{fs / 1e3:g}</td><td class='l'>{kind}</td>"
                        f"<td colspan='8' class='l'>not found in the swept range</td></tr>")
            continue
        L, C = point
        full, light = cells[(fs, L, C)]["full"], cells[(fs, L, C)]["light"]
        mode = "CCM" if light["iL_min_A"] >= DCM_THRESHOLD else "DCM"
        rows.append(
            f"<tr><td>{fs / 1e3:g}</td><td class='l'>{kind}</td>"
            f"<td>{L * 1e6:g}</td><td>{C * 1e6:g}</td>"
            f"<td>{full['iL_pp_A']:.3f}</td><td>{full['iL_max_A']:.3f}</td>"
            f"<td class='l'>{mode}</td><td>{light['Vo_avg_V']:.3f}</td>"
            f"<td>{full['Vo_avg_V']:.3f}</td>"
            f"<td>{max(full['Vo_pp_V'], light['Vo_pp_V']) * 1e3:.1f}</td></tr>")
    return (
        "<div class='scroll'><table>"
        "<tr><th>fs (kHz)</th><th>Design point</th><th>L (µH)</th><th>C (µF)</th>"
        "<th>iL ripple, full load (A)</th><th>iL peak, full load (A)</th>"
        "<th>Light-load mode</th><th>Vo, light load (V)</th><th>Vo, full load (V)</th>"
        "<th>Vo ripple, worse load (mV)</th></tr>"
        + "".join(rows) + "</table></div>")


def pass_fail_map(cells, fs, L_values, C_values, design_points):
    """L-by-C grid for one frequency: a tick, or the requirements that fail."""
    # Tags for the cells that were picked as design points at this frequency.
    tags = {}
    for point_fs, kind, point in design_points:
        if point_fs == fs and point is not None:
            tags.setdefault(point, []).append(kind)

    header = "".join(f"<th>{C * 1e6:g}</th>" for C in C_values)
    body = []
    for L in L_values:
        line = f"<tr><th>{L * 1e6:g}</th>"
        for C in C_values:
            verdict = judge(cells[(fs, L, C)])
            if verdict["passed"]:
                text = "<span class='ok'>✓</span>" + ("" if verdict["ccm"] else " DCM")
            else:
                failed = " ".join(r for r in ("R1", "R2", "R3") if not verdict[r])
                text = f"<span class='bad'>✕</span> {failed}"
            if (L, C) in tags:
                line += f"<td class='l pick'>{text}<br><b>{' + '.join(tags[(L, C)])}</b></td>"
            else:
                line += f"<td class='l'>{text}</td>"
        body.append(line + "</tr>")
    return (
        f"<h3>fs = {fs / 1e3:g} kHz</h3><div class='scroll'><table>"
        f"<tr><th>L (µH) \\ C (µF)</th>{header}</tr>" + "".join(body) + "</table></div>")


def comparison_table(cells, design_points):
    """Hand calculation against simulation at the design points (full load)."""
    def gap_cell(gap):
        flag = " class='flag'" if abs(gap) > GAP_LIMIT else ""
        return f"<td{flag}>{gap:+.1f}{' ⚠' if flag else ''}</td>"

    rows = []
    for fs, kind, point in design_points:
        if point is None:
            continue
        L, C = point
        full = cells[(fs, L, C)]["full"]
        iL_pp_calc, Vo_pp_calc = hand_calc(fs, L, C, full["Vin_V"])
        rows.append(
            f"<tr><td>{fs / 1e3:g}</td><td class='l'>{kind}</td>"
            f"<td>{L * 1e6:g}</td><td>{C * 1e6:g}</td>"
            f"<td>{iL_pp_calc:.3f}</td><td>{full['iL_pp_A']:.3f}</td>"
            + gap_cell(gap_percent(full["iL_pp_A"], iL_pp_calc))
            + f"<td>{Vo_pp_calc * 1e3:.2f}</td><td>{full['Vo_pp_V'] * 1e3:.2f}</td>"
            + gap_cell(gap_percent(full["Vo_pp_V"], Vo_pp_calc)) + "</tr>")
    return (
        "<div class='scroll'><table>"
        "<tr><th rowspan='2'>fs (kHz)</th><th rowspan='2'>Design point</th>"
        "<th rowspan='2'>L (µH)</th><th rowspan='2'>C (µF)</th>"
        "<th colspan='3'>iL ripple (A pk-pk)</th><th colspan='3'>Vo ripple (mV pk-pk)</th></tr>"
        "<tr><th>Calc</th><th>Sim</th><th>Gap (%)</th><th>Calc</th><th>Sim</th><th>Gap (%)</th></tr>"
        + "".join(rows) + "</table></div>")


# ----------------------------------------------------------------------------
# 5. Report figures (inline SVG, logarithmic x axis)
# ----------------------------------------------------------------------------
def log_ticks(low, high):
    """Tick values 1, 2, 5 x 10^n inside [low, high] (decades only for wide ranges)."""
    steps = (1, 2, 5) if math.log10(high / low) < 2 else (1,)
    ticks = []
    for exponent in range(math.floor(math.log10(low)), math.ceil(math.log10(high)) + 1):
        for step in steps:
            value = step * 10.0 ** exponent
            if low <= value <= high:
                ticks.append(value)
    return ticks


def linear_ticks(low, high, count=5):
    """About `count` round tick values inside [low, high]."""
    raw = (high - low) / count
    magnitude = 10 ** math.floor(math.log10(raw))
    step = next(m * magnitude for m in (1, 2, 5, 10) if m * magnitude >= raw)
    ticks = []
    value = math.ceil(low / step) * step
    while value <= high:
        ticks.append(round(value, 10))
        value += step
    return ticks


def svg_chart(series, x_title, x_unit, y_title, y_unit, y_log, limit, limit_text, label_side):
    """Line chart with a legend.

    series: list of {"name", "label", "color", "sim": [(x, y)], "calc": [(x, y)]}.
    Dots are the simulated points. The line follows "calc" (hand calculation)
    when it is given, otherwise it joins the simulated points.
    limit is drawn as a dashed horizontal line. label_side ("left" or "right")
    is the end of each line where its short label is written.
    """
    width, height = 560, 300
    left, right, top, bottom = 58, 14, 14, 42
    plot_w, plot_h = width - left - right, height - top - bottom
    # Free space inside the plot, on the side where the line labels go.
    pad_left, pad_right = (60, 14) if label_side == "left" else (14, 60)

    all_x = [x for s in series for x, _ in s["sim"]]
    all_y = [y for s in series for key in ("sim", "calc") for _, y in s.get(key, [])] + [limit]
    x_low, x_high = min(all_x), max(all_x)
    if y_log:
        y_low, y_high = min(all_y) / 1.3, max(all_y) * 1.3
    else:
        margin = 0.08 * (max(all_y) - min(all_y))
        y_low, y_high = min(all_y) - margin, max(all_y) + margin

    def px(x):
        share = math.log10(x / x_low) / math.log10(x_high / x_low)
        return left + pad_left + share * (plot_w - pad_left - pad_right)

    def py(y):
        if y_log:
            share = math.log10(y / y_low) / math.log10(y_high / y_low)
        else:
            share = (y - y_low) / (y_high - y_low)
        return top + plot_h - share * plot_h

    out = [f'<svg viewBox="0 0 {width} {height}" width="{width}" role="img" '
           f'aria-label="{html.escape(y_title)} versus {html.escape(x_title)}">']

    # Horizontal grid lines with y tick labels, and x tick labels at the data values.
    for tick in (log_ticks(y_low, y_high) if y_log else linear_ticks(y_low, y_high)):
        out.append(f'<line x1="{left}" x2="{left + plot_w}" y1="{py(tick):.1f}" '
                   f'y2="{py(tick):.1f}" class="grid"/>')
        out.append(f'<text x="{left - 6}" y="{py(tick) + 4:.1f}" text-anchor="end">{tick:g}</text>')
    for x in sorted(set(all_x)):
        out.append(f'<text x="{px(x):.1f}" y="{top + plot_h + 16}" text-anchor="middle">{x:g}</text>')
    out.append(f'<line x1="{left}" x2="{left + plot_w}" y1="{top + plot_h}" '
               f'y2="{top + plot_h}" class="axis"/>')
    out.append(f'<text x="{left + plot_w / 2}" y="{height - 6}" text-anchor="middle" '
               f'class="title">{html.escape(x_title)}</text>')
    out.append(f'<text transform="translate(13 {top + plot_h / 2}) rotate(-90)" '
               f'text-anchor="middle" class="title">{html.escape(y_title)}</text>')

    # Requirement limit, labelled at the right end (the lines are below it there).
    out.append(f'<line x1="{left}" x2="{left + plot_w}" y1="{py(limit):.1f}" '
               f'y2="{py(limit):.1f}" class="limit"/>')
    out.append(f'<text x="{left + plot_w - 6}" y="{py(limit) - 5:.1f}" text-anchor="end" '
               f'class="strong">{html.escape(limit_text)}</text>')

    # Lines first, then dots and labels on top.
    for s in series:
        line_points = s.get("calc") or s["sim"]
        points = " ".join(f"{px(x):.1f},{py(y):.1f}" for x, y in line_points)
        out.append(f'<polyline points="{points}" class="line" stroke="{s["color"]}"/>')
    for s in series:
        for x, y in s["sim"]:
            out.append(f'<circle cx="{px(x):.1f}" cy="{py(y):.1f}" r="4" class="dot" '
                       f'fill="{s["color"]}"><title>{html.escape(s["name"])}, {x:g} {x_unit}: '
                       f'{y:.3g} {y_unit}</title></circle>')
        x, y = s["sim"][0] if label_side == "left" else s["sim"][-1]
        shift, anchor = (-9, "end") if label_side == "left" else (9, "start")
        out.append(f'<text x="{px(x) + shift:.1f}" y="{py(y) + 4:.1f}" text-anchor="{anchor}" '
                   f'class="strong">{html.escape(s["label"])}</text>')
    out.append("</svg>")

    legend = "".join(f'<span><i style="background:{s["color"]}"></i>{html.escape(s["name"])}</span>'
                     for s in series)
    return f'<div class="chart"><div class="legend">{legend}</div>{"".join(out)}</div>'


def build_figures(cells, fs_values, L_values, C_values, design_points):
    """The three figures of the report, as one HTML string."""
    C_ref = C_values[-1]            # largest C: iL ripple and Vo average barely depend on C
    Vin = next(iter(cells.values()))["full"]["Vin_V"]

    # Figure 1: iL ripple against L at full load.
    ripple_series = []
    for n, fs in enumerate(fs_values):
        ripple_series.append({
            "name": f"{fs / 1e3:g} kHz", "label": f"{fs / 1e3:g} kHz", "color": SERIES_COLORS[n],
            "sim": [(L * 1e6, cells[(fs, L, C_ref)]["full"]["iL_pp_A"]) for L in L_values],
            "calc": [(L * 1e6, hand_calc(fs, L, C_ref, Vin)[0]) for L in L_values],
        })
    figure_1 = svg_chart(ripple_series, "Inductance L (µH)", "µH", "iL ripple (A pk-pk)", "A",
                         True, R3_MAX, f"R3 limit {R3_MAX:g} A", "right")

    # Figure 2: average Vo against L at light load (rises when the converter enters DCM).
    vo_series = []
    for n, fs in enumerate(fs_values):
        vo_series.append({
            "name": f"{fs / 1e3:g} kHz", "label": f"{fs / 1e3:g} kHz", "color": SERIES_COLORS[n],
            "sim": [(L * 1e6, cells[(fs, L, C_ref)]["light"]["Vo_avg_V"]) for L in L_values],
        })
    figure_2 = svg_chart(vo_series, "Inductance L (µH)", "µH", "Vo average, light load (V)", "V",
                         False, R1_MAX, f"R1 limit {R1_MAX:g} V", "left")

    # Figure 3: Vo ripple against C at full load, at the minimum L of each frequency.
    dvo_series = []
    for n, fs in enumerate(fs_values):
        point = next(p for f, kind, p in design_points if f == fs and kind == "Minimum L")
        if point is None:
            continue
        L = point[0]
        dvo_series.append({
            "name": f"{fs / 1e3:g} kHz, L = {L * 1e6:g} µH", "label": f"{fs / 1e3:g} kHz",
            "color": SERIES_COLORS[n],
            "sim": [(C * 1e6, cells[(fs, L, C)]["full"]["Vo_pp_V"] * 1e3) for C in C_values],
            "calc": [(C * 1e6, hand_calc(fs, L, C, Vin)[1] * 1e3) for C in C_values],
        })
    figure_3 = svg_chart(dvo_series, "Capacitance C (µF)", "µF", "Vo ripple (mV pk-pk)", "mV",
                         True, R2_MAX * 1e3, f"R2 limit {R2_MAX * 1e3:g} mV", "right")

    return (
        f"<h3>Figure 1. Inductor current ripple against L (full load, C = {C_ref * 1e6:g} µF)</h3>"
        "<p class='meta'>Dots: simulation. Lines: hand calculation.</p>" + figure_1
        + f"<h3>Figure 2. Average output voltage against L (light load, C = {C_ref * 1e6:g} µF)</h3>"
        "<p class='meta'>Dots: simulation. Vo rises above 18 V where the converter is in DCM.</p>"
        + figure_2
        + "<h3>Figure 3. Output voltage ripple against C (full load, minimum L of each frequency)</h3>"
        "<p class='meta'>Dots: simulation. Lines: hand calculation.</p>" + figure_3)


# ----------------------------------------------------------------------------
# 6. Assemble the report
# ----------------------------------------------------------------------------
CSS = """
 :root { --page: #f9f9f7; --surface: #fcfcfb; --ink: #0b0b0b; --ink-2: #52514e;
         --muted: #898781; --grid: #e1e0d9; --axis: #c3c2b7; --head: #f0efec;
         --series-1: #2a78d6; --series-2: #eb6834; --series-3: #1baf7a;
         --good: #0ca30c; --critical: #d03b3b; --warning: #fab219; }
 @media (prefers-color-scheme: dark) {
   :root { --page: #0d0d0d; --surface: #1a1a19; --ink: #f0efec; --ink-2: #c3c2b7;
           --grid: #2c2c2a; --axis: #383835; --head: #2c2c2a;
           --series-1: #3987e5; --series-2: #d95926; --series-3: #199e70; } }
 body { font: 14px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; color: var(--ink);
        background: var(--page); max-width: 1120px; margin: 24px auto; padding: 0 16px; }
 h1 { font-size: 22px; margin-bottom: 2px; } h2 { font-size: 17px; margin-top: 30px; }
 h3 { font-size: 14px; margin: 18px 0 4px; }
 .meta { color: var(--ink-2); margin: 2px 0 6px; }
 .scroll { overflow-x: auto; }
 table { border-collapse: collapse; font-variant-numeric: tabular-nums; background: var(--surface); }
 th, td { border: 1px solid var(--grid); padding: 4px 8px; text-align: right; white-space: nowrap; }
 th { background: var(--head); font-weight: 600; } td.l { text-align: left; }
 .ok { color: var(--good); font-weight: 700; } .bad { color: var(--critical); font-weight: 700; }
 td.pick { outline: 2px solid var(--ink); outline-offset: -2px; }
 td.flag { box-shadow: inset 3px 0 0 var(--warning); }
 .chart { background: var(--surface); border: 1px solid var(--grid); border-radius: 6px;
          padding: 10px 12px; display: inline-block; max-width: 100%; box-sizing: border-box; }
 .legend { display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 12px; color: var(--ink-2); }
 .legend i { display: inline-block; width: 14px; height: 3px; border-radius: 2px;
             margin-right: 6px; vertical-align: middle; }
 svg { max-width: 100%; height: auto; display: block; }
 svg text { font-size: 11px; fill: var(--muted); font-variant-numeric: tabular-nums; }
 svg text.title { fill: var(--ink-2); } svg text.strong { fill: var(--ink); }
 .grid { stroke: var(--grid); } .axis { stroke: var(--axis); }
 .limit { stroke: var(--ink-2); stroke-dasharray: 5 4; }
 .line { fill: none; stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; }
 .dot { stroke: var(--surface); stroke-width: 2; }
"""


def build_report(cells, fs_values, L_values, C_values, design_points, run_id):
    Vin = next(iter(cells.values()))["full"]["Vin_V"]
    maps = "".join(pass_fail_map(cells, fs, L_values, C_values, design_points) for fs in fs_values)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Buck converter L and C study</title>
<style>{CSS}</style></head><body>
<h1>Buck converter: minimum L and C at {', '.join(f'{fs / 1e3:g}' for fs in fs_values)} kHz</h1>
<div class="meta">Data run {html.escape(run_id)} ({len(cells) * 2} simulations of buck_param.plecs) ·
 generated {datetime.now():%Y-%m-%d %H:%M} by summarize_param_study.py</div>

<h2>1. Design points</h2>
<p class="meta">Minimum L: the smallest L, then the smallest C at that L, that passes R1 to R3.
 CCM L: the same search with the light-load point also required to stay in CCM.</p>
{summary_table(cells, design_points)}

<h2>2. Pass and fail over the L and C grid</h2>
<p class="meta"><span class="ok">✓</span> passes R1 to R3 (DCM: light load is in discontinuous
 conduction). <span class="bad">✕</span> fails the requirements listed. Outlined cells are the
 design points of section 1.</p>
{maps}

<h2>3. Figures</h2>
{build_figures(cells, fs_values, L_values, C_values, design_points)}

<h2>4. Hand calculation against simulation</h2>
<p class="meta">Full load, at the design points. ΔiL = Vo (1 − D) / (L fs); ΔVo = ΔiL / (8 C fs).
 Gaps above {GAP_LIMIT:g}% are marked ⚠ and need an explanation.</p>
{comparison_table(cells, design_points)}

<h2>5. Conditions and limits of this study</h2>
<table>
<tr><th>Operating points</th><td class="l">Vin = {Vin:g} V (worst case for both ripples), full load
 {RLOAD_FULL:g} Ω and light load {RLOAD_LIGHT:g} Ω</td></tr>
<tr><th>Model</th><td class="l">Ideal switch, diode, L and C; 50 mΩ source resistance;
 duty cycle = 18 / Vin from a Pulse Generator</td></tr>
<tr><th>Checks</th><td class="l">R1: {R1_MIN:g} to {R1_MAX:g} V at both loads · R2: at most
 {R2_MAX * 1e3:g} mV at both loads · R3: at most {R3_MAX:g} A at full load</td></tr>
<tr><th>Not covered</th><td class="l">R4 load step and capacitor ESR, which are expected to set the
 real C; inductor tolerance and saturation, which call for margin above the minimum L</td></tr>
<tr><th>Known inaccuracy</th><td class="l">At light load with large L and C the start-up ringing has
 not fully decayed, so the Vo ripple there reads a few mV to about 25 mV too high</td></tr>
</table>
</body></html>
"""


# ----------------------------------------------------------------------------
# 7. Main
# ----------------------------------------------------------------------------
def main():
    run_dir = pick_run_dir()
    print(f"Run: {run_dir.name}")
    cells = read_cells(run_dir / "results.csv")
    fs_values = sorted({fs for fs, L, C in cells})
    L_values = sorted({L for fs, L, C in cells})
    C_values = sorted({C for fs, L, C in cells})

    # Two design points per frequency: (fs, name, (L, C) or None).
    design_points = []
    for fs in fs_values:
        design_points.append((fs, "Minimum L", find_design_point(cells, fs, L_values, C_values, False)))
        design_points.append((fs, "CCM L", find_design_point(cells, fs, L_values, C_values, True)))

    print("fs (kHz)  design point  L (uH)  C (uF)  diL (A)  iL peak (A)  light load  Vo light (V)")
    for fs, kind, point in design_points:
        if point is None:
            print(f"{fs / 1e3:8g}  {kind:12s}  not found in the swept range")
            continue
        L, C = point
        full, light = cells[(fs, L, C)]["full"], cells[(fs, L, C)]["light"]
        mode = "CCM" if light["iL_min_A"] >= DCM_THRESHOLD else "DCM"
        print(f"{fs / 1e3:8g}  {kind:12s}  {L * 1e6:6g}  {C * 1e6:6g}  {full['iL_pp_A']:7.3f}  "
              f"{full['iL_max_A']:11.3f}  {mode:10s}  {light['Vo_avg_V']:12.3f}")

    report_path = REPORTS_DIR / run_dir.name / REPORT_NAME
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        build_report(cells, fs_values, L_values, C_values, design_points, run_dir.name),
        encoding="utf-8")
    print(f"Report written to {report_path.relative_to(REPO_DIR)}")


if __name__ == "__main__":
    main()
