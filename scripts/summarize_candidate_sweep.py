"""Judge a candidate sweep (R1 to R4) and show which designs are reasonable.

Reads data/runs/<run_id>/results.csv (steady) and transient.csv (load step),
written by run_candidate_sweep.py. Either file may be missing; then those
requirements are shown as "-" (not checked).

For each fs it prints an L-by-C grid: "ok" when every checked requirement
passes, otherwise the ones that fail. "*" marks light-load DCM. Then it lists
the passing designs with their margins, and writes every design to
reports/<run_id>/candidate_summary.csv.

Usage:
    python scripts/summarize_candidate_sweep.py                 # the newest run
    python scripts/summarize_candidate_sweep.py <run_id>        # a specific run

Does not need PLECS. Uses the standard library only.
"""
import csv
import sys
from pathlib import Path

# ----------------------------------------------------------------------------
# 1. Settings
# ----------------------------------------------------------------------------
REPO_DIR = Path(__file__).resolve().parent.parent
RUNS_DIR = REPO_DIR / "data" / "runs"
REPORTS_DIR = REPO_DIR / "reports"

RLOAD_FULL = 9.0                    # [Ohm]; any other Rload is light load
R1_MIN, R1_MAX = 17.1, 18.9         # Vo average [V]
R2_MAX = 0.180                      # Vo ripple [V pk-pk]
R3_MAX = 0.6                        # iL ripple at full load [A pk-pk]
R4_MIN, R4_MAX = 16.2, 19.8         # Vo during the load step [V]
DCM_THRESHOLD = 1e-3                # [A] iL minimum below this counts as DCM

SUMMARY_COLUMNS = ["fs_Hz", "L_H", "C_F", "R1", "R2", "R3", "R4", "all_pass", "light_mode",
                   "Vo_full_V", "Vo_light_V", "Vo_pp_max_V", "iL_pp_full_A",
                   "Vo_step_min_V", "Vo_step_max_V", "iL_peak_A",
                   "R2_margin_V", "R3_margin_A", "R4_margin_V", "settled_before_step"]


# ----------------------------------------------------------------------------
# 2. Read the data
# ----------------------------------------------------------------------------
def pick_run_dir():
    def has_data(d):
        return (d / "results.csv").exists() or (d / "transient.csv").exists()

    if len(sys.argv) > 1:
        run_dir = RUNS_DIR / Path(sys.argv[1]).name
        if not has_data(run_dir):
            sys.exit(f"No results.csv or transient.csv in {run_dir}.")
        return run_dir
    runs = [d for d in RUNS_DIR.iterdir() if has_data(d)] if RUNS_DIR.exists() else []
    if not runs:
        sys.exit("No runs found in data/runs/. Run scripts/run_candidate_sweep.py first.")
    return max(runs, key=lambda d: (d / "meta.json").stat().st_mtime
               if (d / "meta.json").exists() else 0)


def read_rows(path):
    if not path.exists():
        return []
    with open(path, newline="") as f:
        return [{k: float(v) for k, v in row.items()} for row in csv.DictReader(f)]


def collect(run_dir):
    """{(fs, L, C): {"full": row, "light": row, "step": row}} (keys may be missing)."""
    designs = {}
    for row in read_rows(run_dir / "results.csv"):
        load = "full" if row["Rload_ohm"] == RLOAD_FULL else "light"
        designs.setdefault((row["fs_Hz"], row["L_H"], row["C_F"]), {})[load] = row
    for row in read_rows(run_dir / "transient.csv"):
        designs.setdefault((row["fs_Hz"], row["L_H"], row["C_F"]), {})["step"] = row
    return designs


# ----------------------------------------------------------------------------
# 3. Judge one design
# ----------------------------------------------------------------------------
def judge(fs, L, C, d):
    """One summary row. Requirement values: True, False or None (not checked)."""
    s = {"fs_Hz": fs, "L_H": L, "C_F": C}
    full, light, step = d.get("full"), d.get("light"), d.get("step")

    if full and light:
        vo_pp = max(full["Vo_pp_V"], light["Vo_pp_V"])
        s.update({
            "R1": all(R1_MIN <= r["Vo_avg_V"] <= R1_MAX for r in (full, light)),
            "R2": vo_pp <= R2_MAX,
            "R3": full["iL_pp_A"] <= R3_MAX,
            "light_mode": "CCM" if light["iL_min_A"] >= DCM_THRESHOLD else "DCM",
            "Vo_full_V": full["Vo_avg_V"], "Vo_light_V": light["Vo_avg_V"],
            "Vo_pp_max_V": vo_pp, "iL_pp_full_A": full["iL_pp_A"],
            "R2_margin_V": R2_MAX - vo_pp, "R3_margin_A": R3_MAX - full["iL_pp_A"],
        })
    else:
        s.update({"R1": None, "R2": None, "R3": None})

    if step:
        s.update({
            "R4": R4_MIN <= step["Vo_min_V"] and step["Vo_max_V"] <= R4_MAX,
            "Vo_step_min_V": step["Vo_min_V"], "Vo_step_max_V": step["Vo_max_V"],
            "R4_margin_V": min(step["Vo_min_V"] - R4_MIN, R4_MAX - step["Vo_max_V"]),
            # Start-up ringing must have decayed before the step, or R4 is not trustworthy.
            "settled_before_step": step["Vo_pre_pp_V"] <= R2_MAX,
        })
    else:
        s["R4"] = None

    peaks = [x for x in (full and full["iL_max_A"], step and step["iL_peak_A"]) if x]
    s["iL_peak_A"] = max(peaks) if peaks else None
    checked = [s[r] for r in ("R1", "R2", "R3", "R4") if s[r] is not None]
    s["all_pass"] = bool(checked) and all(checked)
    return s


# ----------------------------------------------------------------------------
# 4. Print
# ----------------------------------------------------------------------------
def cell_text(s):
    failed = [r for r in ("R1", "R2", "R3", "R4") if s[r] is False]
    text = " ".join(failed) if failed else "ok"
    if s.get("light_mode") == "DCM":
        text += "*"
    if s.get("settled_before_step") is False:
        text += "?"
    return text


def print_grid(fs, summaries):
    L_values = sorted({s["L_H"] for s in summaries})
    C_values = sorted({s["C_F"] for s in summaries})
    by_key = {(s["L_H"], s["C_F"]): s for s in summaries}
    width = 13
    print(f"\nfs = {fs / 1e3:g} kHz   (rows: L in uH, columns: C in uF)")
    print("  L \\ C" + "".join(f"{C * 1e6:>{width}g}" for C in C_values))
    for L in L_values:
        cells = [cell_text(by_key[(L, C)]) if (L, C) in by_key else "" for C in C_values]
        print(f"{L * 1e6:>7g}" + "".join(f"{c:>{width}s}" for c in cells))


def fmt(value, scale=1.0, digits=2):
    return "-" if value is None else f"{value * scale:.{digits}f}"


def print_passing(fs, summaries):
    passing = [s for s in summaries if s["all_pass"]]
    print(f"\n  Passing designs at {fs / 1e3:g} kHz: {len(passing)} of {len(summaries)}"
          + ("" if passing else "  (none)"))
    if not passing:
        return
    print(f"  {'L uH':>5s} {'C uF':>5s} {'light':>5s} {'Vo light':>8s} {'dVo mV':>7s} "
          f"{'diL A':>6s} {'step min':>8s} {'step max':>8s} {'R4 margin':>9s} {'iL pk A':>7s}")
    for s in sorted(passing, key=lambda s: (s["L_H"], s["C_F"])):
        print(f"  {s['L_H'] * 1e6:5g} {s['C_F'] * 1e6:5g} {s.get('light_mode', '-'):>5s} "
              f"{fmt(s.get('Vo_light_V'), 1, 3):>8s} {fmt(s.get('Vo_pp_max_V'), 1e3, 1):>7s} "
              f"{fmt(s.get('iL_pp_full_A'), 1, 3):>6s} {fmt(s.get('Vo_step_min_V')):>8s} "
              f"{fmt(s.get('Vo_step_max_V')):>8s} {fmt(s.get('R4_margin_V')):>9s} "
              f"{fmt(s.get('iL_peak_A')):>7s}")


# ----------------------------------------------------------------------------
# 5. Main
# ----------------------------------------------------------------------------
def main():
    run_dir = pick_run_dir()
    designs = collect(run_dir)
    summaries = [judge(fs, L, C, d) for (fs, L, C), d in sorted(designs.items())]
    print(f"Run: {run_dir.name}")
    print(f"R1 Vo {R1_MIN}-{R1_MAX} V | R2 dVo <= {R2_MAX * 1e3:g} mV | "
          f"R3 diL <= {R3_MAX} A | R4 Vo {R4_MIN}-{R4_MAX} V during the step")
    print("ok = all checked requirements pass, Rn = fails Rn, * = light-load DCM, "
          "? = not settled before the step (R4 unreliable)")

    for fs in sorted({s["fs_Hz"] for s in summaries}):
        group = [s for s in summaries if s["fs_Hz"] == fs]
        print_grid(fs, group)
        print_passing(fs, group)

    out = REPORTS_DIR / run_dir.name / "candidate_summary.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=SUMMARY_COLUMNS, restval="")
        writer.writeheader()
        for s in summaries:
            writer.writerow({k: s.get(k, "") for k in SUMMARY_COLUMNS})
    print(f"\nSummary written to {out.relative_to(REPO_DIR)}")


if __name__ == "__main__":
    main()
