"""HX-4D: a single-spool afterburning turbojet demonstrator.

A sub-scale two-spool mixed turbofan is very hard to build (tiny HPC blades,
cooled turbines). The practical first engine is a single-spool turbojet with a
centrifugal compressor, annular combustor, uncooled axial turbine, the HX-4's
mixed-flow-style afterburner and a variable convergent nozzle. It proves the
afterburner, fuel system, ignition, control sequences and the test stand at a
size a private builder can make, before any part of the HX-4 core is attempted.

Model: real-gas thermodynamics (same as the HX-4 cycle), compressor map with a
linear work characteristic and a surge line, choked turbine NGV, nozzle
continuity; Newton solution for [W, PR] at a given T4.
"""
from __future__ import annotations

import math

from .gasdyn import cd_nozzle
from .thermo import LHV_JETA as LHV, R_AIR as R, T_from_h, compress, expand_work, h, phi, total_conditions
from .engine import SolveError, _solve_linear, _maxabs, stodola

DEMO_BASE = dict(
    name="HX-4D demonstrator",
    W_des=0.80,          # kg/s design airflow (sea-level static)
    PR_des=3.8,          # compressor pressure ratio (single centrifugal stage)
    T4_des=1150.0,       # K
    eta_c=0.76, eta_t=0.84, eta_m=0.97, pi_inlet=0.99, pi_cc=0.94, pi_tex=0.98,
    eta_b=0.95, cool=0.0, P_aux=300.0,          # W shaft power for fuel/oil pump and generator
    pi_abDry=0.97, ab_loss=0.05, eta_ab=0.85, T7max=1900.0,
    Cd8=0.97, Cfg=0.97, AR=1.0,                  # convergent nozzle
    SM_des=0.20,                                 # surge margin at the design point
    U_tip_des=480.0, D_impeller=None,            # m/s; impeller diameter from tip speed and rpm
    N_des=None,                                  # rpm at 100 % (from specific speed if None)
    T4max=1230.0, Nmax=1.03, EGTmax=1000.0,
    wheel_material="Inconel 713C",
    LHV=LHV,
)


def _compressor(W, PR, T2, P2, d, geo, design):
    """Compressor with efficiency falling off the design corrected flow."""
    wc = W * math.sqrt(T2 / 288.15) / (P2 / 101325.0)
    wcr = 1.0 if design else wc / geo["Wc_ref"]
    eta = d["eta_c"] * (1 - 0.25 * (wcr - 1) ** 2) if not design else d["eta_c"]
    T3, dh = compress(T2, PR, max(eta, 0.3))
    return T3, dh, wcr, eta


def run(x, T4, cond, d, geo, design=False):
    W, PR = x
    T0, P0, M0 = cond["T0"], cond["P0"], cond["M0"]
    V0 = M0 * math.sqrt(1.4 * R * T0)
    Tt0, Pt0 = total_conditions(T0, P0, V0)
    # duct and combustor losses scale with the square of the flow parameter (dynamic head)
    if geo is None or design:
        k_in = 1.0
    else:
        wc0 = W * math.sqrt(Tt0 / 288.15) / (Pt0 / 101325.0)
        k_in = (wc0 / geo["Wc_ref"]) ** 2
    T2, P2 = Tt0, Pt0 * (1 - (1 - d["pi_inlet"]) * k_in)
    T3, dh_c, wcr, eta_c = _compressor(W, PR, T2, P2, d, geo, design)
    P3 = P2 * PR
    W3 = W * (1 - d["cool"])
    lhv = d["LHV"]
    eta_b = d["eta_b"] * cond.get("eta_b_factor", 1.0)
    Wf = 0.015 * W3
    for _ in range(40):
        far = Wf / W3
        r = W3 * h(T3) + Wf * lhv * eta_b - (W3 + Wf) * h(T4, far)
        dr = lhv * eta_b - h(T4, far) - (W3 + Wf) * (h(T4, far + 1e-5) - h(T4, far)) / 1e-5 / W3
        Wf -= r / dr
        if abs(r) < 1e-4:
            break
    far4 = Wf / W3
    W4 = W3 + Wf
    Q3 = W3 * math.sqrt(T3) / P3
    k_cc = 1.0 if (geo is None or design) else (Q3 / geo["Q3_ref"]) ** 2
    P4 = P3 * (1 - (1 - d["pi_cc"]) * k_cc)
    P_comp = W * dh_c + d["P_aux"]
    T5, PR_t = expand_work(T4, P_comp / d["eta_m"] / W4, d["eta_t"], far4)
    P5i = P4 / PR_t
    Q5 = W4 * math.sqrt(T5) / P5i
    k5 = 1.0 if (geo is None or design) else (Q5 / geo["Q5_ref"]) ** 2
    P5 = P5i * (1 - (1 - d["pi_tex"]) * k5)
    # speed from a linear work characteristic (psi/psi_des = 1 - c (phi - 1))
    o = dict(V0=V0, T0=T0, P0=P0, M0=M0, Tt0=Tt0, T2=T2, P2=P2, T3=T3, P3=P3, T4=T4, P4=P4, T5=T5, P5=P5, W2=W, W=W, W3=W3, W4=W4,
             Wf=Wf, far4=far4, PR=PR, PR_t=PR_t, dh_c=dh_c, eta_c=eta_c, wcr=wcr, P_comp=P_comp, Q3=Q3, Q5=Q5, k5=k5)
    if geo is None:
        return o
    cpsi = 0.6
    dhc = (dh_c / T2) / (geo["dh_ref"] / 288.15)
    Nc = (cpsi * wcr + math.sqrt(cpsi * cpsi * wcr * wcr + 4 * (1 + cpsi) * max(dhc, 1e-5))) / (2 * (1 + cpsi))
    o["N"] = Nc * math.sqrt(T2 / 288.15)
    o["rpm"] = o["N"] * geo["N_rpm"]
    # afterburner
    abx = max(0.0, min(1.0, cond.get("ab", 0.0)))
    P7d = P5 * (1 - (1 - d["pi_abDry"]) * k5)
    T7, W7, far7, P7, Wfab = T5, W4, far4, P7d, 0.0
    if abx > 0:
        T7 = T5 + abx * max(cond.get("T7max", d["T7max"]) - T5, 0.0)
        Wair = W3
        wf = 0.02 * W4
        for _ in range(30):
            fr = (Wf + wf) / Wair
            r = W4 * h(T5, far4) + wf * lhv * d["eta_ab"] - (W4 + wf) * h(T7, fr)
            dr = lhv * d["eta_ab"] - h(T7, fr) - (W4 + wf) * (h(T7, fr + 1e-5) - h(T7, fr)) / 1e-5 / Wair
            wf -= r / dr
            if abs(r) < 1e-4:
                break
        Wfab = max(wf, 0.0)
        W7 = W4 + Wfab
        far7 = (Wf + Wfab) / Wair
        P7 = P7d * (1 - d["ab_loss"] * abx)
    kab = (W7 / W4) * math.sqrt(T7 / T5) * (P7d / P7) if abx > 0 else 1.0
    A8 = geo["A8"] * kab * cond.get("A8_trim", 1.0)
    nz = cd_nozzle(P7, T7, far7, P0, A8, d["AR"], d["Cd8"], d["Cfg"])
    Fn = nz["Fg"] - W * V0
    o.update(nz=nz, A8=A8, T7=T7, P7=P7, W7=W7, far7=far7, Wfab=Wfab, WfT=Wf + Wfab, Fg=nz["Fg"], Fn=Fn, ab=abx,
             T64=T5, P64=P5, W64=W4, far64=far4, EGT=T5)
    # residuals: turbine NGV choked flow capacity and nozzle continuity
    o["res"] = [(W4 * math.sqrt(T4) / P4 - geo["C_T"] * stodola(PR_t) / geo["st_t"]) / geo["C_T"], (W7 - nz["W"]) / W4]
    # surge margin: surge line PR_s = 1 + (PR_des(1+SM) - 1) wc^1.6
    PRs = 1 + (geo["PR_des"] * (1 + d["SM_des"]) - 1) * max(wcr, 0.05) ** 1.35
    o["SM"] = PRs / PR - 1
    return o


def design(d=None, **over):
    d = dict(DEMO_BASE, **(d or {}), **over)
    cond = {"T0": 288.15, "P0": 101325.0, "M0": 0.0}
    x = [d["W_des"], d["PR_des"]]
    o = run(x, d["T4_des"], cond, d, None, True)
    W4 = o["W4"]
    unit = cd_nozzle(o["P5"] * d["pi_abDry"], o["T5"], o["far4"], 101325.0, 1.0, d["AR"], d["Cd8"], d["Cfg"])
    A8 = W4 / unit["W"]
    Wc = o["W2"] * math.sqrt(o["T2"] / 288.15) / (o["P2"] / 101325.0)
    # impeller size from tip speed: slip factor 0.9, power input 1.04 -> dh = 0.9*1.04*U^2
    U = math.sqrt(o["dh_c"] / (0.9 * 1.04))
    N_rpm = d["N_des"] or (60 * U / (math.pi * (d["D_impeller"] or 0.0)) if d["D_impeller"] else None)
    if N_rpm is None:
        # specific speed ~0.75 (radian units) for a good centrifugal stage
        rho = o["P2"] / (R * o["T2"])
        Q = o["W2"] / rho
        Hs = o["dh_c"] * d["eta_c"]
        omega = 0.75 * Hs ** 0.75 / math.sqrt(Q)
        N_rpm = omega * 60 / (2 * math.pi)
    D_imp = 60 * U / (math.pi * N_rpm)
    geo = dict(A8=A8, C_T=W4 * math.sqrt(o["T4"]) / o["P4"], st_t=stodola(o["PR_t"]), Q3_ref=o["Q3"], Q5_ref=o["Q5"], Wc_ref=Wc, dh_ref=o["dh_c"], PR_des=d["PR_des"], N_rpm=N_rpm,
               D_impeller=D_imp, U_tip=U)
    o = run(x, d["T4_des"], cond, d, geo, True)
    return {"d": d, "geo": geo, "x": x, "o": o}


def _newton(F, x, lim_fn, maxit=50, floor=None):
    r, o = F(x)
    n = len(x)
    for _ in range(maxit):
        if _maxabs(r) < 1e-9:
            break
        J = [[0.0] * n for _ in range(n)]
        for j in range(n):
            xp = list(x)
            dx = 1e-6 * max(abs(x[j]), 1e-3)
            xp[j] += dx
            rp = F(xp)[0]
            for i in range(n):
                J[i][j] = (rp[i] - r[i]) / dx
        step = _solve_linear(J, [-q for q in r])
        lim = lim_fn(x)
        sc = max(abs(sv) / lim[i] for i, sv in enumerate(step))
        if sc > 1:
            step = [sv / sc for sv in step]
        lam = 1.0
        while True:
            xn = [x[i] + lam * step[i] for i in range(n)]
            if floor:
                xn = [max(v, floor[i]) for i, v in enumerate(xn)]
            try:
                rn, on = F(xn)
                ok = all(math.isfinite(v) for v in rn)
            except (ValueError, ZeroDivisionError, OverflowError):
                ok = False
            if ok and (_maxabs(rn) < _maxabs(r) or lam < 1e-3):
                break
            lam *= 0.5
            if lam < 1e-4:
                if not ok:
                    raise SolveError("demonstrator off-design failed")
                break
        x, r, o = xn, rn, on
    return {"x": x, "o": o, "err": _maxabs(r)}


def offdesign(des, T4, cond, x0=None, maxit=50):
    """Operating point at combustor exit temperature T4."""
    d, geo = des["d"], des["geo"]

    def F(v):
        o = run(v, T4, cond, d, geo)
        return o["res"], o

    return _newton(F, list(x0 or des["x"]), lambda x: [0.15 * x[0], 0.25 * (x[1] - 1) + 0.02], maxit, [1e-4, 1.01])


def at_speed(des, N, cond=None, x0=None, maxit=60):
    """Operating point at corrected spool speed N (fraction of design). Unknowns W, PR, T4."""
    d, geo = des["d"], des["geo"]
    cond = cond or {"T0": 288.15, "P0": 101325.0, "M0": 0.0}
    if x0 is None:
        x0 = [des["x"][0] * N, 1 + (des["x"][1] - 1) * N * N, d["T4_des"]]

    def F(v):
        o = run(v[:2], v[2], cond, d, geo)
        return o["res"] + [o["N"] - N], o

    s = _newton(F, list(x0), lambda x: [0.15 * x[0], 0.25 * (x[1] - 1) + 0.02, 60.0], maxit, [1e-4, 1.01, 400.0])
    s["T4"] = s["x"][2]
    return s


def running_line(des, speeds=None, cond=None):
    """Steady running line from 100 % speed downwards (by spool speed)."""
    speeds = speeds or [1.0 - 0.05 * k for k in range(12)]
    out, x = [], None
    for N in speeds:
        s = at_speed(des, N, cond, x)
        if s["err"] > 1e-6:
            break
        x = s["x"]
        out.append(s["o"])
    return out


def max_rating(des, cond=None):
    """Highest T4 within T4max, speed and EGT limits."""
    d = des["d"]
    cond = cond or {"T0": 288.15, "P0": 101325.0, "M0": 0.0}
    lo, hi = 700.0, d["T4max"]
    x = des["x"]
    best = None
    s = offdesign(des, hi, cond, x)
    if s["o"]["N"] <= d["Nmax"] and s["o"]["EGT"] <= d["EGTmax"] and s["err"] < 1e-6:
        return s, "T4"
    for _ in range(30):
        m = 0.5 * (lo + hi)
        s = offdesign(des, m, cond, x)
        if s["o"]["N"] <= d["Nmax"] and s["o"]["EGT"] <= d["EGTmax"]:
            lo, best = m, s
        else:
            hi = m
        if hi - lo < 1:
            break
    o = (best or s)["o"]
    return best or s, ("N" if o["N"] >= d["Nmax"] - 0.003 else "EGT")
