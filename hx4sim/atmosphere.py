"""Atmosphere: U.S. Standard Atmosphere 1976 (0-47 km) with temperature offsets,
humidity, viscosity and flight-condition helpers."""
from __future__ import annotations

import math
from dataclasses import dataclass

from .thermo import R_AIR, total_conditions

G0 = 9.80665
# (base geopotential altitude m, base temperature K, lapse rate K/m)
_LAYERS = [(0.0, 288.15, -0.0065), (11000.0, 216.65, 0.0), (20000.0, 216.65, 0.001),
           (32000.0, 228.65, 0.0028), (47000.0, 270.65, 0.0)]


def _base_pressures():
    P = [101325.0]
    for i in range(len(_LAYERS) - 1):
        hb, Tb, L = _LAYERS[i]
        h1 = _LAYERS[i + 1][0]
        if L == 0:
            P.append(P[-1] * math.exp(-G0 * (h1 - hb) / (R_AIR * Tb)))
        else:
            P.append(P[-1] * ((Tb + L * (h1 - hb)) / Tb) ** (-G0 / (R_AIR * L)))
    return P


_PB = _base_pressures()


def isa(alt_m: float, dT: float = 0.0):
    """Static temperature (K) and pressure (Pa) at geopotential altitude ``alt_m``.

    ``dT`` shifts temperature at constant pressure (the usual 'ISA+dT' convention)."""
    alt = min(max(alt_m, -500.0), 51000.0)
    i = 0
    while i < len(_LAYERS) - 1 and alt >= _LAYERS[i + 1][0]:
        i += 1
    hb, Tb, L = _LAYERS[i]
    if L == 0:
        T = Tb
        P = _PB[i] * math.exp(-G0 * (alt - hb) / (R_AIR * Tb))
    else:
        T = Tb + L * (alt - hb)
        P = _PB[i] * (T / Tb) ** (-G0 / (R_AIR * L))
    return T + dT, P


def sutherland_mu(T: float) -> float:
    """Dynamic viscosity of air, Pa s."""
    return 1.458e-6 * T ** 1.5 / (T + 110.4)


def saturation_pressure(T: float) -> float:
    """Saturation vapour pressure over water/ice (Buck 1981), Pa."""
    tc = T - 273.15
    if tc >= 0:
        return 611.21 * math.exp((18.678 - tc / 234.5) * (tc / (257.14 + tc)))
    return 611.15 * math.exp((23.036 - tc / 333.7) * (tc / (279.82 + tc)))


def specific_humidity(T: float, P: float, rh: float) -> float:
    """Water-vapour mass fraction per kg dry air (mixing ratio) for relative humidity 0..1."""
    pv = min(rh, 1.0) * saturation_pressure(T)
    pv = min(pv, 0.99 * P)
    return 0.621945 * pv / (P - pv)


@dataclass
class FlightCondition:
    alt: float = 0.0       # m
    mach: float = 0.0
    dT: float = 0.0        # K offset from ISA
    rh: float = 0.0        # relative humidity 0..1

    def __post_init__(self):
        self.T0, self.P0 = isa(self.alt, self.dT)
        self.war = specific_humidity(self.T0, self.P0, self.rh) if self.rh > 0 else 0.0
        R = R_AIR * (1 + 1.6078 * self.war) / (1 + self.war)
        self.rho = self.P0 / (R * self.T0)
        self.a = math.sqrt(1.4 * R * self.T0)
        self.V = self.mach * self.a
        self.q = 0.5 * self.rho * self.V ** 2
        self.mu = sutherland_mu(self.T0)
        self.Re_per_m = self.rho * max(self.V, 1e-9) / self.mu
        self.Tt, self.Pt = total_conditions(self.T0, self.P0, self.V)

    def cond(self, **extra):
        """Dictionary used by the cycle solver."""
        d = {"T0": self.T0, "P0": self.P0, "M0": self.mach}
        d.update(extra)
        return d

    @property
    def label(self):
        return f"{self.alt:,.0f} m, M {self.mach:.2f}, ISA{self.dT:+.0f} K"


# Standard day definitions used in engine work
DAY_PRESETS = {
    "ISA": 0.0,
    "cold (-40 C at sea level)": -40.0 - 15.0,
    "arctic (MIL-HDBK-310 cold, -51 C)": -51.0 - 15.0,
    "ISA+15 (30 C)": 15.0,
    "hot (ISA+35, 50 C)": 35.0,
}
