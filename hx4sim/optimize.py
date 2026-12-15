"""Design optimisation.

* :func:`nelder_mead` - derivative-free optimiser with bounds (pure Python).
* :func:`hx4_trade` - full-scale HX-4 cycle trade (FPR, OPR, T4): cruise TSFC,
  take-off thrust, jet velocity (noise), T3 and turbine limits.
* :func:`model_cycle` - re-optimise FPR and OPR of a scaled HX-4 model so the
  cycle closes with small-engine losses and uncooled turbines.
* :func:`demonstrator_optimize` - pressure ratio, T4 and airflow of the HX-4D
  single-spool afterburning demonstrator for a thrust target at minimum fuel
  burn, inside material, speed and surge-margin limits.
* :func:`afterburner_optimize` - flame-holder Mach number and blockage for the
  lowest pressure loss with a required blow-off margin and no screech coincidence.
* :func:`pareto` - non-dominated set of a list of designs.
"""
from __future__ import annotations

import itertools
import math

from . import demonstrator as dm
from .engine import HX4Engine, SLS, SolveError, cruise_cond, tsfc


def nelder_mead(f, x0, bounds, step=0.1, maxiter=200, tol=1e-6):
    n = len(x0)

    def clip(x):
        return [min(max(v, bounds[i][0]), bounds[i][1]) for i, v in enumerate(x)]

    pts = [clip(list(x0))]
    for i in range(n):
        x = list(x0)
        x[i] += step * (bounds[i][1] - bounds[i][0])
        pts.append(clip(x))
    vals = [f(p) for p in pts]
    for _ in range(maxiter):
        order = sorted(range(n + 1), key=lambda k: vals[k])
        pts = [pts[k] for k in order]
        vals = [vals[k] for k in order]
        if abs(vals[-1] - vals[0]) < tol * (1 + abs(vals[0])):
            break
        c = [sum(p[i] for p in pts[:-1]) / n for i in range(n)]
        xr = clip([c[i] + (c[i] - pts[-1][i]) for i in range(n)])
        fr = f(xr)
        if fr < vals[0]:
            xe = clip([c[i] + 2 * (c[i] - pts[-1][i]) for i in range(n)])
            fe = f(xe)
            pts[-1], vals[-1] = (xe, fe) if fe < fr else (xr, fr)
        elif fr < vals[-2]:
            pts[-1], vals[-1] = xr, fr
        else:
            xc = clip([c[i] + 0.5 * (pts[-1][i] - c[i]) for i in range(n)])
            fc = f(xc)
            if fc < vals[-1]:
                pts[-1], vals[-1] = xc, fc
            else:
                for k in range(1, n + 1):
                    pts[k] = clip([pts[0][i] + 0.5 * (pts[k][i] - pts[0][i]) for i in range(n)])
                    vals[k] = f(pts[k])
    k = min(range(n + 1), key=lambda j: vals[j])
    return pts[k], vals[k]


def pareto(rows, objectives):
    """Non-dominated rows. ``objectives`` maps key -> 'min' or 'max'."""
    def better(a, b):
        ge = all((a[k] <= b[k]) if s == "min" else (a[k] >= b[k]) for k, s in objectives.items())
        gt = any((a[k] < b[k]) if s == "min" else (a[k] > b[k]) for k, s in objectives.items())
        return ge and gt

    ok = [r for r in rows if all(r.get(k) is not None for k in objectives)]
    return [r for r in ok if not any(better(o, r) for o in ok if o is not r)]


# ----------------------------------------------------------------- full-scale HX-4 trade
def hx4_evaluate(FPR, OPR, T4, base=None):
    p = dict(base or {"ab_fit": True})
    p.update(FPR=FPR, OPR=OPR, T4=T4)
    try:
        e = HX4Engine(p)
        if e.des["err"] > 1e-6:
            return {"FPR": FPR, "OPR": OPR, "T4": T4, "ok": False, "why": "mixer cannot balance"}
        cr = e.rated(cruise_cond(e.d), "maxcont")
        to = e.rated(dict(SLS, noEj=True), "takeoff")
        o, t = cr["o"], to["o"]
        sm = e.stall_margins(t)
        return {"FPR": FPR, "OPR": OPR, "T4": T4, "ok": True, "BPR": e.des["BPR"], "W2": e.des["W2"], "fan_D_m": e.fan_diameter,
                "tsfc_cruise": tsfc(o), "Fn_takeoff_kN": t["Fn"] / 1e3, "Vj_takeoff": t["nz"]["V"], "T3_takeoff": t["T3"],
                "cruise_limit": cr["limit"], "fan_SM": sm["fan"], "hpc_SM": sm["hpc"],
                "T3_ok": t["T3"] <= e.d["T3max"] + 1}
    except (SolveError, ValueError, ZeroDivisionError, OverflowError) as exc:
        return {"FPR": FPR, "OPR": OPR, "T4": T4, "ok": False, "why": str(exc)}


def hx4_trade(FPRs=(2.6, 3.0, 3.4), OPRs=(24, 28, 32), T4s=(1650,), base=None):
    rows = [hx4_evaluate(a, b, c, base) for a, b, c in itertools.product(FPRs, OPRs, T4s)]
    good = [r for r in rows if r["ok"] and r["T3_ok"]]
    front = pareto(good, {"tsfc_cruise": "min", "Vj_takeoff": "min"})
    best = min(good, key=lambda r: r["tsfc_cruise"]) if good else None
    return {"rows": rows, "pareto": front, "best_tsfc": best}


# ----------------------------------------------------------------- scaled model cycle
def model_cycle(scale, full=None, clearance_min_mm=0.25, FPR_bounds=(1.4, 3.2), OPR_bounds=(4.0, 28.0), objective="thrust",
                maxiter=40):
    """Find the fan and overall pressure ratios that maximise sea-level dry thrust (or minimise TSFC)
    for an HX-4 model at linear ``scale`` with uncooled turbines and small-engine losses."""
    from .scaling import small_engine_params
    from .engine import solve_design
    full = full or HX4Engine({"ab_fit": True})
    d0, notes = small_engine_params(full, scale, clearance_min_mm=clearance_min_mm)
    W2 = full.des["W2"] * scale * scale
    cache = {}

    def evaluate(x):
        FPR, OPR = round(x[0], 4), round(x[1], 3)
        if (FPR, OPR) in cache:
            return cache[(FPR, OPR)]
        d = dict(d0, FPR=FPR, OPR=OPR)
        try:
            des = solve_design(d, W2=W2)
            if des["err"] > 1e-6:
                raise SolveError("mixer")
            e = HX4Engine(d, design=des)
            r = e.rated(dict(SLS, noEj=True, geometry="max-thrust"), "takeoff")
            o = r["o"]
            res = {"FPR": FPR, "OPR": OPR, "ok": o["Fn"] > 0, "Fn_N": o["Fn"], "tsfc": tsfc(o) if o["Fn"] > 0 else None,
                   "BPR": des["BPR"], "T4": r["T4"], "limit": r["limit"], "engine": e}
        except (SolveError, ValueError, ZeroDivisionError, OverflowError):
            res = {"FPR": FPR, "OPR": OPR, "ok": False}
        cache[(FPR, OPR)] = res
        return res

    def f(x):
        r = evaluate(x)
        if not r["ok"]:
            return 1e9
        return -r["Fn_N"] if objective == "thrust" else r["tsfc"] * 1e3

    # coarse grid then Nelder-Mead
    grid = [(a, b) for a in (1.6, 2.0, 2.4, 2.8) for b in (6, 10, 14, 20)]
    scored = sorted(grid, key=lambda g: f(list(g)))
    x0 = list(scored[0])
    xb, fb = nelder_mead(f, x0, [FPR_bounds, OPR_bounds], step=0.08, maxiter=maxiter, tol=1e-4)
    best = evaluate(xb)
    return {"scale": scale, "best": {k: v for k, v in best.items() if k != "engine"}, "engine": best.get("engine"),
            "grid": [{k: v for k, v in evaluate(list(g)).items() if k != "engine"} for g in grid], "notes": notes}


# ----------------------------------------------------------------- demonstrator
def demonstrator_evaluate(PR, T4, W, base=None):
    d = dict(base or {})
    d.update(PR_des=PR, T4_des=T4, W_des=W)
    try:
        des = dm.design(d)
        o = des["o"]
        w = dm.offdesign(des, T4, {"T0": 288.15, "P0": 101325.0, "M0": 0.0, "ab": 1.0})["o"]
        low = dm.at_speed(des, 0.6)
        return {"PR": PR, "T4": T4, "W": W, "ok": True, "Fn_N": o["Fn"], "Fn_ab_N": w["Fn"], "tsfc": tsfc(o), "tsfc_ab": tsfc(w),
                "EGT": o["EGT"], "rpm": des["geo"]["N_rpm"], "D_impeller_m": des["geo"]["D_impeller"], "U_tip": des["geo"]["U_tip"],
                "SM_60pct": low["o"]["SM"], "T4_60pct": low["T4"], "design": des}
    except (SolveError, ValueError, ZeroDivisionError, OverflowError) as exc:
        return {"PR": PR, "T4": T4, "W": W, "ok": False, "why": str(exc)}


def demonstrator_optimize(target_thrust_N=400.0, T4_max=1200.0, U_tip_max=520.0, EGT_max=1000.0, SM_min=0.12, base=None,
                          objective="size", tsfc_weight=0.3, PR_max=4.5):
    """Choose compressor PR and T4, then size airflow to meet the dry thrust target.

    ``objective`` 'size' maximises specific thrust (smallest, cheapest engine for the thrust, with a
    ``tsfc_weight`` share of fuel consumption in the score); 'tsfc' minimises fuel consumption."""
    cache = {}

    def f(x):
        PR, T4 = x
        key = (round(PR, 3), round(T4, 1))
        if key not in cache:
            cache[key] = demonstrator_evaluate(PR, T4, 1.0, base)
        r = cache[key]
        if not r["ok"]:
            return 1e6
        pen = 0.0
        pen += max(0, r["U_tip"] - U_tip_max) * 1e-3
        pen += max(0, r["EGT"] - EGT_max) * 1e-3
        pen += max(0, SM_min - r["SM_60pct"]) * 5
        if objective == "tsfc":
            return r["tsfc"] * 10 + pen
        spec = r["Fn_N"] / r["W"]          # N per kg/s
        return -(spec / 600.0) + tsfc_weight * r["tsfc"] / 0.12 + pen

    xb, _ = nelder_mead(f, [3.5, min(1150.0, T4_max)], [(2.0, PR_max), (950.0, T4_max)], step=0.15, maxiter=60, tol=1e-5)
    unit = demonstrator_evaluate(xb[0], xb[1], 1.0, base)
    W = target_thrust_N / unit["Fn_N"]
    final = demonstrator_evaluate(xb[0], xb[1], W, base)
    return {k: v for k, v in final.items() if k != "design"} | {"design": final.get("design"), "target_thrust_N": target_thrust_N}


# ----------------------------------------------------------------- afterburner
def afterburner_optimize(o, fuel="Jet-A", margin_req=1.5, T7=None, machs=(0.12, 0.14, 0.16, 0.18, 0.20, 0.22, 0.25),
                         blockages=(0.25, 0.30, 0.35, 0.40), gutter_fracs=(0.06, 0.10, 0.15, 0.20)):
    """Pick flame-holder Mach number, blockage and V-gutter width (fraction of the duct diameter).

    Requirement: blow-off margin >= ``margin_req``, no thermal choking, no vortex-shedding /
    screech coincidence.  Objective: the most total pressure kept (dry gutter loss x Rayleigh loss);
    a low holder Mach number needs a bigger duct, so the duct diameter is reported with each row.
    """
    from .afterburner import AfterburnerDesign, analyse, duct_area
    best, rows = None, []
    for M in machs:
        D = math.sqrt(4 * duct_area(o["W64"], o["T64"], o["P64"], o["far64"], M) / math.pi)
        for blk in blockages:
            for gf in gutter_fracs:
                des = AfterburnerDesign(M_holder=M, blockage=blk, gutter_width=gf * D)
                a = analyse(o, des, fuel, T7=T7)
                pt = (1 - a["dP_dry_frac"]) * (a["Pt_ratio_heat_addition"] or 0.0)
                ok = a["blowoff_margin"] >= margin_req and not a["acoustic_coincidence"] and not a["thermal_choke"]
                row = {"M_holder": M, "blockage": blk, "gutter_frac": gf, "gutter_mm": gf * D * 1e3, "Pt_retained": pt,
                       "blowoff_margin": a["blowoff_margin"], "ok": ok, "duct_D_m": a["duct_diameter_m"],
                       "f_1T_Hz": a["f_screech_1T_Hz"], "f_shed_Hz": a["f_vortex_shedding_Hz"], "design": des}
                rows.append(row)
                if ok and (best is None or pt > best["Pt_retained"]):
                    best = row
    return {"best": best, "rows": rows}
