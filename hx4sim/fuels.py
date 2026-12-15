"""Fuel database and blending.

Property values are typical published figures (ASTM D1655 / DEF STAN 91-091 /
MIL-DTL-83133 / MIL-DTL-5624 specification limits and CRC handbook values). They
are good for design calculations; for the real build, use the certificate of
analysis of the fuel batch you buy.

Each fuel is represented by a surrogate molecular formula C_c H_h O_o N_n S_s so
that stoichiometry and equilibrium chemistry can be computed.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

M_C, M_H, M_O, M_N, M_S = 12.011, 1.008, 15.999, 14.007, 32.06
# dry air (mole fractions)
AIR_X = {"N2": 0.78084, "O2": 0.20946, "AR": 0.00934, "CO2": 0.00036}
AIR_MW = sum(x * m for x, m in zip(AIR_X.values(), (28.0134, 31.9988, 39.948, 44.0095)))  # 28.965


@dataclass
class Fuel:
    name: str
    C: float
    H: float
    O: float = 0.0
    N: float = 0.0
    S_ppm: float = 0.0           # sulfur, mass ppm
    LHV: float = 43.2e6          # J/kg (liquid fuel, products H2O vapour)
    density: float = 800.0       # kg/m3 at 15 C (liquid) or at 1 atm 15 C (gas)
    gaseous: bool = False
    flash_C: float | None = None
    freeze_C: float | None = None
    autoignition_C: float | None = None
    visc_cSt_40C: float | None = None
    visc_cSt_m20C: float | None = None
    cp_liquid: float = 2000.0    # J/(kg K)
    h_vap: float = 360e3         # J/kg latent heat
    boil_C: tuple = (150.0, 300.0)
    surface_tension: float = 0.025  # N/m at 25 C
    smoke_point_mm: float | None = None
    notes: str = ""
    components: dict = field(default_factory=dict)

    @property
    def MW(self):
        return self.C * M_C + self.H * M_H + self.O * M_O + self.N * M_N

    @property
    def H_to_C(self):
        return self.H / self.C if self.C else float("inf")

    @property
    def far_stoich(self):
        """Stoichiometric fuel-air ratio (mass) with dry air."""
        o2_per_mol = self.C + self.H / 4 - self.O / 2 + (self.S_ppm * 1e-6 * self.MW / M_S)
        air_mass = o2_per_mol / AIR_X["O2"] * AIR_MW
        return self.MW / air_mass

    @property
    def afr_stoich(self):
        return 1.0 / self.far_stoich

    def far(self, equivalence_ratio):
        return equivalence_ratio * self.far_stoich

    def equivalence_ratio(self, far):
        return far / self.far_stoich

    @property
    def HHV(self):
        """Higher heating value: adds condensation of product water (2.442 MJ/kg H2O at 25 C)."""
        kg_h2o_per_kg = self.H / 2 * 18.015 / self.MW
        return self.LHV + kg_h2o_per_kg * 2.442e6

    @property
    def energy_density_MJ_per_L(self):
        return self.LHV * self.density / 1e9 if not self.gaseous else self.LHV * self.density / 1e9

    def ei(self):
        """Emission indices of complete combustion, g per kg fuel."""
        return {"CO2": self.C * 44.0095 / self.MW * 1000, "H2O": self.H / 2 * 18.015 / self.MW * 1000,
                "SO2": self.S_ppm * 1e-6 * 64.066 / M_S * 1000}

    def summary(self):
        return {
            "name": self.name, "formula": f"C{self.C:g}H{self.H:g}" + (f"O{self.O:g}" if self.O else ""),
            "MW_g_per_mol": round(self.MW, 2), "LHV_MJ_per_kg": round(self.LHV / 1e6, 2), "HHV_MJ_per_kg": round(self.HHV / 1e6, 2),
            "density_kg_m3": round(self.density, 1), "stoich_AFR": round(self.afr_stoich, 3), "stoich_FAR": round(self.far_stoich, 5),
            "flash_C": self.flash_C, "freeze_C": self.freeze_C, "autoignition_C": self.autoignition_C,
            "EI_CO2_g_per_kg": round(self.ei()["CO2"], 0), "EI_H2O_g_per_kg": round(self.ei()["H2O"], 0),
        }


FUELS = {
    "Jet-A": Fuel("Jet-A", 12, 23, S_ppm=500, LHV=43.2e6, density=804, flash_C=38, freeze_C=-40, autoignition_C=210,
                  visc_cSt_40C=1.3, visc_cSt_m20C=5.0, cp_liquid=2010, h_vap=360e3, boil_C=(160, 300), smoke_point_mm=22,
                  notes="ASTM D1655 civil kerosene; the reference fuel of the HX-4 cycle."),
    "Jet-A-1": Fuel("Jet-A-1", 12, 23, S_ppm=500, LHV=43.2e6, density=804, flash_C=38, freeze_C=-47, autoignition_C=210,
                    visc_cSt_40C=1.3, visc_cSt_m20C=5.0, cp_liquid=2010, h_vap=360e3, boil_C=(160, 300), smoke_point_mm=22,
                    notes="DEF STAN 91-091; lower freeze point than Jet-A."),
    "JP-8": Fuel("JP-8", 11, 21, S_ppm=500, LHV=43.2e6, density=800, flash_C=38, freeze_C=-47, autoignition_C=210,
                 visc_cSt_40C=1.3, visc_cSt_m20C=5.0, cp_liquid=2010, h_vap=360e3, boil_C=(160, 300), smoke_point_mm=22,
                 notes="MIL-DTL-83133: Jet-A-1 plus icing inhibitor, corrosion inhibitor/lubricity improver and static dissipater."),
    "JP-5": Fuel("JP-5", 12, 22, S_ppm=600, LHV=43.0e6, density=820, flash_C=60, freeze_C=-46, autoignition_C=246,
                 visc_cSt_40C=1.6, visc_cSt_m20C=6.5, cp_liquid=2000, h_vap=350e3, boil_C=(180, 290), smoke_point_mm=19,
                 notes="MIL-DTL-5624 high-flash naval fuel: safer to store and handle on a test stand."),
    "JP-4": Fuel("JP-4", 8.5, 17, S_ppm=300, LHV=43.5e6, density=760, flash_C=-20, freeze_C=-58, autoignition_C=246,
                 visc_cSt_40C=0.9, visc_cSt_m20C=1.5, cp_liquid=2050, h_vap=345e3, boil_C=(60, 270), smoke_point_mm=25,
                 notes="Wide-cut fuel, very volatile (flash point below room temperature). Not recommended for a home build."),
    "Kerosene (1-K)": Fuel("Kerosene (1-K)", 12, 24, S_ppm=100, LHV=43.1e6, density=800, flash_C=43, freeze_C=-35, autoignition_C=220,
                           visc_cSt_40C=1.5, visc_cSt_m20C=5.5, cp_liquid=2000, h_vap=360e3, boil_C=(150, 300), smoke_point_mm=24,
                           notes="Heating/lamp kerosene, the usual model-turbine fuel. Check water content and filter to 10 um."),
    "Diesel #2": Fuel("Diesel #2", 12, 23, S_ppm=15, LHV=42.6e6, density=840, flash_C=52, freeze_C=-15, autoignition_C=256,
                      visc_cSt_40C=2.7, visc_cSt_m20C=12.0, cp_liquid=1900, h_vap=250e3, boil_C=(180, 350), smoke_point_mm=15,
                      notes="ULSD; heavier and smokier, poorer atomisation and start; acceptable once warm in a simple turbojet."),
    "HEFA-SPK (SAF)": Fuel("HEFA-SPK (SAF)", 12, 26, S_ppm=1, LHV=44.1e6, density=760, flash_C=42, freeze_C=-54, autoignition_C=230,
                           visc_cSt_40C=1.4, visc_cSt_m20C=4.5, cp_liquid=2050, h_vap=360e3, boil_C=(150, 290), smoke_point_mm=40,
                           notes="ASTM D7566 Annex A2 synthetic paraffinic kerosene; blend up to 50 % with Jet-A."),
    "Propane": Fuel("Propane", 3, 8, LHV=46.35e6, density=1.88, gaseous=True, flash_C=-104, autoignition_C=470, cp_liquid=2500,
                    h_vap=356e3, boil_C=(-42, -42), notes="Start gas for model turbines (gas start, then switch to kerosene)."),
    "Butane": Fuel("Butane", 4, 10, LHV=45.75e6, density=2.48, gaseous=True, flash_C=-60, autoignition_C=405, cp_liquid=2400,
                   h_vap=385e3, boil_C=(-1, -1), notes="Common in propane/butane start-gas cans; poor below 0 C."),
    "Methane": Fuel("Methane", 1, 4, LHV=50.0e6, density=0.68, gaseous=True, autoignition_C=537, h_vap=510e3, boil_C=(-162, -162),
                    notes="Natural gas; very stable lean flames, low radiation."),
    "Hydrogen": Fuel("Hydrogen", 0.0, 2, LHV=120.0e6, density=0.0852, gaseous=True, autoignition_C=500, h_vap=446e3, boil_C=(-253, -253),
                     notes="Very wide flammability, high flame speed: flashback risk. Not for a first build."),
    "Ethanol": Fuel("Ethanol", 2, 6, 1, LHV=26.8e6, density=789, flash_C=13, freeze_C=-114, autoignition_C=365, visc_cSt_40C=1.1,
                    cp_liquid=2440, h_vap=846e3, boil_C=(78, 78), notes="Low energy density: needs ~1.6x the fuel flow of kerosene."),
    "Methanol": Fuel("Methanol", 1, 4, 1, LHV=19.9e6, density=792, flash_C=11, freeze_C=-98, autoignition_C=464, visc_cSt_40C=0.6,
                     cp_liquid=2530, h_vap=1100e3, boil_C=(65, 65), notes="Invisible flame in daylight: fire-watch hazard."),
    "Turbine oil (ester)": Fuel("Turbine oil (ester)", 30, 58, 6, LHV=36.0e6, density=1000, flash_C=260, freeze_C=-54, autoignition_C=400,
                                visc_cSt_40C=25.0, visc_cSt_m20C=1500.0, cp_liquid=1900, h_vap=250e3, boil_C=(350, 450),
                                notes="MIL-PRF-23699-type synthetic ester. Mixed 3-5 % by volume into the fuel of total-loss model turbines to lubricate bearings."),
}


def get_fuel(name: str) -> Fuel:
    try:
        return FUELS[name]
    except KeyError:
        raise KeyError(f"unknown fuel '{name}'. Known: {', '.join(FUELS)}") from None


def blend(parts: dict, basis: str = "volume", name: str | None = None) -> Fuel:
    """Blend fuels. ``parts`` maps fuel name (or Fuel) to fraction (by volume or mass).

    Example: ``blend({'Kerosene (1-K)': 0.95, 'Turbine oil (ester)': 0.05})``."""
    items = [(get_fuel(k) if isinstance(k, str) else k, float(v)) for k, v in parts.items() if v > 0]
    tot = sum(v for _, v in items)
    items = [(f, v / tot) for f, v in items]
    if basis == "volume":
        masses = [(f, v * f.density) for f, v in items]
        mt = sum(m for _, m in masses)
        mfrac = [(f, m / mt) for f, m in masses]
        density = sum(v * f.density for f, v in items)
    else:
        mfrac = items
        density = 1.0 / sum(m / f.density for f, m in mfrac)
    # moles of each element per kg of blend -> formula per "mole" of 1000/MWmix, normalise to C=12-equivalent
    el = {"C": 0.0, "H": 0.0, "O": 0.0, "N": 0.0}
    for f, m in mfrac:
        nmol = m * 1000.0 / f.MW
        el["C"] += nmol * f.C
        el["H"] += nmol * f.H
        el["O"] += nmol * f.O
        el["N"] += nmol * f.N
    # express as a formula with the same total mass per mole as the mass-weighted mean molecule
    MWmix = 1.0 / sum(m / f.MW for f, m in mfrac)
    nmol_tot = 1000.0 / MWmix
    C, H, O, N = (el[k] / nmol_tot for k in ("C", "H", "O", "N"))
    LHV = sum(m * f.LHV for f, m in mfrac)
    S = sum(m * f.S_ppm for f, m in mfrac)
    cp = sum(m * f.cp_liquid for f, m in mfrac)
    hv = sum(m * f.h_vap for f, m in mfrac)

    def refutas(nu):
        return 14.534 * math.log(math.log(nu + 0.8)) + 10.975

    def inv_refutas(vbn):
        return math.exp(math.exp((vbn - 10.975) / 14.534)) - 0.8

    visc = {}
    for key in ("visc_cSt_40C", "visc_cSt_m20C"):
        vals = [(getattr(f, key), m) for f, m in mfrac]
        if all(v is not None for v, _ in vals):
            visc[key] = inv_refutas(sum(m * refutas(v) for v, m in vals))
        else:
            visc[key] = None
    flash = [f.flash_C for f, m in mfrac if f.flash_C is not None and m > 0.01]
    freeze = [f.freeze_C for f, m in mfrac if f.freeze_C is not None and m > 0.01]
    ait = [f.autoignition_C for f, m in mfrac if f.autoignition_C is not None]
    label = name or " + ".join(f"{v * 100:.1f}% {f.name}" for f, v in items) + f" (by {basis})"
    return Fuel(label, C, H, O, N, S_ppm=S, LHV=LHV, density=density, gaseous=all(f.gaseous for f, _ in items),
                flash_C=min(flash) if flash else None, freeze_C=max(freeze) if freeze else None,
                autoignition_C=min(ait) if ait else None, visc_cSt_40C=visc["visc_cSt_40C"], visc_cSt_m20C=visc["visc_cSt_m20C"],
                cp_liquid=cp, h_vap=hv, notes="Blend. Flash point taken as the lowest component's (conservative).",
                components={f.name: m for f, m in mfrac})


def viscosity_at(fuel: Fuel, T_C: float):
    """Kinematic viscosity (cSt) at temperature, by ASTM D341 (Walther) through the two tabulated points."""
    if fuel.visc_cSt_40C is None:
        return None
    if fuel.visc_cSt_m20C is None:
        return fuel.visc_cSt_40C
    T1, T2 = 313.15, 253.15

    def Z(nu):
        return math.log10(math.log10(nu + 0.7))

    A1, A2 = Z(fuel.visc_cSt_40C), Z(fuel.visc_cSt_m20C)
    B = (A1 - A2) / (math.log10(T1) - math.log10(T2))
    A = A1 - B * math.log10(T1)
    z = A + B * math.log10(T_C + 273.15)
    return 10 ** (10 ** z) - 0.7
