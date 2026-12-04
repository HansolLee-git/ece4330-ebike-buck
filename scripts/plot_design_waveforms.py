"""Waveforms and plots for chosen designs (e.g. the main picks).

Re-simulates each design in DESIGNS with the same settings as
run_candidate_sweep.py and saves, in a NEW folder:

    data/runs/<date>_<RUN_LABEL>_<AUTHOR>/
        <design>_steady_full.csv     last STEADY_CYCLES periods, full resolution (t, Vo, iL)
        <design>_steady_light.csv    same at light load
        <design>_transient.csv       load step, one row per switching period:
                                     average, min and max of Vo and iL
        <design>_steady_full.svg     Vo and iL ripple, Vin = 29.4 V, 9 Ohm
        <design>_steady_light.svg    same at 72 Ohm
        <design>_transient.svg       Vo and iL through the 24 V load step, R4 band
        meta.json

<design> is e.g. "200k_82u_150u". SVG files open in any browser and can be
inserted into PowerPoint or Word (Insert > Pictures).

Before running: PLECS is open and the RPC interface is enabled on port 1080.
Uses the standard library only.
"""
import csv
import json
import math
import time
import xmlrpc.client
from datetime import datetime

import run_candidate_sweep as sweep

# ----------------------------------------------------------------------------
# 1. Settings
# ----------------------------------------------------------------------------
RUN_LABEL = "waveforms-main-picks"
AUTHOR = ""                     # your initials; empty = from `git config user.name`

# (fs [Hz], L [H], C [F]) to simulate. Main picks from docs/design_candidates.md.
DESIGNS = [
    (200e3, 82e-6, 150e-6),
    (500e3, 33e-6, 56e-6),
]

STEADY_CYCLES = 5               # switching periods shown in the steady plots
R4_MIN, R4_MAX = 16.2, 19.8     # [V]

# Plot colours (fixed light theme, so the files look the same everywhere)
INK, MUTED, GRID = "#0b0b0b", "#6b6a66", "#e1e0d9"
BLUE, ORANGE, RED = "#2a78d6", "#eb6834", "#d03b3b"


# ----------------------------------------------------------------------------
# 2. Data helpers
# ----------------------------------------------------------------------------
def design_name(fs, L, C):
    return f"{fs / 1e3:g}k_{L * 1e6:g}u_{C * 1e6:g}u"


def last_cycles(t, Vo, iL, fs, n):
    t0 = t[-1] - n / fs
    rows = [(ti - t0, v, i) for ti, v, i in zip(t, Vo, iL) if ti >= t0]
    return rows                                  # time starts at 0


def per_period(t, Vo, iL, fs):
    """One row per switching period: (t_mid, Vo avg/min/max, iL avg/min/max)."""
    T = 1 / fs
    rows, bucket, k = [], [], 0
    for ti, v, i in zip(t, Vo, iL):
        if ti >= (k + 1) * T and bucket:
            rows.append(summarize_bucket(bucket, (k + 0.5) * T))
            bucket, k = [], int(ti // T)
        bucket.append((v, i))
    if bucket:
        rows.append(summarize_bucket(bucket, (k + 0.5) * T))
    return rows


def summarize_bucket(bucket, t_mid):
    vs = [b[0] for b in bucket]
    is_ = [b[1] for b in bucket]
    return (t_mid, sum(vs) / len(vs), min(vs), max(vs), sum(is_) / len(is_), min(is_), max(is_))


def write_csv(path, header, rows):
    with open(path, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows([[f"{v:.6g}" for v in row] for row in rows])


# ----------------------------------------------------------------------------
# 3. SVG plotting (stacked panels sharing the x axis)
# ----------------------------------------------------------------------------
W, PANEL_H, LEFT, RIGHT, TOP, GAP, BOTTOM = 860, 230, 78, 24, 52, 34, 52


def nice_step(span, target=5):
    raw = span / target
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if m * mag >= raw:
            return m * mag
    return 10 * mag


def ticks(lo, hi):
    step = nice_step(hi - lo)
    first = math.ceil(lo / step - 1e-9) * step
    values = []
    v = first
    while v <= hi + step * 1e-9:
        values.append(v)
        v += step
    decimals = max(0, -math.floor(math.log10(step) + 1e-9))
    return values, decimals


def fmt(v, decimals):
    return f"{v:.{decimals}f}"


def svg_plot(path, title, subtitle, x_label, x_range, panels, markers=()):
    """panels: [{"y_label", "series": [...], "limits": [(y, text)], "include": [y]}].

    series item: {"kind": "line", "x", "y", "color", "name"}
              or {"kind": "band", "x", "lo", "hi", "color", "name"}.
    markers: [(x, text)] vertical dashed lines across all panels.
    """
    height = TOP + len(panels) * PANEL_H + (len(panels) - 1) * GAP + BOTTOM
    x0, x1 = x_range
    plot_w = W - LEFT - RIGHT
    px = lambda x: LEFT + (x - x0) / (x1 - x0) * plot_w
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{height}" '
           f'viewBox="0 0 {W} {height}" font-family="Segoe UI, Arial, sans-serif">',
           f'<rect width="{W}" height="{height}" fill="#ffffff"/>',
           f'<text x="{LEFT}" y="22" font-size="15" font-weight="600" fill="{INK}">{title}</text>',
           f'<text x="{LEFT}" y="40" font-size="12" fill="{MUTED}">{subtitle}</text>']

    x_ticks, x_dec = ticks(x0, x1)
    for n, panel in enumerate(panels):
        top = TOP + n * (PANEL_H + GAP)
        bottom = top + PANEL_H
        values = list(panel.get("include", []))
        for s in panel["series"]:
            values += s["y"] if s["kind"] == "line" else s["lo"] + s["hi"]
        values += [y for y, _ in panel.get("limits", [])]
        lo, hi = min(values), max(values)
        pad = (hi - lo) * 0.08 or abs(hi) * 0.01 or 1
        lo, hi = lo - pad, hi + pad
        py = lambda y, lo=lo, hi=hi, top=top: top + (hi - y) / (hi - lo) * PANEL_H

        y_ticks, y_dec = ticks(lo, hi)
        for y in y_ticks:
            out.append(f'<line x1="{LEFT}" x2="{W - RIGHT}" y1="{py(y):.1f}" y2="{py(y):.1f}" stroke="{GRID}"/>')
            out.append(f'<text x="{LEFT - 6}" y="{py(y) + 4:.1f}" font-size="11" fill="{MUTED}" '
                       f'text-anchor="end">{fmt(y, y_dec)}</text>')
        for x in x_ticks:
            out.append(f'<line x1="{px(x):.1f}" x2="{px(x):.1f}" y1="{top}" y2="{bottom}" stroke="{GRID}"/>')
        out.append(f'<rect x="{LEFT}" y="{top}" width="{plot_w}" height="{PANEL_H}" fill="none" stroke="{MUTED}"/>')
        out.append(f'<text transform="translate(16,{(top + bottom) / 2}) rotate(-90)" font-size="12" '
                   f'fill="{INK}" text-anchor="middle">{panel["y_label"]}</text>')

        for s in panel["series"]:
            if s["kind"] == "band":
                pts = [f"{px(x):.1f},{py(y):.1f}" for x, y in zip(s["x"], s["hi"])]
                pts += [f"{px(x):.1f},{py(y):.1f}" for x, y in zip(reversed(s["x"]), reversed(s["lo"]))]
                out.append(f'<polygon points="{" ".join(pts)}" fill="{s["color"]}" fill-opacity="0.22" stroke="none"/>')
            else:
                pts = " ".join(f"{px(x):.1f},{py(y):.1f}" for x, y in zip(s["x"], s["y"]))
                out.append(f'<polyline points="{pts}" fill="none" stroke="{s["color"]}" stroke-width="1.6" '
                           f'stroke-linejoin="round"/>')
        for y, text in panel.get("limits", []):
            out.append(f'<line x1="{LEFT}" x2="{W - RIGHT}" y1="{py(y):.1f}" y2="{py(y):.1f}" '
                       f'stroke="{RED}" stroke-dasharray="6 4"/>')
            out.append(f'<text x="{W - RIGHT - 4}" y="{py(y) - 4:.1f}" font-size="11" fill="{RED}" '
                       f'text-anchor="end">{text}</text>')
        for x, text in markers:
            out.append(f'<line x1="{px(x):.1f}" x2="{px(x):.1f}" y1="{top}" y2="{bottom}" '
                       f'stroke="{MUTED}" stroke-dasharray="3 3"/>')
            if n == 0:
                out.append(f'<text x="{px(x) + 4:.1f}" y="{top + 14}" font-size="11" fill="{MUTED}">{text}</text>')
        legend_x = LEFT + 8
        for s in panel["series"]:
            if s.get("name"):
                out.append(f'<rect x="{legend_x}" y="{bottom - 18}" width="12" height="4" fill="{s["color"]}"/>')
                out.append(f'<text x="{legend_x + 16}" y="{bottom - 12}" font-size="11" fill="{INK}">{s["name"]}</text>')
                legend_x += 20 + 7 * len(s["name"])

    last_bottom = TOP + len(panels) * PANEL_H + (len(panels) - 1) * GAP
    for x in x_ticks:
        out.append(f'<text x="{px(x):.1f}" y="{last_bottom + 16}" font-size="11" fill="{MUTED}" '
                   f'text-anchor="middle">{fmt(x, x_dec)}</text>')
    out.append(f'<text x="{LEFT + plot_w / 2}" y="{last_bottom + 38}" font-size="12" fill="{INK}" '
               f'text-anchor="middle">{x_label}</text>')
    out.append("</svg>")
    path.write_text("\n".join(out), encoding="utf-8")


# ----------------------------------------------------------------------------
# 4. One design
# ----------------------------------------------------------------------------
def run_design(plecs, run_dir, fs, L, C):
    name = design_name(fs, L, C)
    label = f"fs = {fs / 1e3:g} kHz, L = {L * 1e6:g} µH, C = {C * 1e6:g} µF"
    stats = {}

    for load, (Vin, Rload) in zip(("full", "light"), sweep.STEADY_POINTS):
        t, Vo, iL = sweep.simulate(plecs, fs, L, C, Vin, Rload, sweep.STEADY_TIME_SPAN)
        rows = last_cycles(t, Vo, iL, fs, STEADY_CYCLES)
        write_csv(run_dir / f"{name}_steady_{load}.csv", ["t_s", "Vo_V", "iL_A"], rows)
        ts = [r[0] * 1e6 for r in rows]
        vo = [r[1] for r in rows]
        il = [r[2] for r in rows]
        stats[load] = {"Vo_pp_mV": (max(vo) - min(vo)) * 1e3, "iL_pp_A": max(il) - min(il),
                       "Vo_min_V": min(vo), "Vo_max_V": max(vo), "iL_min_A": min(il), "iL_max_A": max(il)}
        load_text = f"{'full' if load == 'full' else 'light'} load, Rload = {Rload:g} Ω"
        svg_plot(run_dir / f"{name}_steady_{load}.svg",
                 f"Steady state, {load_text}", f"{label}, Vin = {Vin:g} V · "
                 f"ΔVo = {stats[load]['Vo_pp_mV']:.2f} mV pk-pk, ΔiL = {stats[load]['iL_pp_A']:.3f} A pk-pk",
                 "Time (µs), last switching periods of the run", (0, ts[-1]),
                 [{"y_label": "Vo (V)", "series": [{"kind": "line", "x": ts, "y": vo, "color": BLUE}]},
                  {"y_label": "iL (A)", "series": [{"kind": "line", "x": ts, "y": il, "color": ORANGE}],
                   "include": [0]}])
        print(f"  steady {load:5s}: dVo = {stats[load]['Vo_pp_mV']:.2f} mV, diL = {stats[load]['iL_pp_A']:.3f} A")

    t, Vo, iL = sweep.simulate(plecs, fs, L, C, sweep.TRANSIENT_VIN, sweep.R_LIGHT,
                               sweep.TRANSIENT_TIME_SPAN, sweep.T_ON, sweep.T_OFF)
    rows = per_period(t, Vo, iL, fs)
    write_csv(run_dir / f"{name}_transient.csv",
              ["t_s", "Vo_avg_V", "Vo_min_V", "Vo_max_V", "iL_avg_A", "iL_min_A", "iL_max_A"], rows)
    after = [r for r in rows if r[0] >= sweep.T_ON]
    stats["transient"] = {"Vo_min_V": min(r[2] for r in after), "Vo_max_V": max(r[3] for r in after),
                          "iL_peak_A": max(r[6] for r in after)}
    # Thin the rows for drawing (keeps the min/max envelope), ~1500 points per curve.
    step = max(1, len(rows) // 1500)
    groups = [rows[i:i + step] for i in range(0, len(rows), step)]
    tm = [g[len(g) // 2][0] * 1e3 for g in groups]
    s = stats["transient"]
    svg_plot(run_dir / f"{name}_transient.svg",
             f"Load step 0.25 → 2.0 → 0.25 A (R4)",
             f"{label}, Vin = {sweep.TRANSIENT_VIN:g} V · Vo {s['Vo_min_V']:.2f} to {s['Vo_max_V']:.2f} V, "
             f"iL peak {s['iL_peak_A']:.2f} A · band: min-max per switching period, line: period average",
             "Time (ms)", (0, sweep.TRANSIENT_TIME_SPAN * 1e3),
             [{"y_label": "Vo (V)", "limits": [(R4_MIN, f"R4 min {R4_MIN} V"), (R4_MAX, f"R4 max {R4_MAX} V")],
               "series": [{"kind": "band", "x": tm, "lo": [min(r[2] for r in g) for g in groups],
                           "hi": [max(r[3] for r in g) for g in groups], "color": BLUE},
                          {"kind": "line", "x": tm, "y": [sum(r[1] for r in g) / len(g) for g in groups],
                           "color": BLUE}]},
              {"y_label": "iL (A)", "include": [0],
               "series": [{"kind": "band", "x": tm, "lo": [min(r[5] for r in g) for g in groups],
                           "hi": [max(r[6] for r in g) for g in groups], "color": ORANGE},
                          {"kind": "line", "x": tm, "y": [sum(r[4] for r in g) / len(g) for g in groups],
                           "color": ORANGE}]}],
             markers=[(sweep.T_ON * 1e3, "2.0 A on"), (sweep.T_OFF * 1e3, "0.25 A")])
    print(f"  transient   : Vo {s['Vo_min_V']:.2f} to {s['Vo_max_V']:.2f} V, iL peak {s['iL_peak_A']:.2f} A")
    return name, stats


# ----------------------------------------------------------------------------
# 5. Main
# ----------------------------------------------------------------------------
def main():
    sweep.RUN_LABEL, sweep.AUTHOR, sweep.QUICK_TEST = RUN_LABEL, AUTHOR, False
    plecs = xmlrpc.client.ServerProxy("http://localhost:1080/RPC2").plecs
    plecs.load(str(sweep.MODEL_PATH))
    run_dir = sweep.new_run_dir()
    print(f"Saving to {run_dir.relative_to(sweep.REPO_DIR)}")

    start = time.time()
    results = {}
    for fs, L, C in DESIGNS:
        print(design_name(fs, L, C))
        name, stats = run_design(plecs, run_dir, fs, L, C)
        results[name] = stats

    meta = {
        "run_id": run_dir.name,
        "author": sweep.author_initials(),
        "started": f"{datetime.now():%Y-%m-%dT%H:%M:%S}",
        "duration_s": round(time.time() - start),
        "model": f"archive/models/{sweep.MODEL_NAME}.plecs",
        "script": "scripts/plot_design_waveforms.py",
        "git_commit": sweep.git_output("rev-parse", "--short", "HEAD"),
        "designs": [{"fs": fs, "L": L, "C": C} for fs, L, C in DESIGNS],
        "steady": {"operating_points": [list(p) for p in sweep.STEADY_POINTS],
                   "TimeSpan": sweep.STEADY_TIME_SPAN, "cycles_saved": STEADY_CYCLES},
        "transient": {"Vin": sweep.TRANSIENT_VIN, "t_on": sweep.T_ON, "t_off": sweep.T_OFF,
                      "TimeSpan": sweep.TRANSIENT_TIME_SPAN},
        "results": results,
    }
    (run_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"Done in {meta['duration_s']} s. Files in {run_dir.relative_to(sweep.REPO_DIR)}")


if __name__ == "__main__":
    try:
        main()
    except ConnectionRefusedError:
        print("Cannot reach PLECS: start PLECS and enable the RPC interface on port 1080.")
    except xmlrpc.client.Fault as err:
        print("PLECS reported an error:", err.faultString)
