"""Smoke test for buck_load_step_param.plecs: is the R4 load step visible?

Runs one transient at Vin = 24 V. The load starts at 0.25 A (Rload = 72 Ohm),
S2 closes at T_ON (Rstep in parallel, 2.0 A) and opens again at T_OFF.
Prints the steady values before and during the step, the worst Vo excursions
against the R4 band (16.2 to 19.8 V), the inductor peak, and a hand estimate
dV = dI * sqrt(L / C) to compare with.

Before running: PLECS is open and the RPC interface is enabled on port 1080.
Uses the standard library only.
"""
import math
import xmlrpc.client
from pathlib import Path

# ----------------------------------------------------------------------------
# 1. Settings
# ----------------------------------------------------------------------------
MODEL_NAME = "buck_load_step_param"
REPO_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = REPO_DIR / "archive" / "models" / f"{MODEL_NAME}.plecs"

VIN = 24.0                  # R4 is tested at the nominal battery voltage [V]
R_LIGHT, R_FULL = 72.0, 9.0                      # [Ohm]
RSTEP = R_LIGHT * R_FULL / (R_LIGHT - R_FULL)    # 72 || Rstep = 9 Ohm
FS, L, C = 100e3, 150e-6, 220e-6                 # design point to test
RS, VO_REF = 50e-3, 18.0

T_ON = 5e-3                 # S2 closes: 0.25 A -> 2.0 A [s]
T_OFF = 15e-3               # S2 opens:  2.0 A -> 0.25 A [s]
TIME_SPAN = 25e-3           # [s]
STEPS_PER_CYCLE = 50
SETTLE_CYCLES = 20          # switching periods averaged for a "steady" value

R4_MIN, R4_MAX = 16.2, 19.8


# ----------------------------------------------------------------------------
# 2. Helpers
# ----------------------------------------------------------------------------
def window(t, y, t0, t1):
    """Samples of y with t0 <= t < t1."""
    return [v for ti, v in zip(t, y) if t0 <= ti < t1]


def mean(values):
    return sum(values) / len(values)


# ----------------------------------------------------------------------------
# 3. Run and report
# ----------------------------------------------------------------------------
def main():
    plecs = xmlrpc.client.ServerProxy("http://localhost:1080/RPC2").plecs
    plecs.load(str(MODEL_PATH))
    options = {
        "ModelVars": {"Vin": VIN, "Rload": R_LIGHT, "fs": FS, "L": L, "C": C,
                      "Rs": RS, "Vo_ref": VO_REF,
                      "Rstep": RSTEP, "t_on": T_ON, "t_off": T_OFF},
        "SolverOpts": {"TimeSpan": TIME_SPAN, "MaxStep": 1 / (FS * STEPS_PER_CYCLE)},
    }
    result = plecs.simulate(MODEL_NAME, options)
    t = result["Time"]
    vo = result["Values"][0]
    il = result["Values"][1]

    settle = SETTLE_CYCLES / FS
    phases = [
        ("Before step (light)", 0.0, T_ON),
        ("Step on (full)", T_ON, T_OFF),
        ("Step off (light)", T_OFF, t[-1] + 1),
    ]
    print(f"Model {MODEL_NAME}: Vin = {VIN} V, fs = {FS / 1e3:g} kHz, "
          f"L = {L * 1e6:g} uH, C = {C * 1e6:g} uF")
    print(f"S2 closes at {T_ON * 1e3:g} ms, opens at {T_OFF * 1e3:g} ms\n")
    print(f"{'Phase':22s} {'iL avg end':>10s} {'Vo avg end':>10s} {'Vo min':>8s} {'Vo max':>8s} {'iL max':>8s}")
    for label, t0, t1 in phases:
        end = min(t1, t[-1])
        vo_w, il_w = window(t, vo, t0, t1), window(t, il, t0, t1)
        vo_end, il_end = window(t, vo, end - settle, end), window(t, il, end - settle, end)
        print(f"{label:22s} {mean(il_end):10.3f} {mean(vo_end):10.3f} "
              f"{min(vo_w):8.3f} {max(vo_w):8.3f} {max(il_w):8.3f}")

    # Is the step visible at all? The inductor current must follow the load.
    il_before = mean(window(t, il, T_ON - settle, T_ON))
    il_during = mean(window(t, il, T_OFF - settle, T_OFF))
    visible = abs(il_before - VO_REF / R_LIGHT) < 0.1 and abs(il_during - VO_REF / R_FULL) < 0.2
    print(f"\nStep visible: {'YES' if visible else 'NO'} "
          f"(iL {il_before:.2f} A -> {il_during:.2f} A, expected 0.25 -> 2.00 A)")

    # R4 check against a lossless LC hand estimate.
    d_i = VO_REF / R_FULL - VO_REF / R_LIGHT
    d_v = d_i * math.sqrt(L / C)
    vo_min = min(window(t, vo, T_ON, T_OFF))
    vo_max = max(window(t, vo, T_OFF, t[-1] + 1))
    il_pk = max(window(t, il, T_ON, T_OFF))
    print(f"\n{'':22s} {'Simulated':>10s} {'Hand calc':>10s}   R4 band {R4_MIN}-{R4_MAX} V")
    print(f"{'Vo min (undershoot)':22s} {vo_min:10.3f} {VO_REF - d_v:10.3f}   "
          f"{'pass' if vo_min >= R4_MIN else 'FAIL'}")
    print(f"{'Vo max (overshoot)':22s} {vo_max:10.3f} {VO_REF + d_v:10.3f}   "
          f"{'pass' if vo_max <= R4_MAX else 'FAIL'}")
    print(f"{'iL peak in step':22s} {il_pk:10.3f} {VO_REF / R_FULL + d_i:10.3f}   (R7 Isat input)")
    print("Hand calc: dV = dI*sqrt(L/C), lossless; ESR, Rs and the diode add damping.")


if __name__ == "__main__":
    main()
