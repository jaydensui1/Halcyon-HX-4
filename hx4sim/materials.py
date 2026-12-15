"""Engineering materials: strength against temperature, creep (Larson-Miller),
fatigue, thermal and acoustic properties, rough cost and buildability.

Values are typical published data (manufacturer data sheets: Special Metals,
Haynes International, ATI, Cannon-Muskegon; MMPDS; ASM handbooks) rounded for
design use. Always design to the minimum values on the material certificate of
the stock you actually buy and add your own safety factors.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass
class Material:
    name: str
    family: str
    density: float                     # kg/m3
    E_GPa: tuple                       # ((T_K, E), ...)
    yield_MPa: tuple                   # ((T_K, sigma_y), ...)
    uts_MPa: tuple                     # ((T_K, sigma_u), ...)
    T_max: float                       # K, long-time service limit (strength or oxidation)
    cte: float                         # 1/K, mean to ~600 C
    k: float                           # W/(m K)
    cp: float = 450.0                  # J/(kg K)
    loss_factor: float = 5e-4          # structural damping (eta)
    lmp: tuple = ()                    # Larson-Miller (C=20): ((LMP/1000, stress MPa), ...) LMP = T(20+log10 t_h)
    cost_usd_per_kg: float = 20.0      # bar/plate stock, order of magnitude (2025)
    buildable: str = "machine shop"    # 'hobby', 'machine shop', 'specialist', 'aerospace supply chain'
    uses: str = ""
    notes: str = ""
    poisson: float = 0.30

    @staticmethod
    def _interp(tab, T):
        if T <= tab[0][0]:
            return tab[0][1]
        for (t0, v0), (t1, v1) in zip(tab, tab[1:]):
            if T <= t1:
                return v0 + (v1 - v0) * (T - t0) / (t1 - t0)
        return tab[-1][1]

    def yield_at(self, T):
        """Yield (0.2 % proof) strength in Pa at temperature T (K)."""
        return self._interp(self.yield_MPa, T) * 1e6

    def uts_at(self, T):
        return self._interp(self.uts_MPa, T) * 1e6

    def E_at(self, T):
        return self._interp(self.E_GPa, T) * 1e9

    def rupture_life_h(self, stress_Pa, T):
        """Creep-rupture life (h) from the Larson-Miller curve (C = 20). None if no data."""
        if not self.lmp:
            return None
        s = stress_Pa / 1e6
        tab = sorted(self.lmp, key=lambda p: p[1])     # ascending stress -> descending LMP
        if s <= tab[0][1]:
            L = tab[0][0] + (tab[0][1] - s) / max(tab[0][1], 1) * 2.0
        elif s >= tab[-1][1]:
            L = tab[-1][0]
        else:
            for (L0, s0), (L1, s1) in zip(tab, tab[1:]):
                if s0 <= s <= s1:
                    # interpolate in log stress
                    t = (math.log(s) - math.log(s0)) / (math.log(s1) - math.log(s0))
                    L = L0 + (L1 - L0) * t
                    break
        return 10 ** (L * 1000.0 / T - 20.0)

    def stress_for_life(self, T, hours):
        """Creep-rupture strength (Pa) at T for a target life."""
        if not self.lmp:
            return None
        L = T * (20 + math.log10(hours)) / 1000.0
        tab = sorted(self.lmp)
        if L <= tab[0][0]:
            return tab[0][1] * 1e6
        if L >= tab[-1][0]:
            return tab[-1][1] * 1e6
        for (L0, s0), (L1, s1) in zip(tab, tab[1:]):
            if L0 <= L <= L1:
                t = (L - L0) / (L1 - L0)
                return math.exp(math.log(s0) + (math.log(s1) - math.log(s0)) * t) * 1e6

    # acoustics --------------------------------------------------------------
    @property
    def bar_wave_speed(self):
        return math.sqrt(self.E_at(293) / self.density)

    def coincidence_frequency(self, thickness):
        """Critical (coincidence) frequency of a plate/shell wall, Hz."""
        return 343.0 ** 2 / (1.8 * self.bar_wave_speed * thickness)

    def transmission_loss(self, thickness, f):
        """Field-incidence mass-law transmission loss of a wall (dB), with the coincidence dip."""
        m = self.density * thickness
        tl = 20 * math.log10(max(m * f, 1e-9)) - 47.3
        fc = self.coincidence_frequency(thickness)
        if f >= fc:
            tl = 20 * math.log10(max(m * f, 1e-9)) - 47.3 + 10 * math.log10(2 * self.loss_factor * f / fc) + 10 * math.log10(max(f / fc - 1, 1e-3)) * 0.5
        return max(tl, 0.0)

    def resonant_amplification(self):
        """Q factor at a structural resonance, 1/eta."""
        return 1.0 / self.loss_factor


def _M(**kw):
    return Material(**kw)


MATERIALS = {m.name: m for m in [
    _M(name="Ti-6Al-4V", family="titanium", density=4430, E_GPa=((293, 114), (673, 95), (773, 88)),
       yield_MPa=((293, 880), (473, 700), (673, 590), (773, 520)), uts_MPa=((293, 950), (473, 800), (673, 690), (773, 620)),
       T_max=623, cte=9.2e-6, k=6.7, cp=560, loss_factor=3e-4, lmp=((14.8, 550), (15.9, 400), (17.0, 230)), cost_usd_per_kg=40,
       buildable="machine shop", uses="fan and cold compressor blades, disks, cases, inlet skins",
       notes="Titanium fires: keep out of hot rear compressor stages and away from rubs at high T."),
    _M(name="Ti-6242", family="titanium", density=4540, E_GPa=((293, 120), (813, 92)),
       yield_MPa=((293, 990), (673, 760), (813, 650)), uts_MPa=((293, 1050), (673, 860), (813, 760)), T_max=813, cte=8.6e-6, k=7.1,
       loss_factor=3e-4, lmp=((16.5, 600), (18.0, 400), (19.5, 220)), cost_usd_per_kg=70, buildable="specialist",
       uses="HPC front/mid stages"),
    _M(name="Inconel 718", family="nickel wrought", density=8190, E_GPa=((293, 200), (811, 170), (977, 155)),
       yield_MPa=((293, 1100), (811, 1000), (922, 960), (977, 830), (1033, 600), (1144, 300)),
       uts_MPa=((293, 1375), (811, 1200), (922, 1100), (977, 950), (1033, 750), (1144, 400)), T_max=977, cte=14.0e-6, k=11.4, cp=435,
       loss_factor=5e-4, lmp=((20.3, 830), (21.5, 620), (22.7, 410), (23.9, 220), (25.1, 90)), cost_usd_per_kg=60,
       buildable="machine shop", uses="disks, shafts, cases, bolts; turbine wheels only below ~700 C",
       notes="Workhorse superalloy; age-harden after machining (AMS 5662/5663)."),
    _M(name="Inconel 713C", family="nickel cast", density=7910, E_GPa=((293, 200), (1033, 160), (1144, 150)),
       yield_MPa=((293, 740), (811, 760), (1033, 700), (1144, 480), (1255, 250)),
       uts_MPa=((293, 850), (811, 900), (1033, 850), (1144, 640), (1255, 380)), T_max=1255, cte=13.5e-6, k=10.9, cp=420,
       loss_factor=1e-3, lmp=((22.7, 600), (25.1, 250), (27.6, 100)), cost_usd_per_kg=90, buildable="specialist",
       uses="investment-cast turbine wheels and NGVs of model and APU turbines",
       notes="The usual model-turbine wheel alloy (buy a cast wheel; do not machine from bar)."),
    _M(name="Mar-M247", family="nickel cast", density=8540, E_GPa=((293, 210), (1144, 160)),
       yield_MPa=((293, 815), (1033, 860), (1144, 700), (1255, 450)), uts_MPa=((293, 965), (1033, 1035), (1144, 900), (1255, 600)),
       T_max=1293, cte=13.0e-6, k=9.0, loss_factor=1e-3, lmp=((22.7, 700), (25.1, 400), (27.6, 170)), cost_usd_per_kg=150,
       buildable="specialist", uses="higher-temperature cast turbine wheels / blades"),
    _M(name="CMSX-4 (single crystal)", family="nickel SX", density=8700, E_GPa=((293, 130), (1273, 95)),
       yield_MPa=((293, 900), (1023, 950), (1173, 800), (1273, 500)), uts_MPa=((293, 1000), (1023, 1100), (1173, 950), (1273, 650)),
       T_max=1373, cte=12.5e-6, k=10.0, loss_factor=5e-4, lmp=((24.7, 700), (27.0, 400), (29.3, 150)), cost_usd_per_kg=1500,
       buildable="aerospace supply chain", uses="HX-4 HPT and LPT-1 blades (with thermal barrier coating and film cooling)"),
    _M(name="Udimet 720Li", family="nickel wrought/PM", density=8080, E_GPa=((293, 222), (977, 180)),
       yield_MPa=((293, 1200), (977, 1100), (1033, 900)), uts_MPa=((293, 1600), (977, 1350), (1033, 1100)), T_max=977, cte=13.0e-6,
       k=11.0, loss_factor=5e-4, lmp=((21.5, 900), (23.0, 600), (24.5, 300)), cost_usd_per_kg=300, buildable="aerospace supply chain",
       uses="HX-4 rear HPC airfoils and disks"),
    _M(name="Hastelloy X", family="nickel sheet", density=8220, E_GPa=((293, 205), (1144, 140)),
       yield_MPa=((293, 360), (922, 260), (1144, 180), (1255, 110)), uts_MPa=((293, 755), (922, 570), (1144, 340), (1255, 190)),
       T_max=1366, cte=15.1e-6, k=9.1, loss_factor=6e-4, lmp=((20.3, 340), (23.9, 110), (25.1, 75), (27.6, 25)), cost_usd_per_kg=55,
       buildable="machine shop", uses="combustor liners, transition ducts, afterburner liners"),
    _M(name="Haynes 230", family="nickel sheet", density=8970, E_GPa=((293, 211), (1144, 155)),
       yield_MPa=((293, 390), (1033, 270), (1144, 225), (1255, 140)), uts_MPa=((293, 860), (1033, 590), (1144, 400), (1255, 230)),
       T_max=1423, cte=14.7e-6, k=8.9, loss_factor=6e-4, lmp=((22.7, 230), (25.1, 105), (27.6, 40)), cost_usd_per_kg=65,
       buildable="machine shop", uses="nozzle flaps and seals, afterburner liners, combustor"),
    _M(name="Haynes 188", family="cobalt sheet", density=8980, E_GPa=((293, 232), (1144, 160)),
       yield_MPa=((293, 465), (1144, 300), (1255, 170)), uts_MPa=((293, 960), (1144, 450), (1255, 250)), T_max=1366, cte=14.8e-6,
       k=10.8, loss_factor=6e-4, lmp=((22.7, 250), (25.1, 120), (27.6, 45)), cost_usd_per_kg=90, buildable="machine shop",
       uses="afterburner and combustor sheet parts"),
    _M(name="SS 321", family="stainless", density=7920, E_GPa=((293, 193), (922, 150)),
       yield_MPa=((293, 240), (673, 170), (922, 140), (1033, 100)), uts_MPa=((293, 600), (673, 460), (922, 330), (1033, 200)),
       T_max=1089, cte=17.6e-6, k=16.1, cp=500, loss_factor=6e-4, lmp=((20.3, 170), (22.7, 70), (25.1, 30)), cost_usd_per_kg=6,
       buildable="hobby", uses="combustor cans, exhaust ducts, nozzles of model turbines",
       notes="Cheap, weldable; scales above ~800 C and loses strength fast."),
    _M(name="SS 304", family="stainless", density=8000, E_GPa=((293, 193), (922, 150)),
       yield_MPa=((293, 215), (673, 150), (922, 115), (1033, 80)), uts_MPa=((293, 505), (673, 430), (922, 300), (1033, 180)),
       T_max=1143, cte=17.3e-6, k=16.2, cp=500, loss_factor=6e-4, lmp=((20.3, 150), (22.7, 60), (25.1, 25)), cost_usd_per_kg=5,
       buildable="hobby", uses="test-stand ducting, sheet parts"),
    _M(name="17-4PH (H1025)", family="stainless PH", density=7800, E_GPa=((293, 197), (589, 180)),
       yield_MPa=((293, 1000), (589, 860)), uts_MPa=((293, 1070), (589, 930)), T_max=589, cte=11.0e-6, k=18.0, loss_factor=5e-4,
       cost_usd_per_kg=12, buildable="hobby", uses="shafts, tie bolts, cold-section parts"),
    _M(name="4340 steel (Q&T)", family="alloy steel", density=7850, E_GPa=((293, 205), (673, 180)),
       yield_MPa=((293, 1470), (573, 1250), (673, 1100)), uts_MPa=((293, 1720), (573, 1500), (673, 1300)), T_max=673, cte=12.3e-6, k=44.5,
       loss_factor=6e-4, cost_usd_per_kg=5, buildable="hobby", uses="shafts and test-stand structure"),
    _M(name="Al 7075-T6", family="aluminium", density=2810, E_GPa=((293, 71.7), (423, 65)),
       yield_MPa=((293, 503), (373, 450), (423, 360)), uts_MPa=((293, 572), (373, 480), (423, 400)), T_max=423, cte=23.4e-6, k=130,
       cp=960, loss_factor=3e-4, cost_usd_per_kg=8, buildable="hobby", uses="cold-section housings, inducers"),
    _M(name="Al 2618-T61", family="aluminium", density=2760, E_GPa=((293, 74), (473, 64)),
       yield_MPa=((293, 372), (423, 300), (473, 220)), uts_MPa=((293, 440), (423, 350), (473, 260)), T_max=473, cte=22.3e-6, k=146,
       cp=875, loss_factor=3e-4, lmp=((9.7, 300), (10.9, 170), (11.5, 80)), cost_usd_per_kg=15, buildable="machine shop",
       uses="centrifugal compressor wheels (turbocharger alloy)"),
    _M(name="SiC/SiC CMC", family="ceramic composite", density=2700, E_GPa=((293, 230), (1589, 200)),
       yield_MPa=((293, 160), (1589, 140)), uts_MPa=((293, 300), (1589, 260)), T_max=1589, cte=4.5e-6, k=12.0, cp=900,
       loss_factor=5e-3, cost_usd_per_kg=8000, buildable="aerospace supply chain", uses="HX-4 combustor liners, HPT NGVs and shrouds",
       notes="Yield = proportional limit. Not available to private builders in practice."),
    _M(name="Oxide/oxide CMC", family="ceramic composite", density=2800, E_GPa=((293, 70), (1273, 60)),
       yield_MPa=((293, 120), (1273, 100)), uts_MPa=((293, 180), (1273, 150)), T_max=1273, cte=6.0e-6, k=2.5, cp=900,
       loss_factor=5e-3, cost_usd_per_kg=3000, buildable="specialist", uses="HX-4 lobed mixer"),
    _M(name="Carbon/BMI composite", family="polymer composite", density=1600, E_GPa=((293, 70), (450, 60)),
       yield_MPa=((293, 600), (450, 450)), uts_MPa=((293, 700), (450, 500)), T_max=477, cte=2.0e-6, k=5.0, cp=1100, loss_factor=8e-3,
       cost_usd_per_kg=150, buildable="specialist", uses="nacelle cowls, bypass OGVs"),
    _M(name="Gamma TiAl", family="intermetallic", density=3900, E_GPa=((293, 170), (1033, 150)),
       yield_MPa=((293, 450), (1033, 380)), uts_MPa=((293, 550), (1033, 450)), T_max=1033, cte=11.0e-6, k=22.0, loss_factor=4e-4,
       cost_usd_per_kg=500, buildable="aerospace supply chain", uses="LPT blades (lightweight)"),
]}

# HX-4 component -> material, from the design study's heat assessment
HX4_PART_MATERIALS = [
    ("Intake surface, lip, flaps", "Ti-6Al-4V"), ("Nacelle cowls", "Carbon/BMI composite"), ("Fan stage-1 blades (hollow)", "Ti-6Al-4V"),
    ("Fan stage-2 blisk", "Ti-6Al-4V"), ("Fan case / containment", "Ti-6Al-4V"), ("HPC stages 1-5", "Ti-6242"),
    ("HPC stages 6-8 airfoils", "Udimet 720Li"), ("HPC rear disks", "Udimet 720Li"), ("Combustor liners", "SiC/SiC CMC"),
    ("HPT nozzle guide vanes", "SiC/SiC CMC"), ("HPT blades (TBC, film-cooled)", "CMSX-4 (single crystal)"),
    ("HPT disk rim", "Udimet 720Li"), ("LPT stage-1 blades", "CMSX-4 (single crystal)"), ("LPT stage-2 blades", "Mar-M247"),
    ("Lobed mixer", "Oxide/oxide CMC"), ("Nozzle flaps & seals", "Haynes 230"), ("Afterburner liner / flame holders", "Haynes 188"),
    ("Mixer-ejector walls", "Ti-6242"),
]

# what a private builder can realistically use for each function
BUILD_SUBSTITUTES = {
    "SiC/SiC CMC": "Hastelloy X / Haynes 230 sheet with more film-cooling air (or lower T4)",
    "CMSX-4 (single crystal)": "investment-cast Inconel 713C or Mar-M247 wheel, uncooled, with T4 held near 1150-1200 K",
    "Udimet 720Li": "Inconel 718 (age-hardened)",
    "Ti-6242": "Ti-6Al-4V (front) / Inconel 718 (rear)",
    "Oxide/oxide CMC": "Inconel 625 or SS 321 sheet",
    "Carbon/BMI composite": "aluminium or glass/epoxy (ground test only)",
    "Gamma TiAl": "Inconel 713C",
}


def get_material(name: str) -> Material:
    try:
        return MATERIALS[name]
    except KeyError:
        raise KeyError(f"unknown material '{name}'. Known: {', '.join(MATERIALS)}") from None


def best_material_for(T_metal, stress_Pa=0.0, life_h=1000, buildable_only=False, max_cost=None):
    """Rank materials that survive metal temperature T_metal (K) and stress for life_h hours."""
    order = {"hobby": 0, "machine shop": 1, "specialist": 2, "aerospace supply chain": 3}
    out = []
    for m in MATERIALS.values():
        if T_metal > m.T_max:
            continue
        if buildable_only and order[m.buildable] > 2:
            continue
        if max_cost and m.cost_usd_per_kg > max_cost:
            continue
        sy = m.yield_at(T_metal)
        sr = m.stress_for_life(T_metal, life_h) if m.lmp else None
        allow = min(sy / 1.5, sr / 1.5 if sr else 1e30)
        if stress_Pa and allow < stress_Pa:
            continue
        out.append({"material": m.name, "allowable_MPa": allow / 1e6, "specific_allowable": allow / m.density,
                    "T_margin_K": m.T_max - T_metal, "cost_usd_per_kg": m.cost_usd_per_kg, "buildable": m.buildable})
    return sorted(out, key=lambda r: (order[get_material(r["material"]).buildable], -r["specific_allowable"]))
