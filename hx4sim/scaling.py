"""Scaling the HX-4 to a ground-test model.

Geometric similarity (linear scale s): flows, areas and thrust go with s^2, shaft
speeds with 1/s, tip speeds and blade stresses stay the same, weight goes with
about s^2.2 to s^3. What does *not* scale:

* Reynolds number falls with s -> higher profile losses (efficiency drops);
* tip clearances cannot shrink below what bearings and machining allow, so the
  clearance-to-blade-height ratio grows -> large efficiency losses on short blades;
* combustor loading parameter falls as s^0.75 -> lower combustion efficiency,
  shorter residence time, harder light-off;
* turbine cooling: film-cooled single-crystal blades and CMC liners are not
  available to a private builder, so T4 must come down to uncooled cast-alloy
  limits (about 1150-1250 K);
* noise: sound power falls with s^2 (-6 dB per halving) but frequencies rise as 1/s.

This module quantifies all of these and runs the scaled cycle so you can see
where the HX-4 cycle stops closing and what a buildable model delivers.
"""
from __future__ import annotations

import math

from .engine import HX4Engine, HX4_BASE, SLS, SolveError, solve_design, rated_point, offdesign, tsfc
from .materials import get_material
from .structures import meanline_stages

RE_EXPONENT = 0.2
RE_UNSCALABLE = 0.3


def reynolds_factor(s):
    """(1 - eta) multiplier for a scale s (Moody/Wassell form)."""
    return RE_UNSCALABLE + (1 - RE_UNSCALABLE) * (1 / max(s, 1e-3)) ** RE_EXPONENT


def clearance_penalty(h_full, s, clearance_min_mm, k=2.0, ratio_full=0.005):
    """Efficiency loss from tip clearance: d_eta = -k (c/h - c_full/h_full)."""
    h = h_full * s
    c = max(ratio_full * h_full * s, clearance_min_mm * 1e-3)
    return -k * (c / h - ratio_full), c / h, h


def small_engine_params(full: HX4Engine, s, clearance_min_mm=0.25, cooled=False, turbine_material="Inconel 713C",
                        liner_material="Hastelloy X", keep_T4=False):
    """Component parameters for an HX-4 model at linear scale ``s`` (1 = full size).

    Returns (params, notes) where params can be passed to :class:`HX4Engine`."""
    d = dict(full.d)
    o = full.des["o"]
    stages = {st.name: st for st in meanline_stages(o, full)}
    notes = {}
    fr = reynolds_factor(s)
    notes["reynolds_loss_multiplier"] = fr
    pen = {}
    for key, stage, k in (("eta_f", "Fan stage 1", 2.0), ("eta_fc", "Fan stage 2", 2.0), ("eta_c", "HPC stage 8", 2.0),
                          ("eta_t", "HPT rotor", 1.5), ("eta_tl", "LPT stage 2", 1.5)):
        st = stages[stage]
        de, cr, hgt = clearance_penalty(st.height, s, clearance_min_mm, k)
        eta = 1 - (1 - d[key]) * fr + de
        pen[key] = {"eta_full": full.d[key], "eta_model": eta, "blade_height_mm": hgt * 1e3, "clearance_to_height": cr}
        d[key] = max(eta, 0.40)
    notes["components"] = pen
    # combustor loading: theta ~ s^0.75 relative to full scale
    from .combustor import CombustorGeometry, efficiency_from_theta, loading_parameter
    geo_full = CombustorGeometry().scaled(full.des["geo"]["S"])
    th_full = loading_parameter(o["W3"], o["T3"], o["P3"], geo_full)
    th = th_full * s ** 0.75
    # judge the combustor at a low-power point (idle-like loading at 1/6 of design pressure)
    th_idle = th * (1 / 6) ** 1.75 * 3
    eta_idle = efficiency_from_theta(th_idle)
    d["eta_cc_scale"] = min(1.0, efficiency_from_theta(th))
    notes["combustor"] = {"theta_design": th, "eta_design": d["eta_cc_scale"], "theta_low_power": th_idle, "eta_low_power": eta_idle}
    if not cooled:
        mat = get_material(turbine_material)
        T4lim = mat.T_max - 25.0
        d.update(c_ngv=0.0, c_r1=0.0, c_lpt=0.0, cca_eff=0.0)
        if not keep_T4:
            d["T4"] = min(d["T4"], T4lim - 60)
        d["T4max_to"] = min(d["T4max_to"], T4lim)
        d["T4max_cr"] = min(d["T4max_cr"], T4lim)
        notes["turbine"] = f"uncooled {mat.name}: T4 limit {T4lim:.0f} K, design T4 {d['T4']:.0f} K"
    d["N1ref"] = full.d["N1ref"]
    d["N2ref"] = full.d["N2ref"]
    return d, notes


def build_scaled(full: HX4Engine, s, **kw):
    """Solve the HX-4 cycle at scale s with small-engine penalties. Returns (engine, notes).
    Raises SolveError if the cycle no longer closes."""
    d, notes = small_engine_params(full, s, **kw)
    W2 = full.des["W2"] * s * s
    des = solve_design(d, W2=W2)
    if des["err"] > 1e-6:
        raise SolveError(f"the mixer cannot balance: at T4 {d['T4']:.0f} K with these component efficiencies the core "
                         f"cannot drive fan PR {d['FPR']:.2f} at OPR {d['OPR']:.1f} (bypass ratio collapses to zero). "
                         "Re-optimise FPR/OPR for this scale (hx4sim.optimize.model_cycle)")
    eng = HX4Engine(d, design=des)
    return eng, notes


def mass_estimate(full: HX4Engine, s):
    """Bare-engine mass (kg) from the design study's weight scaling (4455 kg at W2c 405.1 kg/s, ^1.1)
    with a minimum-gauge floor for small engines."""
    W2c = full.des["geo"]["W2c_ref"] * s * s
    m_bare = 4455 * (W2c / 405.1) ** 1.1 * 1.065
    m_ab = 0.07 * m_bare if full.d.get("ab_fit") else 0.0
    return m_bare + m_ab


def cost_estimate(s, mass_kg, n_bladed_rows=26, shop_rate=120.0, mat_usd_per_kg=60.0, buy_to_fly=4.0):
    """Order-of-magnitude build cost in USD (machining + material + accessories + test stand).
    Not a quote: use it to compare scales and configurations."""
    hours = n_bladed_rows * (40 + 400 * s) + 300 + 2000 * s
    machining = hours * shop_rate
    material = mass_kg * mat_usd_per_kg * buy_to_fly
    accessories = 8000 + 60000 * s ** 1.5      # bearings, ECU, pumps, starter, ignition, instrumentation
    stand = 6000 + 150000 * s ** 2             # thrust stand, fuel system, safety
    total = machining + material + accessories + stand
    return {"machining_hours": hours, "machining_usd": machining, "material_usd": material, "accessories_usd": accessories,
            "test_stand_usd": stand, "total_usd": total, "range_usd": (0.6 * total, 1.8 * total)}


def scale_study(full: HX4Engine = None, scales=(1.0, 0.5, 0.3, 0.2, 0.1, 0.07, 0.05), clearance_min_mm=0.25, with_ab=True):
    """Performance and feasibility of the HX-4 at several linear scales (sea-level static, ISA)."""
    full = full or HX4Engine({"ab_fit": True})
    rows = []
    for s in scales:
        row = {"scale": s, "fan_diameter_m": full.fan_diameter * s, "pod_length_m": 12.6 * full.des["geo"]["S"] * s,
               "N1_rpm": full.N1_rpm_100 / s, "N2_rpm": full.N2_rpm_100 / s}
        try:
            if s == 1.0:
                eng, notes = full, {"components": {}, "combustor": {}}
            else:
                eng, notes = build_scaled(full, s, clearance_min_mm=clearance_min_mm)
            c = dict(SLS, noEj=True, geometry="max-thrust")
            r = eng.rated(c, "takeoff")
            o = r["o"]
            row.update(closes=o["Fn"] / o["W2"] > 150.0, W2_kg_s=o["W2"], Fn_dry_N=o["Fn"], Wf_dry_kg_s=o["Wf"], tsfc_dry=tsfc(o), T4_K=r["T4"],
                       limit=r["limit"], OPR=o["OPR"], T5_K=o["T5"])
            if with_ab and eng.d.get("ab_fit"):
                w = eng.with_afterburner(c, 1.0, r)["o"]
                row.update(Fn_ab_N=w["Fn"], Wf_ab_kg_s=w["WfT"], tsfc_ab=tsfc(w))
            comp = notes.get("components", {})
            row["eta_c"] = eng.d["eta_c"]
            row["eta_t"] = eng.d["eta_t"]
            row["hpc_exit_blade_mm"] = comp.get("eta_c", {}).get("blade_height_mm")
            row["hpc_clearance_ratio"] = comp.get("eta_c", {}).get("clearance_to_height")
            row["eta_cc"] = eng.d.get("eta_cc_scale", 1.0)
            if not row["closes"]:
                row["reason"] = "cycle solves but produces almost no net thrust (component losses too high)"
        except (SolveError, ValueError, ZeroDivisionError, OverflowError) as exc:
            row.update(closes=False, reason=str(exc))
        m = mass_estimate(full, s)
        row["mass_kg"] = m
        row["cost"] = cost_estimate(s, m)
        rows.append(row)
    return rows


def thrust_class(Fn):
    """Plain-language comparison for a thrust level."""
    kN = Fn / 1e3
    if kN > 300:
        return "large airliner engine class (GE90 / GE9X)"
    if kN > 100:
        return "fighter / narrow-body airliner engine class (F110, CFM56)"
    if kN > 20:
        return "business-jet / trainer engine class"
    if kN > 2:
        return "small cruise-missile / large UAV engine class"
    if kN > 0.4:
        return "large model / small UAV turbine class (P400-P550)"
    return "hobby model-turbine class (P100-P300)"
