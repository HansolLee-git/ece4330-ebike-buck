"""Steady-state sweep of buck_init.plecs through the PLECS RPC interface.

Runs the six operating points (3 battery voltages x 2 loads), checks R1 to R3
and writes an HTML report to reports/buck_report.html.

Before running: PLECS is open, RPC port 1080 is enabled, and the model has
Out1 = Vo and Out2 = iL at the top level. Uses the standard library only.
"""
import html
import math
import xmlrpc.client
from datetime import datetime
from pathlib import Path

MODEL_NAME = "buck_init"
REPO_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = REPO_DIR / "models" / f"{MODEL_NAME}.plecs"
REPORT_PATH = REPO_DIR / "reports" / "buck_report.html"

# Design values under test
FS = 100e3       # switching frequency [Hz]
L = 150e-6       # inductance [H]
C = 220e-6       # capacitance [F]
VO_TARGET = 18.0

# Operating points: D = Vo / Vin (ideal feedforward duty)
VIN_LIST = [21.0, 24.0, 29.4]                           # cutoff, nominal, full
LOADS = [("Full load", 9.0), ("Light load", 72.0)]      # 2.0 A, 0.25 A

# Requirement limits
R1_MIN, R1_MAX = 17.1, 18.9     # Vo average [V]
R2_MAX = 0.180                  # Vo ripple [V pk-pk]
R3_MAX = 0.6                    # iL ripple [A pk-pk]

# Simulation settings
TIME_SPAN = 0.04                # [s] long enough for the start-up ringing to decay
STEPS_PER_CYCLE = 50            # output points per switching period (Vo ripple is
                                # parabolic, so switching instants alone miss its peaks)
MEASURE_CYCLES = 20             # steady-state window at the end of the run
PLOT_CYCLES = 5
DCM_THRESHOLD = 1e-3            # [A] iL minimum below this counts as DCM


def simulate(plecs, vin, rload):
    """Run one operating point and return its steady-state metrics and waveforms."""
    duty = VO_TARGET / vin
    opts = {
        "ModelVars": {"Vin": vin, "Rload": rload, "D": duty, "fs": FS, "L": L, "C": C},
        "SolverOpts": {"TimeSpan": TIME_SPAN, "MaxStep": 1 / (FS * STEPS_PER_CYCLE)},
    }
    res = plecs.simulate(MODEL_NAME, opts)
    t, values = res["Time"], res["Values"]
    if len(values) < 2:
        raise RuntimeError("Model must have two top-level outports: Out1 = Vo, Out2 = iL.")

    start = next(i for i, ti in enumerate(t) if ti >= t[-1] - MEASURE_CYCLES / FS)
    tw, vo, il = t[start:], values[0][start:], values[1][start:]

    def average(y):
        area = sum(0.5 * (y[i] + y[i + 1]) * (tw[i + 1] - tw[i]) for i in range(len(tw) - 1))
        return area / (tw[-1] - tw[0])

    vo_avg, il_avg = average(vo), average(il)
    il_pp_calc = VO_TARGET * (1 - duty) / (L * FS)
    plot_start = next(i for i, ti in enumerate(tw) if ti >= tw[-1] - PLOT_CYCLES / FS)
    return {
        "vin": vin, "rload": rload, "duty": duty,
        "vo_avg": vo_avg, "vo_pp": max(vo) - min(vo),
        "il_avg": il_avg, "il_pp": max(il) - min(il), "il_min": min(il), "il_max": max(il),
        "il_pp_calc": il_pp_calc, "vo_pp_calc": il_pp_calc / (8 * C * FS),
        "pout": vo_avg ** 2 / rload,
        "mode": "DCM" if min(il) < DCM_THRESHOLD else "CCM",
        "r1": R1_MIN <= vo_avg <= R1_MAX,
        "r2": max(vo) - min(vo) <= R2_MAX,
        "r3": max(il) - min(il) <= R3_MAX,
        "wave_t": [(ti - tw[plot_start]) * 1e6 for ti in tw[plot_start:]],     # [us]
        "wave_il": il[plot_start:],
        "wave_vo_ac": [(v - vo_avg) * 1e3 for v in vo[plot_start:]],          # [mV]
    }


# ---------------------------------------------------------------- report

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


def svg_plot(x, y, ylabel, color, width=520, height=200):
    """Single-series line plot as an inline SVG string."""
    ml, mr, mt, mb = 62, 12, 10, 36
    pw, ph = width - ml - mr, height - mt - mb
    pad = 0.08 * ((max(y) - min(y)) or 1.0)
    y0, y1 = min(y) - pad, max(y) + pad
    x0, x1 = x[0], x[-1]

    def px(v):
        return ml + (v - x0) / (x1 - x0) * pw

    def py(v):
        return mt + (y1 - v) / (y1 - y0) * ph

    out = [f'<svg viewBox="0 0 {width} {height}" width="{width}" role="img" '
           f'aria-label="{html.escape(ylabel)} versus time">']
    for tick in nice_ticks(y0, y1, 4):
        out.append(f'<line x1="{ml}" x2="{ml + pw}" y1="{py(tick):.1f}" y2="{py(tick):.1f}" class="grid"/>')
        out.append(f'<text x="{ml - 6}" y="{py(tick) + 4:.1f}" text-anchor="end">{tick:g}</text>')
    for tick in nice_ticks(x0, x1, 5):
        out.append(f'<line x1="{px(tick):.1f}" x2="{px(tick):.1f}" y1="{mt + ph}" y2="{mt + ph + 4}" class="axis"/>')
        out.append(f'<text x="{px(tick):.1f}" y="{mt + ph + 17}" text-anchor="middle">{tick:g}</text>')
    out.append(f'<rect x="{ml}" y="{mt}" width="{pw}" height="{ph}" class="frame"/>')
    points = " ".join(f"{px(a):.1f},{py(b):.1f}" for a, b in zip(x, y))
    out.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.6"/>')
    out.append(f'<text x="{ml + pw / 2}" y="{height - 4}" text-anchor="middle">Time (µs)</text>')
    out.append(f'<text transform="translate(13 {mt + ph / 2}) rotate(-90)" text-anchor="middle">'
               f'{html.escape(ylabel)}</text>')
    out.append("</svg>")
    return "".join(out)


def badge(ok):
    return f'<span class="{"pass" if ok else "fail"}">{"PASS" if ok else "FAIL"}</span>'


def build_report(results):
    rows = []
    for n, r in enumerate(results, 1):
        load = next(name for name, rl in LOADS if rl == r["rload"])
        rows.append(
            f"<tr><td>{n}</td><td>{r['vin']:g}</td><td>{load} ({r['rload']:g} Ω)</td>"
            f"<td>{r['duty']:.3f}</td>"
            f"<td>{r['vo_avg']:.3f}</td><td>{badge(r['r1'])}</td>"
            f"<td>{r['vo_pp'] * 1e3:.2f}</td><td>{r['vo_pp_calc'] * 1e3:.2f}</td><td>{badge(r['r2'])}</td>"
            f"<td>{r['il_avg']:.3f}</td><td>{r['il_pp']:.3f}</td><td>{r['il_pp_calc']:.3f}</td>"
            f"<td>{badge(r['r3'])}</td>"
            f"<td>{r['il_min']:.3f}</td><td>{r['il_max']:.3f}</td><td>{r['mode']}</td>"
            f"<td>{r['pout']:.2f}</td></tr>"
        )

    worst_vo = max(results, key=lambda r: abs(r["vo_avg"] - VO_TARGET))
    worst_vpp = max(results, key=lambda r: r["vo_pp"])
    worst_ipp = max(results, key=lambda r: r["il_pp"])
    low_imin = min(results, key=lambda r: r["il_min"])
    all_pass = all(r["r1"] and r["r2"] and r["r3"] for r in results)

    def point(r):
        return f"Vin = {r['vin']:g} V, {r['rload']:g} Ω"

    findings = [
        f"R1 to R3 {'pass' if all_pass else 'do not all pass'} at the six operating points.",
        f"Largest output error: {worst_vo['vo_avg'] - VO_TARGET:+.3f} V ({point(worst_vo)}); "
        f"limit ±0.9 V.",
        f"Largest output ripple: {worst_vpp['vo_pp'] * 1e3:.2f} mV pk-pk ({point(worst_vpp)}); "
        f"limit 180 mV. The capacitor is ideal (no ESR), so a real part will show more.",
        f"Largest inductor ripple: {worst_ipp['il_pp']:.3f} A pk-pk ({point(worst_ipp)}); limit 0.6 A.",
        f"Lowest inductor current: {low_imin['il_min']:.3f} A ({point(low_imin)}), so light load is "
        f"{'in DCM at one point or more' if any(r['mode'] == 'DCM' for r in results) else 'in CCM at all three input voltages'}.",
    ]

    figures = []
    nominal = next(r for r in results if r["vin"] == 24.0 and r["rload"] == 9.0)
    for r in (nominal, low_imin):       # nominal full load, and the point closest to DCM
        figures.append(
            f"<h3>{point(r)}, D = {r['duty']:.3f} ({r['mode']})</h3><div class='figs'>"
            + svg_plot(r["wave_t"], r["wave_il"], "Inductor current (A)", "#1f5fbf")
            + svg_plot(r["wave_t"], r["wave_vo_ac"], "Vo − average (mV)", "#c2410c")
            + "</div>"
        )

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<title>Buck converter steady-state report</title>
<style>
 body {{ font: 14px/1.5 "Segoe UI", Arial, sans-serif; color: #1a1a1a; background: #fff;
        max-width: 1120px; margin: 24px auto; padding: 0 16px; }}
 h1 {{ font-size: 22px; margin-bottom: 2px; }} h2 {{ font-size: 17px; margin-top: 28px; }}
 h3 {{ font-size: 14px; margin: 16px 0 4px; }}
 .meta {{ color: #555; }}
 .scroll {{ overflow-x: auto; }}
 table {{ border-collapse: collapse; font-variant-numeric: tabular-nums; }}
 th, td {{ border: 1px solid #ccc; padding: 4px 8px; text-align: right; white-space: nowrap; }}
 th {{ background: #f1f3f5; }} td:nth-child(3), .left td, .left th {{ text-align: left; }}
 .pass {{ color: #0a6b2d; font-weight: 600; }} .fail {{ color: #b00020; font-weight: 600; }}
 .figs {{ display: flex; flex-wrap: wrap; gap: 8px; }}
 svg {{ max-width: 100%; height: auto; }} svg text {{ font-size: 11px; fill: #333; }}
 .grid {{ stroke: #e3e3e3; }} .axis {{ stroke: #666; }} .frame {{ fill: none; stroke: #666; }}
</style></head><body>
<h1>E-bike 24 V → 18 V buck converter: steady-state simulation report</h1>
<div class="meta">Model {MODEL_NAME}.plecs · generated {datetime.now():%Y-%m-%d %H:%M} by run_buck_test.py</div>

<h2>1. Summary</h2>
<ul>{''.join(f'<li>{f}</li>' for f in findings)}</ul>

<h2>2. Test conditions</h2>
<table class="left">
<tr><th>Power stage</th><td>L = {L * 1e6:g} µH, C = {C * 1e6:g} µF, fs = {FS / 1e3:g} kHz</td></tr>
<tr><th>Source</th><td>DC source with 50 mΩ in series; Vin = {', '.join(f'{v:g}' for v in VIN_LIST)} V</td></tr>
<tr><th>Load</th><td>Resistor: 9 Ω (2.0 A) and 72 Ω (0.25 A)</td></tr>
<tr><th>Duty cycle</th><td>D = 18 / Vin from a fixed Pulse Generator</td></tr>
<tr><th>Devices</th><td>Ideal switch, ideal diode (Vf = 0, Ron = 0), ideal L and C (no DCR, no ESR)</td></tr>
<tr><th>Simulation</th><td>{TIME_SPAN * 1e3:g} ms run, started at Vo = 18 V and iL = 18 / Rload;
 maximum step = 1/{STEPS_PER_CYCLE} of a switching period</td></tr>
<tr><th>Measurement</th><td>Last {MEASURE_CYCLES} switching periods: time-weighted average and peak-to-peak</td></tr>
<tr><th>Hand calculation</th><td>ΔiL = Vo (1 − D) / (L fs); ΔVo = ΔiL / (8 C fs)</td></tr>
</table>

<h2>3. Results at the six operating points</h2>
<div class="scroll"><table>
<tr><th rowspan="2">#</th><th rowspan="2">Vin (V)</th><th rowspan="2">Load</th><th rowspan="2">D</th>
<th colspan="2">Vo average (V)</th><th colspan="3">Vo ripple (mV pk-pk)</th>
<th rowspan="2">iL avg (A)</th><th colspan="3">iL ripple (A pk-pk)</th>
<th rowspan="2">iL min (A)</th><th rowspan="2">iL peak (A)</th><th rowspan="2">Mode</th><th rowspan="2">Pout (W)</th></tr>
<tr><th>Sim</th><th>R1</th><th>Sim</th><th>Calc</th><th>R2</th><th>Sim</th><th>Calc</th><th>R3</th></tr>
{''.join(rows)}
</table></div>
<p class="meta">Limits: R1 17.1 to 18.9 V · R2 ≤ 180 mV · R3 ≤ 0.6 A.</p>

<h2>4. Steady-state waveforms (last {PLOT_CYCLES} switching periods)</h2>
{''.join(figures)}

<h2>5. Not covered by this model yet</h2>
<table class="left">
<tr><th>R4 load step</th><td>Needs a switched load (0.25 ↔ 2.0 A) and a transient run at Vin = 24 V.</td></tr>
<tr><th>R5 efficiency</th><td>Needs real-part losses: MOSFET Rds(on) and switching loss, diode Vf, inductor DCR and core loss, capacitor ESR.</td></tr>
<tr><th>R6 thermal</th><td>Needs PLECS thermal descriptions and a heat-sink network at 50 °C ambient.</td></tr>
<tr><th>R7, R8</th><td>Need selected catalog parts; the iL peak column above feeds the Isat check.</td></tr>
<tr><th>S1 control</th><td>The model uses a fixed Pulse Generator; the requirement is a duty signal against a carrier with Vin feedforward.</td></tr>
</table>
</body></html>
"""


def main():
    plecs = xmlrpc.client.ServerProxy("http://localhost:1080/RPC2").plecs
    plecs.load(str(MODEL_PATH))

    results = []
    print(" #   Vin   Rload      D   Vo avg  Vo pp(mV)  iL avg  iL pp  iL min  mode  R1/R2/R3")
    for _, rload in LOADS:
        for vin in VIN_LIST:
            r = simulate(plecs, vin, rload)
            results.append(r)
            checks = "/".join("PASS" if r[k] else "FAIL" for k in ("r1", "r2", "r3"))
            print(f"{len(results):2d}  {vin:4.1f}  {rload:5.1f}  {r['duty']:.3f}  {r['vo_avg']:7.3f}  "
                  f"{r['vo_pp'] * 1e3:9.2f}  {r['il_avg']:6.3f}  {r['il_pp']:5.3f}  "
                  f"{r['il_min']:6.3f}  {r['mode']}   {checks}")

    REPORT_PATH.parent.mkdir(exist_ok=True)
    REPORT_PATH.write_text(build_report(results), encoding="utf-8")
    print(f"Report written to {REPORT_PATH}")


if __name__ == "__main__":
    try:
        main()
    except ConnectionRefusedError:
        print("Cannot reach PLECS: start PLECS and enable the RPC interface on port 1080.")
    except xmlrpc.client.Fault as err:
        print("PLECS reported an error:", err.faultString)
