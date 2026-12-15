"""Unit conversions used in reports."""
LBF = 4.4482216152605      # N per lbf
LB = 0.45359237            # kg per lb
FT = 0.3048
INCH = 0.0254
PSI = 6894.757293
G0 = 9.80665


def N_to_lbf(x):
    return x / LBF


def kgps_to_lbph(x):
    return x / LB * 3600.0


def kgps_to_Lpmin(x, density=800.0):
    return x / density * 1000.0 * 60.0


def K_to_C(T):
    return T - 273.15


def K_to_F(T):
    return (T - 273.15) * 9 / 5 + 32


def Pa_to_psi(p):
    return p / PSI


def Pa_to_bar(p):
    return p / 1e5


def tsfc_si_to_imperial(tsfc_kg_per_N_h):
    """kg/(N h) -> lb/(lbf h)."""
    return tsfc_kg_per_N_h * G0


def m_to_in(x):
    return x / INCH
