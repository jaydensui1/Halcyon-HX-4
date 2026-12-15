"""Combustion physics shared by the main combustor and the afterburner.

* laminar flame speed of kerosene-type fuels against equivalence ratio,
  temperature and pressure (fit to Jet-A data: Kumar & Sung 2007; Vukadinovic 2013);
* one-step global kinetics (Westbrook & Dryer 1981, n-decane surrogate) and a
  perfectly-stirred-reactor (PSR) blow-out model giving the classical stability loop;
* spray atomisation (Lefebvre pressure-swirl SMD correlation) and droplet evaporation;
* minimum ignition energy estimate.

All of these are design-level correlations with a typical accuracy of 20-50 %.
They rank options and show margins; the build must still be proven by test.
"""
from __future__ import annotations

import math

from .chemistry import adiabatic_flame
from .fuels import Fuel, get_fuel

RU = 8.314462618


def laminar_flame_speed(phi, T_u=300.0, P=101325.0, fuel="Jet-A", dilution_T_ad_ratio=1.0):
    """Laminar burning velocity, m/s.

    Kerosene: S_L0(phi) at 400 K, 1 atm = 0.65 exp(-6 (phi-1.05)^2) (fit to Jet-A data),
    temperature exponent 1.8, pressure exponent -0.25. Other fuels scale by their peak speed.
    ``dilution_T_ad_ratio`` (T_ad,vitiated / T_ad,air) corrects for vitiated (oxygen-depleted)
    air with an activation temperature of 20,000 K."""
    f = get_fuel(fuel) if isinstance(fuel, str) else fuel
    peak = {"Propane": 0.43 * 1.25, "Methane": 0.38 * 1.25, "Hydrogen": 2.9 * 1.25, "Ethanol": 0.48 * 1.25,
            "Methanol": 0.50 * 1.25}.get(f.name, 0.65)
    phi_pk = {"Hydrogen": 1.7, "Methane": 1.05}.get(f.name, 1.05)
    width = 1.2 if f.name == "Hydrogen" else 6.0
    SL0 = peak * math.exp(-width * (phi - phi_pk) ** 2)
    SL = SL0 * (T_u / 400.0) ** 1.8 * (P / 101325.0) ** -0.25
    if dilution_T_ad_ratio != 1.0:
        Tref = 2300.0
        SL *= math.exp(-10000.0 * (1 / (Tref * dilution_T_ad_ratio) - 1 / Tref))
    return max(SL, 1e-4)


def thermal_diffusivity(T, P):
    """Air thermal diffusivity alpha = k / (rho cp), m2/s."""
    k = 0.0241 * (T / 273.15) ** 0.81
    rho = P / (287.05 * T)
    return k / (rho * 1005.0 * (1 + 1e-4 * (T - 300)))


# ----------------------------------------------------------------- PSR stability loop
WD = {"A": 3.8e11, "Ea": 30000 * 4.184, "a": 0.25, "b": 1.5}   # cm-mol-s, n-decane one-step


def _psr_tau_min(phi, T_in, P, fuel: Fuel, T_ad=None):
    """Shortest residence time (s) at which a PSR at (phi, T_in, P) still burns."""
    if T_ad is None:
        T_ad = adiabatic_flame(fuel, phi=phi, T_air=T_in, P=P, T_fuel=T_in)["T_ad"]
    far = fuel.far(phi)
    Yf0 = far / (1 + far)
    Yo0 = 0.233 / (1 + far)
    mw_f = fuel.MW
    nu_o2 = fuel.C + fuel.H / 4 - fuel.O / 2
    best = float("inf")
    for i in range(1, 60):
        eps = i / 60.0 * min(1.0, 1.0 / phi)       # fraction of fuel burnt (limited by O2 when rich)
        T = T_in + eps * phi * (T_ad - T_in) / min(phi, 1.0) if phi > 1 else T_in + eps * (T_ad - T_in)
        T = min(T, T_ad)
        rho = P / (287.05 * T) * 1e-3           # g/cm3
        Yf = Yf0 * (1 - eps)
        Yo = max(Yo0 - eps * Yf0 * nu_o2 * 32.0 / mw_f, 1e-9)
        cf = rho * Yf / mw_f                      # mol/cm3
        co = rho * Yo / 32.0
        w = WD["A"] * math.exp(-WD["Ea"] / (RU * T)) * cf ** WD["a"] * co ** WD["b"]   # mol/cm3/s
        tau = eps * Yf0 * rho / (w * mw_f)
        best = min(best, tau)
    return best


def stability_loop(T_in, P, fuel="Jet-A", phis=None):
    """Blow-out residence time against equivalence ratio (the 'stability loop').
    Returns list of (phi, tau_min_s)."""
    f = get_fuel(fuel) if isinstance(fuel, str) else fuel
    phis = phis or [0.35, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.4, 1.6, 1.8, 2.0]
    return [(p, _psr_tau_min(p, T_in, P, f)) for p in phis]


def blowout_limits(tau, T_in, P, fuel="Jet-A"):
    """Lean and rich blow-out equivalence ratios for a zone with residence time ``tau`` (s)."""
    f = get_fuel(fuel) if isinstance(fuel, str) else fuel

    def margin(p):
        return math.log(tau / _psr_tau_min(p, T_in, P, f))

    grid = [0.6, 0.7, 0.8, 0.9, 1.0, 1.1]
    centre = max(grid, key=margin)
    if margin(centre) < 0:
        return None, None
    lo, hi = 0.15, centre
    if margin(lo) > 0:
        lean = lo
    else:
        for _ in range(30):
            m = 0.5 * (lo + hi)
            if margin(m) > 0:
                hi = m
            else:
                lo = m
        lean = 0.5 * (lo + hi)
    lo, hi = centre, 4.0
    if margin(hi) > 0:
        rich = hi
    else:
        for _ in range(30):
            m = 0.5 * (lo + hi)
            if margin(m) > 0:
                lo = m
            else:
                hi = m
        rich = 0.5 * (lo + hi)
    return lean, rich


# ----------------------------------------------------------------- sprays
def pressure_swirl_smd(m_dot_per_nozzle, dP, rho_air, fuel="Jet-A", T_fuel_C=20.0):
    """Sauter mean diameter (m) of a simplex pressure-swirl atomiser (Lefebvre 1987):
    SMD = 2.25 sigma^0.25 mu^0.25 m^0.25 dP^-0.5 rho_A^-0.25 (SI)."""
    from .fuels import viscosity_at
    f = get_fuel(fuel) if isinstance(fuel, str) else fuel
    nu = viscosity_at(f, T_fuel_C) or 1.5
    mu = nu * 1e-6 * f.density
    dP = max(dP, 1.0)
    return 2.25 * f.surface_tension ** 0.25 * mu ** 0.25 * m_dot_per_nozzle ** 0.25 * dP ** -0.5 * rho_air ** -0.25


def flow_number(m_dot, dP, rho_fuel):
    """Atomiser flow number FN = m / sqrt(dP rho) (SI: m2)."""
    return m_dot / math.sqrt(max(dP, 1.0) * rho_fuel)


def evaporation_time(d0, T_gas, P, fuel="Jet-A"):
    """d2-law evaporation time (s) of a droplet of diameter d0 (m) in hot air."""
    f = get_fuel(fuel) if isinstance(fuel, str) else fuel
    Tb = 273.15 + (f.boil_C[0] + f.boil_C[1]) / 2
    cpg = 1150.0
    B = cpg * max(T_gas - Tb, 1.0) / f.h_vap
    kg = 0.0241 * ((T_gas + Tb) / 2 / 273.15) ** 0.81
    lam = 8 * kg / (f.density * cpg) * math.log(1 + B)
    return d0 * d0 / lam


def min_ignition_energy(phi, T, P, fuel="Jet-A", smd=None):
    """Minimum spark ignition energy (J). Gas phase: E = rho cp dT (pi/6) d_q^3 with quenching
    distance d_q = 10 alpha / S_L. For sprays (smd given) the quenching distance grows with drop
    size (Ballal & Lefebvre): d_q^2 = d_q,gas^2 + rho_L smd^2 / (rho_g phi ln(1+B))."""
    f = get_fuel(fuel) if isinstance(fuel, str) else fuel
    SL = laminar_flame_speed(phi, T, P, f)
    a = thermal_diffusivity(T, P)
    dq = 10 * a / SL
    if smd:
        Tb = 273.15 + (f.boil_C[0] + f.boil_C[1]) / 2
        B = max(1150.0 * max(T - Tb, 0.0) / f.h_vap, 0.0) + 0.3   # transfer number (cold air: vapour-limited)
        rho_g = P / (287.05 * T)
        dq = math.sqrt(dq ** 2 + f.density / rho_g * smd ** 2 / (max(phi, 0.1) * math.log(1 + B)))
    T_ad = adiabatic_flame(f, phi=phi, T_air=T, P=P)["T_ad"]
    rho = P / (287.05 * T)
    return rho * 1100.0 * (T_ad - T) * math.pi / 6 * dq ** 3
