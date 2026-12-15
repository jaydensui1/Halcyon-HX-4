"""Combustion chemistry: chemical equilibrium of C-H-O-N-Ar gas mixtures,
adiabatic flame temperature, product composition, dissociation and emissions.

Thermodynamic data: GRI-Mech 3.0 NASA 7-coefficient polynomials (bundled in
``data/nasa7.json``). Equilibrium is found by Gibbs-energy minimisation with the
element-potential method of NASA CEA (Gordon & McBride, NASA RP-1311).
"""
from __future__ import annotations

import json
import math
import os
from functools import lru_cache

from .fuels import AIR_X, Fuel, get_fuel

RU = 8.314462618  # J/(mol K)
P_STD = 101325.0
SPECIES = ["N2", "O2", "AR", "CO2", "H2O", "CO", "H2", "OH", "H", "O", "NO"]
ELEMENTS = ["C", "H", "O", "N", "Ar"]
MW = {"N2": 28.0134, "O2": 31.9988, "AR": 39.948, "CO2": 44.0095, "H2O": 18.01528, "CO": 28.0101, "H2": 2.01588,
      "OH": 17.00734, "H": 1.00794, "O": 15.9994, "NO": 30.0061}


@lru_cache(maxsize=1)
def _data():
    with open(os.path.join(os.path.dirname(__file__), "data", "nasa7.json")) as f:
        raw = json.load(f)["species"]
    return raw


def _coeffs(sp, T):
    d = _data()[sp]
    return d["low"] if T < d["T"][1] else d["high"]


def cp_R(sp, T):
    a = _coeffs(sp, T)
    return a[0] + a[1] * T + a[2] * T ** 2 + a[3] * T ** 3 + a[4] * T ** 4


def h_RT(sp, T):
    a = _coeffs(sp, T)
    return a[0] + a[1] * T / 2 + a[2] * T ** 2 / 3 + a[3] * T ** 3 / 4 + a[4] * T ** 4 / 5 + a[5] / T


def s_R(sp, T):
    a = _coeffs(sp, T)
    return a[0] * math.log(T) + a[1] * T + a[2] * T ** 2 / 2 + a[3] * T ** 3 / 3 + a[4] * T ** 4 / 4 + a[6]


def g_RT(sp, T):
    return h_RT(sp, T) - s_R(sp, T)


def h_molar(sp, T):
    """Molar enthalpy including formation, J/mol."""
    return h_RT(sp, T) * RU * T


@lru_cache(maxsize=1)
def _A():
    comp = {s: _data()[s]["composition"] for s in SPECIES}
    return [[comp[s].get(e, 0) for s in SPECIES] for e in ELEMENTS]


def _solve(A, b):
    n = len(b)
    M = [list(A[i]) + [b[i]] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda i: abs(M[i][c]))
        M[c], M[p] = M[p], M[c]
        piv = M[c][c]
        if abs(piv) < 1e-300:
            piv = 1e-300
        for i in range(c + 1, n):
            f = M[i][c] / piv
            if f:
                for k in range(c, n + 1):
                    M[i][k] -= f * M[c][k]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        v = M[i][n] - sum(M[i][k] * x[k] for k in range(i + 1, n))
        x[i] = v / (M[i][i] if abs(M[i][i]) > 1e-300 else 1e-300)
    return x


def equilibrium_TP(b, T, P, n0=None, maxit=200):
    """Equilibrium composition (mol per kg) for element amounts ``b`` (mol/kg, order
    C,H,O,N,Ar) at temperature T (K) and pressure P (Pa)."""
    A = _A()
    ns = len(SPECIES)
    act = [i for i in range(len(ELEMENTS)) if b[i] > 1e-12]
    Ar = [A[i] for i in act]
    br = [b[i] for i in act]
    present = [all(A[i][j] == 0 or b[i] > 1e-12 for i in range(len(ELEMENTS))) for j in range(ns)]
    g0 = [g_RT(s, T) for s in SPECIES]
    lnP = math.log(P / P_STD)
    ntot0 = sum(b) * 0.5 + 0.1
    if isinstance(n0, dict):
        n0 = [n0.get(sp, 0.0) for sp in SPECIES]
    n = [max(v, 1e-12) if present[j] else 0.0 for j, v in enumerate(n0)] if n0 else [ntot0 / ns if present[j] else 0.0 for j in range(ns)]
    N = sum(n)
    for _ in range(maxit):
        mu = [g0[j] + math.log(max(n[j], 1e-300) / N) + lnP if present[j] else 0.0 for j in range(ns)]
        m = len(act)
        # build (m+1)x(m+1) system
        M = [[0.0] * (m + 1) for _ in range(m + 1)]
        r = [0.0] * (m + 1)
        for k in range(m):
            for i in range(m):
                M[k][i] = sum(Ar[k][j] * Ar[i][j] * n[j] for j in range(ns) if present[j])
            M[k][m] = sum(Ar[k][j] * n[j] for j in range(ns) if present[j])
            r[k] = br[k] - sum(Ar[k][j] * n[j] for j in range(ns) if present[j]) + sum(Ar[k][j] * n[j] * mu[j] for j in range(ns) if present[j])
        for i in range(m):
            M[m][i] = sum(Ar[i][j] * n[j] for j in range(ns) if present[j])
        M[m][m] = sum(n[j] for j in range(ns) if present[j]) - N
        r[m] = N - sum(n[j] for j in range(ns) if present[j]) + sum(n[j] * mu[j] for j in range(ns) if present[j])
        sol = _solve(M, r)
        pi, dlnN = sol[:m], sol[m]
        dln = [(-mu[j] + sum(Ar[i][j] * pi[i] for i in range(m)) + dlnN) if present[j] else 0.0 for j in range(ns)]
        # CEA damping
        big = max([abs(dlnN)] + [abs(dln[j]) for j in range(ns) if present[j] and n[j] / N > 1e-8])
        lam1 = 2.0 / big if big > 2.0 else 1.0
        lam2 = 1.0
        for j in range(ns):
            if present[j] and n[j] / N <= 1e-8 and dln[j] >= 0:
                den = dln[j] - dlnN
                if den > 0:
                    lam2 = min(lam2, abs((-math.log(n[j] / N) - 9.2103404) / den))
        lam = min(1.0, lam1, lam2)
        n = [n[j] * math.exp(max(min(lam * dln[j], 50.0), -50.0)) if present[j] else 0.0 for j in range(ns)]
        N = N * math.exp(lam * dlnN)
        if lam * max(abs(dlnN), max(abs(dln[j]) * n[j] / N for j in range(ns) if present[j])) < 1e-10:
            break
    return dict(zip(SPECIES, n))


def mixture_props(nmol: dict, T):
    """Mixture enthalpy (J/kg incl. formation), cp (J/kg K), molar mass and mole fractions for mol/kg."""
    N = sum(nmol.values())
    H = sum(nmol[s] * h_molar(s, T) for s in nmol if nmol[s] > 0)
    CP = sum(nmol[s] * cp_R(s, T) * RU for s in nmol if nmol[s] > 0)
    return {"h": H, "cp": CP, "MW": 1000.0 / N, "X": {s: nmol[s] / N for s in nmol}}


def _fuel_hf_molar(fuel: Fuel):
    """Enthalpy of formation of the liquid (or gaseous) fuel at 298.15 K from its LHV, J/mol."""
    h_co2, h_h2o = h_molar("CO2", 298.15), h_molar("H2O", 298.15)
    # LHV per mol fuel = hf_fuel + (C + H/4 - O/2) hf_O2 - C hf_CO2 - H/2 hf_H2O ; hf_O2 = 0
    return fuel.LHV * fuel.MW / 1000.0 + fuel.C * h_co2 + fuel.H / 2 * h_h2o


def reactants(fuel: Fuel, far: float, T_air: float, T_fuel: float = 298.15, war: float = 0.0):
    """Element amounts (mol per kg of mixture) and total enthalpy (J/kg) of fuel + air.

    ``war`` is water-vapour to dry-air mass ratio (humidity)."""
    air_mw = sum(AIR_X[s] * MW[s] for s in AIR_X)
    m_air = 1.0 / (1 + far + war)      # kg of dry air per kg mixture
    m_fuel = far * m_air
    m_w = war * m_air
    nair = m_air * 1000.0 / air_mw
    nf = m_fuel * 1000.0 / fuel.MW
    nw = m_w * 1000.0 / MW["H2O"]
    b = [0.0] * 5
    b[0] = nair * AIR_X["CO2"] + nf * fuel.C
    b[1] = nf * fuel.H + 2 * nw
    b[2] = nair * (2 * AIR_X["O2"] + 2 * AIR_X["CO2"]) + nf * fuel.O + nw
    b[3] = nair * 2 * AIR_X["N2"] + nf * fuel.N
    b[4] = nair * AIR_X["AR"]
    Hair = nair * sum(AIR_X[s] * h_molar(s, T_air) for s in AIR_X) + nw * h_molar("H2O", T_air)
    if fuel.gaseous:
        hf = _fuel_hf_molar(fuel) + 0.0  # gaseous fuels: LHV is for the gas
        Hfuel = nf * hf + m_fuel * fuel.cp_liquid * (T_fuel - 298.15)
    else:
        Hfuel = nf * _fuel_hf_molar(fuel) + m_fuel * fuel.cp_liquid * (T_fuel - 298.15)
    return b, Hair + Hfuel


def complete_products(fuel: Fuel, far: float, war: float = 0.0):
    """Major products assuming complete combustion (no dissociation), mol/kg."""
    b, _ = reactants(fuel, far, 298.15, war=war)
    C, H, O, N, Ar = b
    o2_left = O / 2 - C - H / 4
    if o2_left >= 0:
        return {"CO2": C, "H2O": H / 2, "O2": o2_left, "N2": N / 2, "AR": Ar, "CO": 0.0, "H2": 0.0, "OH": 0.0, "H": 0.0, "O": 0.0, "NO": 0.0}
    # rich: share remaining oxygen between CO and H2 with the water-gas-shift equilibrium crudely (K=3.5)
    Kwgs = 3.5
    lo, hi = 0.0, C
    for _ in range(80):
        co = 0.5 * (lo + hi)
        co2 = C - co
        h2o = O - 2 * co2 - co
        h2 = H / 2 - h2o
        if h2 < 0 or h2o < 0:
            hi = co
            continue
        if (co2 * h2) / max(co * h2o, 1e-30) > Kwgs:
            lo = co
        else:
            hi = co
    co = 0.5 * (lo + hi)
    co2 = C - co
    h2o = max(O - 2 * co2 - co, 0.0)
    return {"CO2": co2, "CO": co, "H2O": h2o, "H2": max(H / 2 - h2o, 0.0), "O2": 0.0, "N2": N / 2, "AR": Ar, "OH": 0.0, "H": 0.0, "O": 0.0, "NO": 0.0}


def adiabatic_flame(fuel="Jet-A", far=None, phi=None, T_air=298.15, P=P_STD, T_fuel=298.15, war=0.0, equilibrium=True):
    """Adiabatic flame temperature and product composition.

    Give either ``far`` (fuel-air mass ratio) or ``phi`` (equivalence ratio).
    Returns a dict with T_ad, mole fractions, molar mass, gamma and dissociation."""
    fuel = get_fuel(fuel) if isinstance(fuel, str) else fuel
    if far is None:
        far = fuel.far(phi if phi is not None else 1.0)
    phi_v = fuel.equivalence_ratio(far)
    b, H0 = reactants(fuel, far, T_air, T_fuel, war)

    def H_of(T, n0=None):
        n = equilibrium_TP(b, T, P, n0) if equilibrium else complete_products(fuel, far, war)
        return mixture_props(n, T)["h"], n

    lo, hi = max(T_air, 250.0), 3500.0
    n_guess = None
    # secant/bisection on T
    Hlo, _ = H_of(lo)
    if Hlo > H0:
        lo = 200.0
    T = min(T_air + 2200 * min(phi_v, 1.0) + 300, 3000.0)
    for _ in range(60):
        Hm, n_guess = H_of(T, n_guess)
        f = Hm - H0
        props = mixture_props(n_guess, T)
        if f > 0:
            hi = T
        else:
            lo = T
        Tn = T - f / max(props["cp"], 1.0)
        if not (lo < Tn < hi):
            Tn = 0.5 * (lo + hi)
        if abs(Tn - T) < 0.01:
            T = Tn
            break
        T = Tn
    n = equilibrium_TP(b, T, P, n_guess) if equilibrium else complete_products(fuel, far, war)
    props = mixture_props(n, T)
    # frozen cp and gamma
    R = RU / (props["MW"] / 1000.0)
    g = props["cp"] / (props["cp"] - R)
    comp = complete_products(fuel, far, war)
    Hc = mixture_props(comp, T)["h"]
    return {"fuel": fuel.name, "far": far, "phi": phi_v, "T_ad": T, "T_air": T_air, "P": P, "mole_fractions": props["X"],
            "MW": props["MW"], "cp_frozen": props["cp"], "gamma_frozen": g,
            "dissociation_energy_frac": (props["h"] - Hc) / max(far / (1 + far) * fuel.LHV, 1.0) if equilibrium else 0.0,
            "NO_ppm": props["X"].get("NO", 0.0) * 1e6, "CO_ppm": props["X"].get("CO", 0.0) * 1e6}


def flame_temperature_curve(fuel="Jet-A", T_air=298.15, P=P_STD, phis=None):
    phis = phis or [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.05, 1.1, 1.2, 1.3, 1.5]
    return [(p, adiabatic_flame(fuel, phi=p, T_air=T_air, P=P)["T_ad"]) for p in phis]


# --------------------------------------------------------------- emissions
def ei_nox_p3t3(P3, T3, war=0.0):
    """NOx emission index (g NO2 / kg fuel) for a conventional rich-burn kerosene combustor,
    the widely used 'P3-T3' correlation: EI = 32 (P3/2965 kPa)^0.4 exp((T3-826)/194 + (6.29-100 war)/53.2)."""
    return 32.0 * (P3 / 2965e3) ** 0.4 * math.exp((T3 - 826.0) / 194.0 + (6.29 - 100 * war) / 53.2)


def ei_co_from_efficiency(eta_cc, LHV=43.2e6, co_share=0.7):
    """CO emission index (g/kg) implied by a combustion inefficiency, assuming ``co_share`` of
    the lost heat is in CO (heating value of CO 10.1 MJ/kg) and the rest in unburnt hydrocarbons."""
    loss = (1 - eta_cc) * LHV
    return co_share * loss / 10.1e6 * 1000.0, (1 - co_share) * loss / LHV * 1000.0


ICAO_LTO = [("Take-off", 1.00, 0.7 * 60), ("Climb-out", 0.85, 2.2 * 60), ("Approach", 0.30, 4.0 * 60), ("Idle (taxi)", 0.07, 26.0 * 60)]


def caep_nox_limit(OPR, Foo_kN, supersonic=False):
    """Characteristic NOx limit Dp/Foo (g/kN). Supersonic: ICAO Annex 16 Vol II Part III
    Ch. 2 (36 + 2.42 OPR). Subsonic: CAEP/8 for Foo > 89 kN, CAEP/8 26.7-89 kN branch below."""
    if supersonic:
        return 36 + 2.42 * OPR
    if Foo_kN > 89:
        if OPR <= 30:
            return 7.88 + 1.4083 * OPR
        if OPR < 104.7:
            return -9.88 + 2.0 * OPR
        return 32 + 1.6 * OPR
    if OPR <= 30:
        return 40.052 + 1.5681 * OPR - 0.3615 * Foo_kN - 0.0018 * OPR * Foo_kN
    return 41.9435 + 1.505 * OPR - 0.5823 * Foo_kN + 0.005562 * OPR * Foo_kN
