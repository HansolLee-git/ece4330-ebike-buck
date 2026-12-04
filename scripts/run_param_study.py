"""Parametric study of buck_param.plecs (step 1 of 2: simulate and collect data).

For every combination of switching frequency, inductance and capacitance, this
script runs the model at the worst-case battery voltage and saves the measured
steady-state values to a NEW folder:

    data/runs/<date>_<RUN_LABEL>_<AUTHOR>/
        results.csv   one row per simulation
        meta.json     the settings of this sweep (written automatically)

It never overwrites an existing run. It does not judge the results: the
pass/fail checks belong to summarize_param_study.py, which reads the folder.

Before running: PLECS is open and the RPC interface is enabled on port 1080.
Uses the standard library only.
"""
import csv
import json
import subprocess
import time
import xmlrpc.client
from datetime import datetime
from pathlib import Path

# ----------------------------------------------------------------------------
# 1. Settings
# ----------------------------------------------------------------------------
# Name of this sweep: short, lowercase, hyphens, no spaces. Change it for every
# new kind of sweep, e.g. "fs100k-check", "light-load-dcm".
RUN_LABEL = "fsLC-sweep"
# Your initials. Leave empty to use the initials of `git config user.name`.
AUTHOR = ""

MODEL_NAME = "buck_param"
REPO_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = REPO_DIR / "archive" / "models" / f"{MODEL_NAME}.plecs"
RUNS_DIR = REPO_DIR / "data" / "runs"

# Values that stay fixed in every run. The names on the left of the ModelVars
# dictionary in simulate_one() must match the variable names in the model's
# initialization commands: Vin, Rload, fs, L, C, Rs, Vo_ref.
RS = 50e-3          # battery + wiring resistance [Ohm]
VO_REF = 18.0       # output voltage target [V]

# Values that are swept. Every fs is combined with every L and every C.
FS_LIST = [50e3, 100e3, 200e3]      # [Hz]

# L: E12 standard values. The range brackets the smallest L that meets R3,
# L_min = Vo (1 - D) / (0.6 A * fs) = 233, 116, 58 uH at 50, 100, 200 kHz.
L_LIST = [47e-6, 56e-6, 68e-6, 82e-6, 100e-6, 120e-6,
          150e-6, 180e-6, 220e-6, 270e-6, 330e-6, 390e-6]       # [H]

# C: E3 standard values (the common catalog steps for capacitors). The range
# starts below the smallest C that meets R2, C_min = 0.6 A / (8 * fs * 0.18 V)
# = 8.3, 4.2, 2.1 uF at 50, 100, 200 kHz, and ends at the 220 uF first design.
C_LIST = [1.0e-6, 2.2e-6, 4.7e-6, 10e-6, 22e-6, 47e-6, 100e-6, 220e-6]  # [F]

# Operating points (Vin, Rload) simulated for each fs, L, C combination.
# Vin = 29.4 V is the worst case for both ripples (smallest duty cycle).
# Full load gives the inductor peak current; light load shows CCM or DCM.
OPERATING_POINTS = [(29.4, 9.0), (29.4, 72.0)]

# Simulation settings
TIME_SPAN = 0.02            # [s] simulated time per run
STEPS_PER_CYCLE = 50        # solver points per switching period
MEASURE_CYCLES = 20         # switching periods measured at the end of the run

# Column names of the CSV file, in order. All values are in SI units.
CSV_COLUMNS = ["fs_Hz", "L_H", "C_F", "Vin_V", "Rload_ohm",
               "Vo_avg_V", "Vo_pp_V", "iL_avg_A", "iL_pp_A", "iL_min_A", "iL_max_A"]


# ----------------------------------------------------------------------------
# 2. Measurement helper
# ----------------------------------------------------------------------------
def time_average(t, y):
    """Average of y over time (trapezoidal rule, valid for uneven time steps)."""
    area = 0.0
    for i in range(len(t) - 1):
        area += 0.5 * (y[i] + y[i + 1]) * (t[i + 1] - t[i])
    return area / (t[-1] - t[0])


# ----------------------------------------------------------------------------
# 3. One simulation run
# ----------------------------------------------------------------------------
def simulate_one(plecs, fs, L, C, Vin, Rload):
    """Run one parameter combination and return one CSV row as a dictionary."""
    # ModelVars replaces the default values in the model for this run only.
    # The duty cycle is not passed: the model computes it as Vo_ref / Vin.
    options = {
        "ModelVars": {"Vin": Vin, "Rload": Rload, "fs": fs, "L": L, "C": C,
                      "Rs": RS, "Vo_ref": VO_REF},
        "SolverOpts": {"TimeSpan": TIME_SPAN, "MaxStep": 1 / (fs * STEPS_PER_CYCLE)},
    }
    result = plecs.simulate(MODEL_NAME, options)

    # Model outputs: Out_Vo is port 1 (Values[0]), Out_iL is port 2 (Values[1]).
    t = result["Time"]
    Vo = result["Values"][0]
    iL = result["Values"][1]

    # Keep only the last MEASURE_CYCLES switching periods (steady state).
    t_start = t[-1] - MEASURE_CYCLES / fs
    first = 0
    while t[first] < t_start:
        first += 1
    t, Vo, iL = t[first:], Vo[first:], iL[first:]

    return {
        "fs_Hz": fs, "L_H": L, "C_F": C, "Vin_V": Vin, "Rload_ohm": Rload,
        "Vo_avg_V": time_average(t, Vo),
        "Vo_pp_V": max(Vo) - min(Vo),
        "iL_avg_A": time_average(t, iL),
        "iL_pp_A": max(iL) - min(iL),
        "iL_min_A": min(iL),
        "iL_max_A": max(iL),
    }


# ----------------------------------------------------------------------------
# 4. Run folder and meta.json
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
    """AUTHOR if set, else the initials of the git user name ("Hansol Lee" -> "hl")."""
    if AUTHOR:
        return AUTHOR.lower()
    name = git_output("config", "user.name")
    return "".join(word[0] for word in name.split()).lower() or "unknown"


def new_run_dir():
    """Create data/runs/<date>_<label>_<author>/; add -2, -3, ... if it exists."""
    base = f"{datetime.now():%Y-%m-%d}_{RUN_LABEL}_{author_initials()}"
    run_dir, n = RUNS_DIR / base, 2
    while run_dir.exists():
        run_dir, n = RUNS_DIR / f"{base}-{n}", n + 1
    run_dir.mkdir(parents=True)
    return run_dir


def write_meta(run_dir, started, n_runs, duration_s=None):
    """Record how this data was made, so anyone can understand or repeat it."""
    meta = {
        "run_id": run_dir.name,
        "author": author_initials(),
        "started": started,
        "duration_s": duration_s,           # null while the sweep is still running
        "n_runs": n_runs,
        "model": f"archive/models/{MODEL_NAME}.plecs",
        "script": "scripts/run_param_study.py",
        "git_commit": git_output("rev-parse", "--short", "HEAD"),
        "fixed": {"Rs": RS, "Vo_ref": VO_REF},
        "swept": {"fs": FS_LIST, "L": L_LIST, "C": C_LIST},
        "operating_points": [list(point) for point in OPERATING_POINTS],
        "solver": {"TimeSpan": TIME_SPAN, "steps_per_cycle": STEPS_PER_CYCLE,
                   "measure_cycles": MEASURE_CYCLES},
    }
    (run_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


# ----------------------------------------------------------------------------
# 5. Sweep: loop over all combinations and write the CSV file
# ----------------------------------------------------------------------------
def main():
    plecs = xmlrpc.client.ServerProxy("http://localhost:1080/RPC2").plecs
    plecs.load(str(MODEL_PATH))

    total = len(FS_LIST) * len(L_LIST) * len(C_LIST) * len(OPERATING_POINTS)
    done = 0
    start_time = time.time()
    started = f"{datetime.now():%Y-%m-%dT%H:%M:%S}"

    run_dir = new_run_dir()
    csv_path = run_dir / "results.csv"
    write_meta(run_dir, started, total)
    print(f"Saving to {run_dir.relative_to(REPO_DIR)}  ({total} runs)")

    with open(csv_path, "w", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=CSV_COLUMNS)
        writer.writeheader()

        for fs in FS_LIST:
            for L in L_LIST:
                for C in C_LIST:
                    for Vin, Rload in OPERATING_POINTS:
                        row = simulate_one(plecs, fs, L, C, Vin, Rload)
                        writer.writerow(row)
                        done += 1
                        print(f"[{done:3d}/{total}] fs = {fs / 1e3:3.0f} kHz, "
                              f"L = {L * 1e6:3.0f} uH, C = {C * 1e6:5.1f} uF, "
                              f"Vin = {Vin} V, Rload = {Rload:2.0f} Ohm -> "
                              f"Vo = {row['Vo_avg_V']:.3f} V, "
                              f"dVo = {row['Vo_pp_V'] * 1e3:7.2f} mV, "
                              f"diL = {row['iL_pp_A']:.3f} A")

    duration = round(time.time() - start_time)
    write_meta(run_dir, started, done, duration)
    print(f"{done} runs in {duration} s. Data saved to {run_dir.relative_to(REPO_DIR)}")
    print(f"Next: python scripts/summarize_param_study.py {run_dir.name}")


if __name__ == "__main__":
    try:
        main()
    except ConnectionRefusedError:
        print("Cannot reach PLECS: start PLECS and enable the RPC interface on port 1080.")
    except xmlrpc.client.Fault as err:
        print("PLECS reported an error:", err.faultString)
