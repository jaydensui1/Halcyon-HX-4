"""Real-gas properties of air and kerosene combustion products.

Walsh & Fletcher (Gas Turbine Performance, 2nd ed.) cp(T, FAR) polynomials,
the same correlation the HX-4 design study (index.html, ``Cycle`` module) uses,
so cycle numbers here line up with the interactive model.

Conventions
-----------
* ``T`` in K, ``far`` = fuel-air ratio by mass (0 for pure air).
* ``h`` is specific enthalpy in J/kg, referenced to 0 at 0 K extrapolation of the
  polynomial (only differences matter).
* ``phi`` is the entropy function  phi(T) = integral(cp/T dT), J/(kg K), so for an
  isentropic process  phi(T2) - phi(T1) = R ln(P2/P1).
"""
from __future__ import annotations

import math

R_AIR = 287.05          # J/(kg K)
LHV_JETA = 43.0e6       # J/kg, the lower heating value used by the HX-4 cycle
G0 = 9.80665
T_REF = 298.15

_A = (0.992313, 0.236688, -1.852148, 6.083152, -8.893933, 7.097112, -3.234725, 0.794571, -0.081873)
_B = (-0.718874, 8.747481, -15.863157, 17.254096, -10.233795, 3.081778, -0.361112, -0.003919)


def _poly(c, x):
    s = 0.0
    for a in reversed(c):
        s = s * x + a
    return s


def _int_poly(c, x):
    # integral of sum c_i x^i dx = sum c_i x^(i+1)/(i+1)
    s = 0.0
    for i in range(len(c) - 1, -1, -1):
        s = s * x + c[i] / (i + 1)
    return s * x


_IA0 = _int_poly(_A, T_REF / 1000.0)
_IB0 = _int_poly(_B, T_REF / 1000.0)


def cp(T: float, far: float = 0.0) -> float:
    """Specific heat at constant pressure, J/(kg K)."""
    tz = T / 1000.0
    return 1000.0 * (_poly(_A, tz) + far / (1.0 + far) * _poly(_B, tz))


def h(T: float, far: float = 0.0) -> float:
    """Specific enthalpy, J/kg (zero at 298.15 K)."""
    tz = T / 1000.0
    return 1e6 * ((_int_poly(_A, tz) - _IA0) + far / (1.0 + far) * (_int_poly(_B, tz) - _IB0))


def phi(T: float, far: float = 0.0) -> float:
    """Entropy function integral(cp/T dT), J/(kg K)."""
    T = max(T, 50.0)
    tz = T / 1000.0
    lnT = math.log(T)
    a = _A[0] * lnT
    p = tz
    for i in range(1, 9):
        a += _A[i] * p / i
        p *= tz
    b = _B[0] * lnT
    p = tz
    for i in range(1, 8):
        b += _B[i] * p / i
        p *= tz
    return 1000.0 * (a + far / (1.0 + far) * b)


def _clampT(T: float) -> float:
    return min(max(T, 120.0), 2900.0)


def T_from_h(hv: float, far: float = 0.0, Tg: float = 800.0) -> float:
    """Temperature for a given enthalpy (Newton)."""
    T = _clampT(Tg)
    for _ in range(40):
        f = h(T, far) - hv
        T = _clampT(T - f / cp(T, far))
        if abs(f) < 1e-3:
            break
    return T


def T_from_phi(pv: float, far: float = 0.0, Tg: float = 800.0) -> float:
    """Temperature for a given entropy function value (Newton)."""
    T = _clampT(Tg)
    for _ in range(40):
        f = phi(T, far) - pv
        T = _clampT(T - f * T / cp(T, far))
        if abs(f) < 1e-6:
            break
    return T


def gamma(T: float, far: float = 0.0) -> float:
    c = cp(T, far)
    return c / (c - R_AIR)


def compress(T1: float, PR: float, eta: float, far: float = 0.0):
    """Adiabatic compression with isentropic efficiency ``eta``.

    Returns (T2, specific work J/kg)."""
    T2s = T_from_phi(phi(T1, far) + R_AIR * math.log(PR), far, T1 * PR ** 0.286)
    dh = (h(T2s, far) - h(T1, far)) / eta
    return T_from_h(h(T1, far) + dh, far, T2s), dh


def expand_work(T1: float, dh: float, eta: float, far: float):
    """Turbine expansion delivering specific work ``dh`` (J/kg).

    Returns (T2, expansion pressure ratio P1/P2)."""
    h1 = h(T1, far)
    T2 = T_from_h(h1 - dh, far, T1 * 0.8)
    T2s = T_from_h(h1 - dh / eta, far, T2)
    return T2, math.exp((phi(T1, far) - phi(T2s, far)) / R_AIR)


def expand_pr(T1: float, PR: float, eta: float, far: float):
    """Turbine expansion over pressure ratio PR (P1/P2). Returns (T2, dh)."""
    T2s = T_from_phi(phi(T1, far) - R_AIR * math.log(PR), far, T1 * PR ** -0.25)
    dh = (h(T1, far) - h(T2s, far)) * eta
    return T_from_h(h(T1, far) - dh, far, T2s), dh


def total_conditions(T0: float, P0: float, V0: float):
    """Free-stream total temperature and pressure for flight speed V0 (real gas)."""
    Tt = T_from_h(h(T0) + 0.5 * V0 * V0, 0.0, T0)
    Pt = P0 * math.exp((phi(Tt) - phi(T0)) / R_AIR)
    return Tt, Pt
