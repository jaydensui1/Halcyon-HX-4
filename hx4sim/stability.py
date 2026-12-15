"""Engine stability analyses.

* compressor / fan surge-margin stack-up (SAE AIR1419-style): available margin
  on the working line against the sum of destabilising effects;
* transient working-line excursion during accelerations (choked turbine:
  PR rises with sqrt(T4/T4_ss) at constant corrected flow);
* combustor lean blow-out during decelerations;
* afterburner light-off back-pressure and blow-off;
* thermo-acoustic (combustion instability) screening with an n-tau model;
* rotor-dynamic critical-speed margin.
"""
from __future__ import annotations

import math

from .combustion import blowout_limits
from .fuels import get_fuel

# typical stack-up items (fraction of PR), random (root-sum-square) and systematic (added)
STACKUP_FLIGHT = {
    "random": {"production scatter": 0.025, "control tolerance": 0.015, "measurement / build": 0.01},
    "systematic": {"deterioration": 0.03, "Reynolds number at altitude": 0.02, "inlet distortion (supersonic)": 0.05,
                   "transient (accel)": 0.06, "afterburner light-off pulse": 0.03},
}
STACKUP_GROUND_MODEL = {
    "random": {"production scatter (hand-built)": 0.04, "control tolerance": 0.02, "measurement / build": 0.015},
    "systematic": {"deterioration (rubs, erosion)": 0.03, "Reynolds number (small engine)": 0.02,
                   "bellmouth inlet distortion": 0.01, "transient (accel)": 0.06, "afterburner light-off pulse": 0.04},
}


def stackup(items=None, transient=None):
    items = items or STACKUP_FLIGHT
    sys_items = dict(items["systematic"])
    if transient is not None:
        sys_items = {k: (transient if k.startswith("transient") else v) for k, v in sys_items.items()}
    rnd = math.sqrt(sum(v * v for v in items["random"].values()))
    tot = rnd + sum(sys_items.values())
    return {"random_rss": rnd, "systematic": sys_items, "required": tot}


def transient_sm(SM_ss, T4_ratio):
    """Working-line rise during acceleration with T4 = T4_ratio x steady T4 at the same corrected
    flow (choked HP turbine): PR_tr = PR_ss sqrt(T4_ratio)."""
    return (1 + SM_ss) / math.sqrt(T4_ratio) - 1


def max_accel_T4_ratio(SM_ss, SM_keep):
    """Largest T4 overshoot ratio that keeps a surge margin of SM_keep."""
    return ((1 + SM_ss) / (1 + SM_keep)) ** 2


def decel_lbo(point, geo, fuel="Jet-A", Wf_ratio=0.5):
    """Lean blow-out risk when fuel is cut to Wf_ratio x steady flow at constant airflow (decel).
    Returns the primary-zone equivalence ratio after the cut and the PSR lean limit."""
    f = get_fuel(fuel) if isinstance(fuel, str) else fuel
    far = point["Wf"] * Wf_ratio / point["W3"]
    phi_pz = f.equivalence_ratio(far) / geo.pz_air_frac
    R = 287.05
    tau_pz = geo.volume * geo.pz_volume_frac * (point["P3"] / (R * point["T3"] * 2.5)) / (point["W3"] * geo.pz_air_frac)
    lean, _ = blowout_limits(tau_pz, point["T3"], point["P3"], f)
    return {"phi_pz_after_cut": phi_pz, "phi_LBO": lean, "margin": (phi_pz / lean) if lean else 0.0,
            "safe": bool(lean) and phi_pz > 1.2 * lean}


def min_decel_ratio(point, geo, fuel="Jet-A", keep=1.25):
    """Smallest Wf/Wf_ss ratio allowed in a deceleration (keeps phi_pz >= keep x phi_LBO)."""
    lo, hi = 0.05, 1.0
    for _ in range(12):
        m = 0.5 * (lo + hi)
        r = decel_lbo(point, geo, fuel, m)
        if r["phi_LBO"] and r["phi_pz_after_cut"] >= keep * r["phi_LBO"]:
            hi = m
        else:
            lo = m
    return hi


def thermoacoustic_screen(geo, point, flame_length_frac=0.4):
    """n-tau screening: a combustor acoustic mode is driven when the heat-release delay tau
    puts heat release in phase with pressure (Rayleigh): risk ~ max(0, cos(2 pi f tau))."""
    T = 0.5 * (point["T3"] + point["T4"])
    c = math.sqrt(1.33 * 287.05 * T)
    rho = point["P3"] / (287.05 * T)
    U = point["W3"] / (rho * math.pi * geo.D_mean * geo.h_liner)
    tau = flame_length_frac * geo.L_liner / max(U, 0.1)
    modes = {"1L (longitudinal)": c / (2 * geo.L_liner), "1C (circumferential)": c / (math.pi * geo.D_mean),
             "1R (radial)": c / (2 * geo.h_liner)}
    out = []
    for name, f in modes.items():
        g = math.cos(2 * math.pi * f * tau)
        out.append({"mode": name, "f_Hz": f, "tau_ms": tau * 1e3, "rayleigh_index": g, "risk": "watch" if g > 0.5 else "low"})
    return out


def surge_margin_check(points, required):
    """Available vs required margin for a list of (label, SM) pairs."""
    return [{"point": lab, "SM_available": sm, "SM_required": required, "margin": sm - required, "ok": sm >= required}
            for lab, sm in points]
