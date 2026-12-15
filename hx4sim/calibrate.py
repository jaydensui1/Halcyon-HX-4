"""Calibrate the HX-4D model to measured test-stand data.

After each run, log steady points (at least four speeds from idle to maximum) and
feed them back here.  The component efficiencies and the nozzle thrust
coefficient are adjusted (Nelder-Mead, least squares on thrust, fuel flow and
EGT) so the model reproduces the hardware; every later prediction - envelope,
sequences, margins - then uses the calibrated engine.

CSV columns (header row required; units in the names):
    rpm, thrust_N, fuel_g_s, EGT_C, T_amb_C, P_amb_kPa
Optional: P3_kPa (compressor delivery, absolute) - used when present.
"""
from __future__ import annotations

import csv
import math

from . import demonstrator as demo
from .optimize import nelder_mead

PARAMS = {"eta_c": (0.60, 0.82), "eta_t": (0.70, 0.90), "eta_b": (0.80, 1.00), "Cfg": (0.90, 1.00)}


def load_csv(path):
    with open(path) as fh:
        return [{k.strip(): float(v) for k, v in row.items() if v not in (None, "")} for row in csv.DictReader(fh)]


def _with(des, values):
    return dict(des, d=dict(des["d"], **values))


def predict(des, pt, x0=None):
    cond = {"T0": pt.get("T_amb_C", 15.0) + 273.15, "P0": pt.get("P_amb_kPa", 101.325) * 1e3, "M0": 0.0}
    N = pt["rpm"] / des["geo"]["N_rpm"]
    s = demo.at_speed(des, N, cond, x0)
    return s


def residuals(des, points):
    out, x = [], None
    for pt in sorted(points, key=lambda p: -p["rpm"]):
        s = predict(des, pt, x)
        if s["err"] > 1e-5:
            out.append(None)
            continue
        x = s["x"]
        o = s["o"]
        r = {"rpm": pt["rpm"], "thrust_model": o["Fn"], "thrust_meas": pt["thrust_N"], "fuel_model": o["Wf"] * 1e3,
             "fuel_meas": pt["fuel_g_s"], "EGT_model_C": o["EGT"] - 273.15, "EGT_meas_C": pt["EGT_C"]}
        if "P3_kPa" in pt:
            r.update(P3_model=o["P3"] / 1e3, P3_meas=pt["P3_kPa"])
        out.append(r)
    return out


def cost(rows):
    if any(r is None for r in rows):
        return 1e6
    c = 0.0
    for r in rows:
        c += ((r["thrust_model"] - r["thrust_meas"]) / max(r["thrust_meas"], 1.0)) ** 2
        c += ((r["fuel_model"] - r["fuel_meas"]) / max(r["fuel_meas"], 1e-3)) ** 2
        c += ((r["EGT_model_C"] - r["EGT_meas_C"]) / 30.0) ** 2
        if "P3_meas" in r:
            c += ((r["P3_model"] - r["P3_meas"]) / r["P3_meas"]) ** 2
    return c / len(rows)


def calibrate(points, des=None, params=tuple(PARAMS), maxiter=80):
    """Fit model parameters to measured points. Returns the calibrated design and a comparison table."""
    des = des or demo.design()
    names = list(params)
    x0 = [des["d"][k] for k in names]
    bounds = [PARAMS[k] for k in names]

    def f(x):
        return cost(residuals(_with(des, dict(zip(names, x))), points))

    before = f(x0)
    xb, fb = nelder_mead(f, x0, bounds, step=0.05, maxiter=maxiter, tol=1e-7)
    cal = _with(des, dict(zip(names, xb)))
    return {"params": dict(zip(names, xb)), "start": dict(zip(names, x0)), "rms_before": math.sqrt(before), "rms_after": math.sqrt(fb),
            "design": cal, "table": residuals(cal, points)}
