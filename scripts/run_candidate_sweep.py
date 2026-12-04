"""Candidate sweep: steady state and load step for chosen switching frequencies.

Reads the L and C candidates of each frequency from config/sweep_candidates.toml
(a 5 x 5 grid per fs) and runs two kinds of simulation for every (fs, L, C):

  steady     Vin = 29.4 V at full load (9 Ohm) and light load (72 Ohm).
             Worst case for R1 (light-load DCM), R2 and R3. Same columns as
             run_param_study.py, so the data can be compared directly.
  transient  Vin = 24 V, load 0.25 -> 2.0 A at T_ON and back to 0.25 A at T_OFF
             (R4). Records the Vo extremes and the inductor current peak.

Both use archive/models/buck_load_step_param.plecs. With its default t_on and t_off the
step never happens, so the steady runs behave exactly like buck_param.plecs.

Output, in a NEW folder (never overwritten):
    data/runs/<date>_<RUN_LABEL>_<AUTHOR>/
        results.csv     steady runs, one row per simulation
        transient.csv   load-step runs, one row per simulation
        meta.json       the settings of this sweep

Next step: python scripts/summarize_candidate_sweep.py <run folder name>

Before running: PLECS is open and the RPC interface is enabled on port 1080.
Needs Python 3.11 or newer (tomllib). Uses the standard library only.
"""
import csv
import json
import subprocess
import time
import tomllib
import xmlrpc.client
from datetime import datetime
from pathlib import Path

# ----------------------------------------------------------------------------
# 1. Settings
# ----------------------------------------------------------------------------
RUN_LABEL = "fs200k-500k-candidates"   # short, lowercase, hyphens, no spaces
AUTHOR = ""                            # your initials; empty = from `git config user.name`

# Sections of config/sweep_candidates.toml to run.
FS_SECTIONS = ["fs_200kHz", "fs_500kHz"]

# What to run. Both write into the same run folder.
RUN_STEADY = True
RUN_TRANSIENT = True

# True = run only the nominal (middle) L and C of each fs: a quick check that
# everything works and how long one run takes, before the full 5 x 5 grid.
QUICK_TEST = False

MODEL_NAME = "buck_load_step_param"
REPO_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = REPO_DIR / "archive" / "models" / f"{MODEL_NAME}.plecs"
CANDIDATES_PATH = REPO_DIR / "config" / "sweep_candidates.toml"
RUNS_DIR = REPO_DIR / "data" / "runs"

RS = 50e-3          # battery + wiring resistance [Ohm]
VO_REF = 18.0       # output voltage target [V]
R_FULL, R_LIGHT = 9.0, 72.0                         # 2.0 A and 0.25 A at 18 V [Ohm]
RSTEP = R_LIGHT * R_FULL / (R_LIGHT - R_FULL)       # 72 || Rstep = 9 Ohm

# Steady state: (Vin, Rload) points simulated for each (fs, L, C).
STEADY_POINTS = [(29.4, R_FULL), (29.4, R_LIGHT)]
STEADY_TIME_SPAN = 0.02     # [s]
MEASURE_CYCLES = 20         # switching periods measured at the end of the run

# Load step (R4): starts at light load, so the start-up ringing must decay
# before T_ON. Vo_pre_pp_V in transient.csv shows whether it did.
TRANSIENT_VIN = 24.0        # [V]
T_ON = 10e-3                # S2 closes: 0.25 -> 2.0 A [s]
T_OFF = 20e-3               # S2 opens:  2.0 -> 0.25 A [s]
TRANSIENT_TIME_SPAN = 30e-3 # [s]
# Window before T_ON for Vo_pre_*: longer than one LC ringing period
# (1 / f0 is ~0.4 to 0.7 ms for the candidates), so leftover ringing shows up.
PRE_WINDOW = 2e-3           # [s]

STEPS_PER_CYCLE = 50        # solver points per switching period

STEADY_COLUMNS = ["fs_Hz", "L_H", "C_F", "Vin_V", "Rload_ohm",
                  "Vo_avg_V", "Vo_pp_V", "iL_avg_A", "iL_pp_A", "iL_min_A", "iL_max_A"]
TRANSIENT_COLUMNS = ["fs_Hz", "L_H", "C_F", "Vin_V",
                     "Vo_pre_avg_V", "Vo_pre_pp_V",      # PRE_WINDOW before T_ON (settled?)
                     "Vo_full_avg_V",                    # last cycles before T_OFF (full load)
                     "Vo_min_V", "Vo_max_V",             # from T_ON to the end (R4)
                     "iL_peak_A"]                        # from T_ON to the end (R7 input)


# ----------------------------------------------------------------------------
# 2. Candidates
# ----------------------------------------------------------------------------
def load_candidates():
    """Return [(fs, [L in H], [C in F]), ...] for FS_SECTIONS."""
    with open(CANDIDATES_PATH, "rb") as f:
        config = tomllib.load(f)
    grids = []
    for name in FS_SECTIONS:
        section = config[name]
        L_values = [round(v * 1e-6, 12) for v in section["L_uH"]]    # round: 1e-4, not 9.99e-5
        C_values = [round(v * 1e-6, 12) for v in section["C_uF"]]
        if QUICK_TEST:
            L_values = [L_values[len(L_values) // 2]]
            C_values = [C_values[len(C_values) // 2]]
        grids.append((float(section["fs_Hz"]), L_values, C_values))
    return grids


# ----------------------------------------------------------------------------
# 3. Measurement helpers
# ----------------------------------------------------------------------------
def time_average(t, y):
    """Average of y over time (trapezoidal rule, valid for uneven time steps)."""
    area = 0.0
    for i in range(len(t) - 1):
        area += 0.5 * (y[i] + y[i + 1]) * (t[i + 1] - t[i])
    return area / (t[-1] - t[0])


def window(t, y, t0, t1):
    """(times, values) with t0 <= t < t1."""
    pairs = [(ti, yi) for ti, yi in zip(t, y) if t0 <= ti < t1]
    return [p[0] for p in pairs], [p[1] for p in pairs]


def simulate(plecs, fs, L, C, Vin, Rload, time_span, t_on=1e3, t_off=2e3):
    """Run the model once and return (t, Vo, iL)."""
    options = {
        "ModelVars": {"Vin": Vin, "Rload": Rload, "fs": fs, "L": L, "C": C,
                      "Rs": RS, "Vo_ref": VO_REF,
                      "Rstep": RSTEP, "t_on": t_on, "t_off": t_off},
        "SolverOpts": {"TimeSpan": time_span, "MaxStep": 1 / (fs * STEPS_PER_CYCLE)},
    }
    result = plecs.simulate(MODEL_NAME, options)
    # Out_Vo is port 1 (Values[0]), Out_iL is port 2 (Values[1]).
    return result["Time"], result["Values"][0], result["Values"][1]


# ----------------------------------------------------------------------------
# 4. One steady run and one load-step run
# ----------------------------------------------------------------------------
def steady_one(plecs, fs, L, C, Vin, Rload):
    t, Vo, iL = simulate(plecs, fs, L, C, Vin, Rload, STEADY_TIME_SPAN)
    t_end = t[-1] + 1
    tw, Vo_w = window(t, Vo, t[-1] - MEASURE_CYCLES / fs, t_end)
    _, iL_w = window(t, iL, t[-1] - MEASURE_CYCLES / fs, t_end)
    return {
        "fs_Hz": fs, "L_H": L, "C_F": C, "Vin_V": Vin, "Rload_ohm": Rload,
        "Vo_avg_V": time_average(tw, Vo_w),
        "Vo_pp_V": max(Vo_w) - min(Vo_w),
        "iL_avg_A": time_average(tw, iL_w),
        "iL_pp_A": max(iL_w) - min(iL_w),
        "iL_min_A": min(iL_w),
        "iL_max_A": max(iL_w),
    }


def transient_one(plecs, fs, L, C):
    t, Vo, iL = simulate(plecs, fs, L, C, TRANSIENT_VIN, R_LIGHT, TRANSIENT_TIME_SPAN,
                         T_ON, T_OFF)
    settle = MEASURE_CYCLES / fs
    t_pre, Vo_pre = window(t, Vo, T_ON - PRE_WINDOW, T_ON)
    t_full, Vo_full = window(t, Vo, T_OFF - settle, T_OFF)
    _, Vo_step = window(t, Vo, T_ON, t[-1] + 1)
    _, iL_step = window(t, iL, T_ON, t[-1] + 1)
    return {
        "fs_Hz": fs, "L_H": L, "C_F": C, "Vin_V": TRANSIENT_VIN,
        "Vo_pre_avg_V": time_average(t_pre, Vo_pre),
        "Vo_pre_pp_V": max(Vo_pre) - min(Vo_pre),
        "Vo_full_avg_V": time_average(t_full, Vo_full),
        "Vo_min_V": min(Vo_step),
        "Vo_max_V": max(Vo_step),
        "iL_peak_A": max(iL_step),
    }


# ----------------------------------------------------------------------------
# 5. Run folder and meta.json
# ----------------------------------------------------------------------------
def git_output(*args):
    """Output of a git command, or "" when git is not available."""
    try:
        result = subprocess.run(["git", *args], cwd=REPO_DIR, capture_output=True,
                                text=True, timeout=10)
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def author_initials():
    if AUTHOR:
        return AUTHOR.lower()
    name = git_output("config", "user.name")
    return "".join(word[0] for word in name.split()).lower() or "unknown"


def new_run_dir():
    """Create data/runs/<date>_<label>_<author>/; add -2, -3, ... if it exists."""
    label = RUN_LABEL + ("-quick" if QUICK_TEST else "")
    base = f"{datetime.now():%Y-%m-%d}_{label}_{author_initials()}"
    run_dir, n = RUNS_DIR / base, 2
    while run_dir.exists():
        run_dir, n = RUNS_DIR / f"{base}-{n}", n + 1
    run_dir.mkdir(parents=True)
    return run_dir


def write_meta(run_dir, grids, started, counts, duration_s=None):
    meta = {
        "run_id": run_dir.name,
        "author": author_initials(),
        "started": started,
        "duration_s": duration_s,           # null while the sweep is still running
        "n_runs": counts,
        "model": f"archive/models/{MODEL_NAME}.plecs",
        "script": "scripts/run_candidate_sweep.py",
        "candidates": "config/sweep_candidates.toml",
        "git_commit": git_output("rev-parse", "--short", "HEAD"),
        "quick_test": QUICK_TEST,
        "fixed": {"Rs": RS, "Vo_ref": VO_REF, "Rstep": RSTEP},
        "swept": [{"fs": fs, "L": L_values, "C": C_values} for fs, L_values, C_values in grids],
        "steady": {"run": RUN_STEADY, "operating_points": [list(p) for p in STEADY_POINTS],
                   "TimeSpan": STEADY_TIME_SPAN, "measure_cycles": MEASURE_CYCLES},
        "transient": {"run": RUN_TRANSIENT, "Vin": TRANSIENT_VIN, "Rload": R_LIGHT,
                      "t_on": T_ON, "t_off": T_OFF, "TimeSpan": TRANSIENT_TIME_SPAN,
                      "pre_window": PRE_WINDOW},
        "steps_per_cycle": STEPS_PER_CYCLE,
    }
    (run_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


# ----------------------------------------------------------------------------
# 6. Sweep
# ----------------------------------------------------------------------------
def main():
    grids = load_candidates()
    n_designs = sum(len(L_values) * len(C_values) for _, L_values, C_values in grids)
    n_steady = n_designs * len(STEADY_POINTS) if RUN_STEADY else 0
    n_transient = n_designs if RUN_TRANSIENT else 0
    total = n_steady + n_transient

    plecs = xmlrpc.client.ServerProxy("http://localhost:1080/RPC2").plecs
    plecs.load(str(MODEL_PATH))

    started = f"{datetime.now():%Y-%m-%dT%H:%M:%S}"
    start_time = time.time()
    run_dir = new_run_dir()
    write_meta(run_dir, grids, started, {"steady": n_steady, "transient": n_transient})
    print(f"Saving to {run_dir.relative_to(REPO_DIR)}  "
          f"({n_steady} steady + {n_transient} transient = {total} runs)")

    done = 0
    if RUN_STEADY:
        with open(run_dir / "results.csv", "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=STEADY_COLUMNS)
            writer.writeheader()
            for fs, L_values, C_values in grids:
                for L in L_values:
                    for C in C_values:
                        for Vin, Rload in STEADY_POINTS:
                            row = steady_one(plecs, fs, L, C, Vin, Rload)
                            writer.writerow(row)
                            f.flush()
                            done += 1
                            print(f"[{done:3d}/{total}] steady    fs = {fs / 1e3:3.0f} kHz, "
                                  f"L = {L * 1e6:3.0f} uH, C = {C * 1e6:3.0f} uF, "
                                  f"Rload = {Rload:2.0f} Ohm -> Vo = {row['Vo_avg_V']:.3f} V, "
                                  f"dVo = {row['Vo_pp_V'] * 1e3:6.1f} mV, "
                                  f"diL = {row['iL_pp_A']:.3f} A")

    if RUN_TRANSIENT:
        with open(run_dir / "transient.csv", "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=TRANSIENT_COLUMNS)
            writer.writeheader()
            for fs, L_values, C_values in grids:
                for L in L_values:
                    for C in C_values:
                        row = transient_one(plecs, fs, L, C)
                        writer.writerow(row)
                        f.flush()
                        done += 1
                        print(f"[{done:3d}/{total}] transient fs = {fs / 1e3:3.0f} kHz, "
                              f"L = {L * 1e6:3.0f} uH, C = {C * 1e6:3.0f} uF -> "
                              f"Vo {row['Vo_min_V']:.2f} to {row['Vo_max_V']:.2f} V, "
                              f"iL peak = {row['iL_peak_A']:.2f} A")

    duration = round(time.time() - start_time)
    write_meta(run_dir, grids, started, {"steady": n_steady, "transient": n_transient}, duration)
    print(f"{done} runs in {duration} s. Data saved to {run_dir.relative_to(REPO_DIR)}")
    print(f"Next: python scripts/summarize_candidate_sweep.py {run_dir.name}")


if __name__ == "__main__":
    try:
        main()
    except ConnectionRefusedError:
        print("Cannot reach PLECS: start PLECS and enable the RPC interface on port 1080.")
    except xmlrpc.client.Fault as err:
        print("PLECS reported an error:", err.faultString)
