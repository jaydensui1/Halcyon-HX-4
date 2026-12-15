"""Main combustor: sizing, loading, efficiency, stability, atomisation, liner
temperature, pressure loss and emissions for any operating point of the cycle.

Default geometry is the HX-4 lean-burn annular combustor taken from the 3-D model
in the design study (liner mean diameter 0.907 m, height 0.163 m, length 0.38 m and
casing annulus 0.812 m2 at the 1.674 m reference fan), scaled with the engine.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .chemistry import adiabatic_flame, ei_co_from_efficiency, ei_nox_p3t3
from .combustion import (blowout_limits, evaporation_time, flow_number, laminar_flame_speed,
                         min_ignition_energy, pressure_swirl_smd, _psr_tau_min)
from .fuels import get_fuel

THETA_99 = 73e6     # SI loading parameter for ~99 % combustion efficiency (design guideline)


@dataclass
class CombustorGeometry:
    D_mean: float = 0.907     # m, liner mean diameter
    h_liner: float = 0.163    # m, liner annulus height
    L_liner: float = 0.38     # m, liner length
    A_ref: float = 0.812      # m2, casing reference area
    D_ref: float = 0.265      # m, casing annulus height
    n_injectors: int = 20
    pz_volume_frac: float = 0.35   # primary-zone share of liner volume
    pz_air_frac: float = 0.30      # share of combustor air entering the primary zone
    film_effectiveness: float = 0.60
    dP_q_ref: float = 20.0         # liner pressure-loss factor  dP_liner / q_ref
    material: str = "SiC/SiC CMC"

    def scaled(self, s, n_injectors=None):
        return CombustorGeometry(self.D_mean * s, self.h_liner * s, self.L_liner * s, self.A_ref * s * s, self.D_ref * s,
                                 n_injectors or self.n_injectors, self.pz_volume_frac, self.pz_air_frac,
                                 self.film_effectiveness, self.dP_q_ref, self.material)

    @property
    def volume(self):
        return math.pi * self.D_mean * self.h_liner * self.L_liner


def loading_parameter(W3, T3, P3, geo: CombustorGeometry, phi_pz=1.0):
    """Lefebvre's combustion loading parameter theta = P3^1.75 A_ref D_ref^0.75 exp(T3/b) / W3 (SI)."""
    b = 245 * (1.39 + math.log(min(max(phi_pz, 0.6), 1.0))) if phi_pz < 1.03 else 170 * (2 - math.log(min(phi_pz, 1.9)))
    return P3 ** 1.75 * geo.A_ref * geo.D_ref ** 0.75 * math.exp(T3 / b) / W3


def efficiency_from_theta(theta):
    return 1 - math.exp(-4.6 * (max(theta, 1.0) / THETA_99) ** 0.9)


def size_for_pressure_loss(W3, T3, P3, dP_frac=0.045, dP_q=20.0, D_mean=None, L_over_h=2.3):
    """Reference area that gives a total combustor pressure loss ``dP_frac`` = dP/P3 with liner
    loss factor dP_q = dP/q_ref:  dP/P3 = (dP/q_ref) (R/2) (W3 sqrt(T3) / (A_ref P3))^2."""
    R = 287.05
    A_ref = W3 * math.sqrt(T3) / P3 * math.sqrt(dP_q * R / 2 / dP_frac)
    if D_mean is None:
        D_mean = 2.2 * math.sqrt(A_ref / math.pi)
    D_ref = A_ref / (math.pi * D_mean)
    h = 0.62 * D_ref
    return CombustorGeometry(D_mean=D_mean, h_liner=h, L_liner=L_over_h * h, A_ref=A_ref, D_ref=D_ref,
                             n_injectors=max(6, int(round(math.pi * D_mean / (1.6 * h)))), dP_q_ref=dP_q)


def analyse(point, geo: CombustorGeometry, fuel="Jet-A", fuel_dP_max=None, Wf_max=None, T_fuel_C=30.0, war=0.0):
    """Combustor analysis at a cycle operating point ``point`` (dict from the engine model:
    W3, T3, P3, T4, far4, Wf)."""
    f = get_fuel(fuel) if isinstance(fuel, str) else fuel
    W3, T3, P3, T4, Wf = point["W3"], point["T3"], point["P3"], point["T4"], point["Wf"]
    far = Wf / W3
    phi_overall = f.equivalence_ratio(far)
    phi_pz = min(phi_overall / geo.pz_air_frac, 3.0)
    R = 287.05
    rho3 = P3 / (R * T3)
    q_ref = 0.5 * (W3 / (rho3 * geo.A_ref)) ** 2 * rho3
    V_ref = W3 / (rho3 * geo.A_ref)
    dP_liner = geo.dP_q_ref * q_ref
    theta = loading_parameter(W3, T3, P3, geo, phi_pz)
    eta = efficiency_from_theta(theta)
    # residence times (hot gas density at mean temperature)
    Tm = 0.5 * (T3 + T4)
    tau_total = geo.volume * (P3 / (R * Tm)) / (W3 + Wf)
    T_pz = adiabatic_flame(f, phi=min(phi_pz, 1.0) if phi_pz <= 1 else phi_pz, T_air=T3, P=P3)["T_ad"]
    tau_pz = geo.volume * geo.pz_volume_frac * (P3 / (R * T_pz)) / (W3 * geo.pz_air_frac)
    # PSR stability: blow-out margin on residence time at the primary-zone mixture
    tau_bo = _psr_tau_min(min(max(phi_pz, 0.3), 2.5), T3, P3, f)
    lbo, rbo = blowout_limits(tau_pz, T3, P3, f)
    # lean blow-out in terms of overall fuel-air ratio
    far_lbo = f.far(lbo) * geo.pz_air_frac if lbo else None
    # pattern factor and hot streak (design guideline: PF ~0.25 at L/h 2.3, dP/q 20)
    LD = geo.L_liner / max(geo.h_liner, 1e-6)
    PF = 0.25 * math.sqrt(2.3 / LD) * math.sqrt(20.0 / geo.dP_q_ref)
    T_max = T4 + PF * (T4 - T3)
    T_gas_wall = T_pz if phi_pz < 1.2 else 0.5 * (T_pz + T4)
    T_wall = T_gas_wall - geo.film_effectiveness * (T_gas_wall - T3)
    # atomisation
    out_spray = {}
    if fuel_dP_max and Wf_max:
        dP = fuel_dP_max * (Wf / Wf_max) ** 2
        m_noz = Wf / geo.n_injectors
        smd = pressure_swirl_smd(m_noz, dP, rho3, f, T_fuel_C)
        t_evap = evaporation_time(smd, T_pz, P3, f)
        out_spray = {"fuel_dP_bar": dP / 1e5, "SMD_um": smd * 1e6, "evaporation_ms": t_evap * 1e3,
                     "evap_to_residence": t_evap / tau_pz, "flow_number_m2": flow_number(Wf_max / geo.n_injectors, fuel_dP_max, f.density),
                     "atomisation_ok": dP >= 0.7e5 and smd < 80e-6}
    ei_nox = ei_nox_p3t3(P3, T3, war)
    ei_co, ei_hc = ei_co_from_efficiency(eta, f.LHV)
    return {
        "phi_overall": phi_overall, "phi_primary": phi_pz, "theta": theta, "eta_theta": eta,
        "V_ref_m_s": V_ref, "q_ref_Pa": q_ref, "dP_liner_frac": dP_liner / P3, "tau_total_ms": tau_total * 1e3,
        "tau_primary_ms": tau_pz * 1e3, "tau_blowout_ms": tau_bo * 1e3, "stability_margin": tau_pz / tau_bo,
        "phi_LBO": lbo, "phi_RBO": rbo, "far_LBO_overall": far_lbo, "T_primary_K": T_pz, "pattern_factor": PF,
        "T_hot_streak_K": T_max, "T_liner_K": T_wall, "EI_NOx": ei_nox, "EI_CO": ei_co, "EI_HC": ei_hc,
        "NOx_g_s": ei_nox * Wf, "heat_release_MW": Wf * f.LHV * eta / 1e6,
        "heat_release_density_MW_m3_atm": Wf * f.LHV / 1e6 / (geo.volume * P3 / 101325.0), **out_spray,
    }


def ignition_analysis(W_air, T_air, P_air, far, geo: CombustorGeometry, fuel="Jet-A", smd=60e-6, igniter_J=2.0):
    """Light-off at start/relight: primary-zone velocity, flame speed and spark energy margin."""
    f = get_fuel(fuel) if isinstance(fuel, str) else fuel
    phi_pz = f.equivalence_ratio(far) / geo.pz_air_frac
    rho = P_air / (287.05 * T_air)
    V_pz = W_air * geo.pz_air_frac / (rho * math.pi * geo.D_mean * geo.h_liner)
    SL = laminar_flame_speed(min(max(phi_pz, 0.4), 1.6), T_air, P_air, f)
    mie = min_ignition_energy(min(max(phi_pz, 0.5), 1.4), T_air, P_air, f, smd=smd)
    # delivered energy to the kernel ~ 10-20 % for surface-discharge igniters
    delivered = 0.15 * igniter_J
    return {"phi_primary": phi_pz, "V_primary_m_s": V_pz, "S_L_m_s": SL, "MIE_J": mie, "igniter_J": igniter_J,
            "energy_margin": delivered / mie, "lightoff_likely": delivered > mie and 0.5 <= phi_pz <= 2.0}


def design_for_engine(o_max, o_idle, fuel="Jet-A", dP_frac=0.03, L_over_h=3.5, pz_options=(0.20, 0.22, 0.25, 0.28, 0.30),
                      phi_pz_max=1.5, decel_ratio=0.55, material="Hastelloy X"):
    """Size a combustor for an engine and pick the primary-zone air share.

    The casing reference area comes from the allowed pressure loss (a low loss gives a big,
    slow, efficient combustor; at least ~3 % is needed for liner-jet mixing).  The primary-zone
    air share is chosen to maximise the weaker of the idle and maximum-power blow-out margins,
    while keeping the take-off primary zone below ``phi_pz_max`` (smoke) and letting the
    deceleration schedule cut fuel to ``decel_ratio`` without lean blow-out.
    """
    from .stability import min_decel_ratio
    base = size_for_pressure_loss(o_max["W3"], o_max["T3"], o_max["P3"], dP_frac=dP_frac, L_over_h=L_over_h)
    base.material = material
    rows, best = [], None
    for pz in pz_options:
        g = CombustorGeometry(**{**base.__dict__, "pz_air_frac": pz})
        a_i, a_m = analyse(o_idle, g, fuel), analyse(o_max, g, fuel)
        row = {"pz_air_frac": pz, "phi_pz_max": a_m["phi_primary"], "phi_pz_idle": a_i["phi_primary"], "stab_idle": a_i["stability_margin"],
               "stab_max": a_m["stability_margin"], "eta_idle": a_i["eta_theta"], "eta_max": a_m["eta_theta"]}
        row["ok"] = a_m["phi_primary"] <= phi_pz_max
        if row["ok"]:
            row["decel_min_ratio"] = min_decel_ratio(o_idle, g, fuel)
            row["ok"] = row["decel_min_ratio"] <= decel_ratio
        rows.append(row)
        score = min(row["stab_idle"], row["stab_max"])
        if row["ok"] and (best is None or score > best[0]):
            best = (score, g)
    geo = best[1] if best else CombustorGeometry(**{**base.__dict__, "pz_air_frac": pz_options[len(pz_options) // 2]})
    return geo, rows
