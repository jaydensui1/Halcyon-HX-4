"""Afterburner (augmentor) design and stability.

* duct sizing at the flame-holder Mach number;
* V-gutter flame holders: blockage, count, drag (dry pressure loss);
* Rayleigh (heat-addition) total-pressure loss;
* blow-off: Zukoski-Marble characteristic-time criterion with vitiated-air
  flame speed;
* combustion length and efficiency;
* acoustic modes: screech (transverse) and rumble/buzz (longitudinal), compared
  with the gutter vortex-shedding frequency;
* screech-liner (perforated Helmholtz) sizing;
* light-off sequence checks: nozzle-throat opening needed to hold the fan
  operating line (A8 ~ sqrt(T7)).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .chemistry import adiabatic_flame
from .combustion import laminar_flame_speed, thermal_diffusivity
from .fuels import get_fuel
from .gasdyn import ffun
from .thermo import R_AIR as R, gamma


@dataclass
class AfterburnerDesign:
    M_holder: float = 0.22          # Mach number at the flame holder plane
    blockage: float = 0.35          # flame-holder blockage
    gutter_width: float | None = None   # m, V-gutter width (default: 6 % of duct diameter)
    gutter_angle_deg: float = 30.0  # V-gutter half angle
    L_over_D: float = 2.0           # combustion length to duct diameter
    n_rings: int = 2


def duct_area(W, Tt, Pt, far, M):
    g = gamma(Tt * 0.97, far)
    return W * math.sqrt(Tt) / (Pt * ffun(M, g))


def rayleigh_pt_ratio(M1, T_ratio, g=1.3):
    """Total-pressure ratio across constant-area heat addition with total-temperature ratio T_ratio."""
    def TtTts(M):
        return (g + 1) * M * M * (2 + (g - 1) * M * M) / (1 + g * M * M) ** 2

    def PtPts(M):
        return (g + 1) / (1 + g * M * M) * ((2 + (g - 1) * M * M) / (g + 1)) ** (g / (g - 1))

    target = TtTts(M1) * T_ratio
    if target >= 1:
        return None, 1.0   # thermal choking
    lo, hi = M1, 1.0
    for _ in range(60):
        m = 0.5 * (lo + hi)
        if TtTts(m) < target:
            lo = m
        else:
            hi = m
    M2 = 0.5 * (lo + hi)
    return PtPts(M2) / PtPts(M1), M2


def analyse(o, design: AfterburnerDesign = AfterburnerDesign(), fuel="Jet-A", T7=None):
    """Afterburner analysis for an engine operating point ``o`` (needs mixed-out W64, T64, P64, far64)."""
    f = get_fuel(fuel) if isinstance(fuel, str) else fuel
    W, Tt, Pt, far = o["W64"], o["T64"], o["P64"], o["far64"]
    T7 = T7 or (o.get("T7") if o.get("ab", 0) > 0 else 2000.0)
    A = duct_area(W, Tt, Pt, far, design.M_holder)
    D = math.sqrt(4 * A / math.pi)
    g = gamma(Tt, far)
    Ts = Tt / (1 + 0.5 * (g - 1) * design.M_holder ** 2)
    Ps = Pt * (Ts / Tt) ** (g / (g - 1))
    V = design.M_holder * math.sqrt(g * R * Ts)
    c = math.sqrt(g * R * Ts)
    # gutter geometry
    w = design.gutter_width or min(0.06 * D, 0.05)
    circ = design.blockage * A / w            # total gutter length needed
    rings = max(1, design.n_rings)
    # oxygen left in the core-mixed flow and the afterburner equivalence ratio
    phi_core = f.equivalence_ratio(far)
    o2_frac = 0.2095 * max(1 - phi_core, 0.0)
    far7 = o.get("far7", far) if o.get("ab", 0) > 0 else None
    # gutter-lip velocity (accelerates past the blockage)
    V_lip = V / (1 - design.blockage)
    # local equivalence ratio at the gutters: spray bars put ~1.1 x mean fuel into the shear layer
    phi_ab = f.equivalence_ratio(far7) if far7 else 1.0
    phi_local = min(1.1 * phi_ab, 1.3)
    # vitiated-air flame speed: correct by adiabatic-temperature ratio with the depleted oxygen
    T_ad_air = adiabatic_flame(f, phi=max(min(phi_local, 1.2), 0.5), T_air=Ts, P=Ps)["T_ad"]
    T_ad_vit = Ts + (T_ad_air - Ts) * min(1.0, (1 - phi_core))
    SL = laminar_flame_speed(max(min(phi_local, 1.4), 0.5), Ts, Ps, f, dilution_T_ad_ratio=T_ad_vit / T_ad_air)
    alpha = thermal_diffusivity(Ts, Ps)
    tau_chem = 3.0 * alpha / SL ** 2
    L_r = 4.0 * w
    V_blowoff = L_r / tau_chem
    # pressure losses
    Cd_gutter = 1.0 + 0.8 * math.sin(math.radians(design.gutter_angle_deg))
    dP_dry = 0.5 * g * design.M_holder ** 2 * Cd_gutter * design.blockage / (1 - design.blockage) ** 2
    T_ratio = T7 / Tt
    pt_ray, M_exit = rayleigh_pt_ratio(design.M_holder, T_ratio, g)
    # combustion length and efficiency: flame spreads ~ 0.1 rad from each lip; turbulent completion
    L = design.L_over_D * D
    eta = 1 - math.exp(-2.2 * design.L_over_D * (1.5 / max(design.M_holder / 0.22, 0.5)))
    # acoustics at the hot (burning) mean temperature
    c_hot = math.sqrt(1.3 * R * 0.5 * (Ts + T7))
    f_screech_1T = 1.841 * c_hot / (math.pi * D)
    f_screech_1R = 3.832 * c_hot / (math.pi * D)
    f_rumble = c_hot / (4 * (L + 0.5 * D))
    f_shed = 0.26 * V_lip / w
    near = [name for name, fr in (("1T screech", f_screech_1T), ("1R screech", f_screech_1R)) if abs(f_shed / fr - 1) < 0.15]
    # screech liner: perforated sheet (holes 1.5 mm, sheet 1.0 mm) over a cavity, Helmholtz-tuned to the
    # 1T mode: f = c/(2 pi) sqrt(porosity / (L_cav t_eff)). Cavity depth limited to 8 % of the duct radius.
    dh, t = 1.5e-3, 1.0e-3
    L_cav = min(0.08 * D / 2, 0.05)
    k = 2 * math.pi * f_screech_1T / c_hot
    sigma = L_cav * k * k * (t + 0.8 * dh)
    return {
        "duct_area_m2": A, "duct_diameter_m": D, "V_holder_m_s": V, "V_lip_m_s": V_lip, "gutter_width_m": w,
        "gutter_total_length_m": circ, "rings": rings, "core_phi": phi_core, "O2_mole_frac_vitiated": o2_frac,
        "phi_ab_local": phi_local, "S_L_vitiated_m_s": SL, "tau_chem_ms": tau_chem * 1e3, "V_blowoff_m_s": V_blowoff,
        "blowoff_margin": V_blowoff / V_lip, "stable": V_blowoff / V_lip > 1.3,
        "dP_dry_frac": dP_dry, "Pt_ratio_heat_addition": pt_ray, "thermal_choke": pt_ray is None, "M_exit_heat": M_exit,
        "combustion_length_m": L, "eta_ab_est": eta, "f_screech_1T_Hz": f_screech_1T, "f_screech_1R_Hz": f_screech_1R,
        "f_rumble_Hz": f_rumble, "f_vortex_shedding_Hz": f_shed, "acoustic_coincidence": near,
        "screech_liner": {"porosity": sigma, "hole_mm": dh * 1e3, "sheet_mm": t * 1e3, "cavity_depth_mm": L_cav * 1e3,
                          "tuned_Hz": f_screech_1T, "practical": 0.005 <= sigma <= 0.12,
                          "note": "porosity below 0.5 %: use quarter-wave tubes or a deeper cavity" if sigma < 0.005 else ""},
        "A8_opening_ratio": math.sqrt(T7 / Tt) * (1 + (far7 or far) - far) if far7 else math.sqrt(T7 / Tt),
    }


def light_off_schedule(o_dry, o_wet, steps=6, ramp_s=2.0):
    """Afterburner light sequence: zone-by-zone fuel ramp with nozzle throat leading the fuel.

    Returns the time history of the commanded T7, A8 and fuel flow; the nozzle opens to the
    fully-lit sqrt(T7) area before main-zone fuel arrives so the fan never sees back-pressure."""
    T64, T7 = o_dry["T64"], o_wet["T7"]
    A8d, A8w = o_dry["A8"], o_wet["A8"]
    Wd, Ww = 0.0, o_wet["Wfab"]
    hist = []
    for k in range(steps + 1):
        t = ramp_s * k / steps
        frac = k / steps
        T = T64 + (T7 - T64) * frac
        A8_req = A8d * math.sqrt(T / T64) * (o_wet["W7"] / o_wet["W64"]) ** frac
        A8_cmd = min(A8w, A8_req * 1.03 + 0.0)   # 3 % lead
        hist.append({"t_s": t, "T7_K": T, "A8_m2": A8_cmd, "A8_required_m2": A8_req, "Wf_ab_kg_s": Wd + (Ww - Wd) * frac,
                     "zone": "pilot / torch ignition" if k == 0 else ("zone %d" % min(k, 5))})
    return hist
