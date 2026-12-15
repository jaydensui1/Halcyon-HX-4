"""Exhaust nozzle design: throat and exit sizing from cycle points, contour lengths,
thrust coefficient with divergence loss, over/under-expansion and flow-separation
checks, wall thickness from pressure and temperature, and the penalty of a
fixed-geometry nozzle on an afterburning engine."""
from __future__ import annotations

import math

from .gasdyn import area_ratio, mach_sup, ps_pt
from .thermo import gamma


def ideal_exit(Pt, Tt, far, P0):
    """Ideal (fully expanded) exit Mach and A9/A8 for a nozzle at NPR = Pt/P0."""
    g = gamma(Tt * 0.85, far)
    NPR = max(Pt / P0, 1.0000001)
    M9 = math.sqrt(2 / (g - 1) * (NPR ** ((g - 1) / g) - 1))
    choked = NPR >= 1 / ps_pt(1.0, g)
    return {"NPR": NPR, "M9": M9, "AR_ideal": area_ratio(M9, g) if M9 > 1 else 1.0, "choked": choked, "gamma": g,
            "NPR_crit": 1 / ps_pt(1.0, g)}


def cf_vs_ar(NPR, AR, g=1.3, alpha_div_deg=12.0):
    """Gross thrust coefficient C_fg (gross thrust / ideal fully-expanded thrust) for a
    C-D nozzle with exit/throat area ratio AR at nozzle pressure ratio NPR, including
    the conical divergence factor (1+cos a)/2 and the Summerfield separation check."""
    crit = (( g + 1) / 2) ** (g / (g - 1))
    lam = (1 + math.cos(math.radians(alpha_div_deg))) / 2
    Vid = math.sqrt(2 * g / (g - 1) * (1 - NPR ** (-(g - 1) / g)))           # / sqrt(R Tt)
    if NPR < crit:
        # subsonic throat: the divergent part acts as a diffuser; treat as convergent with a small loss
        return {"Cfg": 0.995 - 0.01 * (AR - 1), "Pe_Pa": 1.0, "separated": False, "regime": "unchoked"}
    Me = mach_sup(AR, g) if AR > 1.0001 else 1.0
    pe_pt = ps_pt(Me, g)
    Pe_Pa = pe_pt * NPR
    sep = Pe_Pa < 0.37   # Summerfield criterion (separation in overexpanded nozzles)
    if sep:
        # flow separates: the exit acts as if cut where p_wall ~ 0.37 Pa
        pe_pt_sep = 0.37 / NPR
        lo, hi = 1.0, Me
        for _ in range(50):
            m = 0.5 * (lo + hi)
            if ps_pt(m, g) > pe_pt_sep:
                lo = m
            else:
                hi = m
        Me = 0.5 * (lo + hi)
        AR = area_ratio(Me, g)
        pe_pt = ps_pt(Me, g)
    Ve = math.sqrt(2 * g / (g - 1) * (1 - pe_pt ** ((g - 1) / g)))
    # mass flow per throat area / (Pt/sqrt(R Tt))
    mflow = math.sqrt(g) * (2 / (g + 1)) ** ((g + 1) / (2 * (g - 1)))
    Fg = mflow * Ve * lam + (pe_pt - 1 / NPR) * AR
    Fid = mflow * Vid
    return {"Cfg": Fg / Fid, "Pe_Pa": pe_pt * NPR, "separated": sep, "regime": "over-expanded" if pe_pt * NPR < 0.98 else (
        "under-expanded" if pe_pt * NPR > 1.02 else "ideal")}


def best_fixed_ar(NPR, g=1.3, alpha_div_deg=12.0):
    best = (1.0, 0.0)
    ar = 1.0
    while ar < 8.0:
        c = cf_vs_ar(NPR, ar, g, alpha_div_deg)["Cfg"]
        if c > best[1]:
            best = (ar, c)
        ar += 0.01
    return best


def geometry(A8, A9, A_in=None, conv_half_angle=25.0, div_half_angle=10.0, axisymmetric=True):
    """Nozzle contour lengths for conical convergent and divergent sections."""
    R8 = math.sqrt(A8 / math.pi)
    R9 = math.sqrt(A9 / math.pi)
    Rin = math.sqrt(A_in / math.pi) if A_in else 1.25 * R8
    Lc = max(Rin - R8, 0) / math.tan(math.radians(conv_half_angle))
    Ld = max(R9 - R8, 0) / math.tan(math.radians(div_half_angle))
    return {"D_in_m": 2 * Rin, "D8_m": 2 * R8, "D9_m": 2 * R9, "L_conv_m": Lc, "L_div_m": Ld, "L_total_m": Lc + Ld,
            "conv_half_angle_deg": conv_half_angle, "div_half_angle_deg": div_half_angle,
            "throat_radius_of_curvature_m": 1.5 * R8, "divergence_factor": (1 + math.cos(math.radians(div_half_angle))) / 2}


def wall_thickness(P_static, D, T_wall, material="Haynes 230", safety=2.0, min_t=0.0008):
    """Hoop-stress wall thickness t = P r SF / sigma_y(T) for a nozzle or duct wall."""
    from .materials import get_material
    m = get_material(material)
    sy = m.yield_at(T_wall)
    t = max(P_static * D / 2 * safety / max(sy, 1e6), min_t)
    return {"material": m.name, "T_wall_K": T_wall, "yield_MPa": sy / 1e6, "thickness_mm": t * 1e3,
            "over_temperature": T_wall > m.T_max}


def design_from_points(points, select="max", conv_half_angle=25.0, div_half_angle=10.0, A_in=None):
    """Nozzle design summary from a list of (label, engine point) pairs.

    For each point gives the throat/exit areas the cycle schedules, NPR, ideal area
    ratio and the gross thrust coefficient; then sizes the contour at the point with
    the largest throat (normally afterburner)."""
    rows = []
    for label, o in points:
        nz = o["nz"]
        ie = ideal_exit(o.get("P7", o.get("P64")), o.get("T7", o.get("T64")), o.get("far7", o.get("far64", 0.0)), o["P0"])
        rows.append({"point": label, "A8_m2": nz["A8"], "A9_m2": nz["A9"], "NPR": nz["NPR"], "choked": nz["choked"],
                     "M9": nz["M"], "AR_used": nz["ARused"], "AR_ideal": ie["AR_ideal"], "V9_m_s": nz["V"], "T9_K": nz["Ts"],
                     "P9_P0": nz["Ps"] / o["P0"]})
    big = max(rows, key=lambda r: r["A8_m2"]) if select == "max" else rows[0]
    geo = geometry(big["A8_m2"], max(big["A9_m2"], big["A8_m2"]), A_in, conv_half_angle, div_half_angle)
    return {"points": rows, "sized_at": big["point"], "geometry": geo,
            "A8_range_ratio": max(r["A8_m2"] for r in rows) / min(r["A8_m2"] for r in rows)}


def fixed_nozzle_penalty(engine, cond, A8_fixed_over_design, ab=0.0):
    """Run the engine with the nozzle throat held at ``A8_fixed_over_design`` x the design
    throat (a simple fixed nozzle) and report thrust and fan stall margin versus the
    scheduled (variable) nozzle."""
    from .engine import offdesign
    base = engine.rated(cond)
    var = base["o"] if ab == 0 else engine.with_afterburner(cond, ab, base)["o"]
    md_k8 = var["A8"] / engine.des["geo"]["A8"]
    trim = A8_fixed_over_design / md_k8
    c = dict(cond, A8_trim=trim, ab=ab)
    s = offdesign(base["T4"], c, engine.d, engine.des["geo"], base["s"]["x"])
    o = s["o"]
    smv, smf = engine.stall_margins(var), engine.stall_margins(o)
    return {"Fn_variable_N": var["Fn"], "Fn_fixed_N": o["Fn"], "thrust_change": o["Fn"] / var["Fn"] - 1,
            "fan_SM_variable": smv["fan"], "fan_SM_fixed": smf["fan"], "N1_fixed": o["N1"], "T5_fixed_K": o["T5"],
            "converged": s["err"] < 1e-6}
