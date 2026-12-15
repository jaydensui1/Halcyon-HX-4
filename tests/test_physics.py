"""Thermodynamics, gas dynamics, atmosphere, chemistry and fuels."""
import math

import pytest

from hx4sim import atmosphere, chemistry, fuels, gasdyn, thermo


def test_isa_tropopause():
    T, P = atmosphere.isa(11000.0)
    assert T == pytest.approx(216.65, abs=0.01)
    assert P == pytest.approx(22632.0, rel=1e-3)


def test_isa_deviation_changes_temperature_only():
    T0, P0 = atmosphere.isa(3000.0)
    T1, P1 = atmosphere.isa(3000.0, 15.0)
    assert T1 - T0 == pytest.approx(15.0)
    assert P1 == pytest.approx(P0)


def test_normal_shock_mach2():
    s = gasdyn.normal_shock(2.0)
    assert s["pt"] == pytest.approx(0.7209, abs=1e-3)


def test_area_ratio_and_inverse():
    ar = gasdyn.area_ratio(2.0, 1.4)
    assert ar == pytest.approx(1.6875, abs=1e-3)
    assert gasdyn.mach_sup(ar, 1.4) == pytest.approx(2.0, abs=1e-4)


def test_cp_air_room_temperature():
    assert thermo.cp(300.0, 0.0) == pytest.approx(1005.0, rel=0.01)


@pytest.mark.parametrize("fuel,ref", [("Methane", 2224.8), ("Propane", 2265.9), ("Hydrogen", 2379.9)])
def test_adiabatic_flame_matches_cantera(fuel, ref):
    # reference: Cantera gri30 equilibrium at 298.15 K, 1 atm, phi = 1 (HP)
    t = chemistry.adiabatic_flame(fuel, phi=1.0)["T_ad"]
    assert t == pytest.approx(ref, abs=5.0)


def test_jet_a_stoichiometry():
    f = fuels.get_fuel("Jet-A")
    assert f.afr_stoich == pytest.approx(14.67, abs=0.05)


def test_blend_with_oil_lowers_lhv():
    b = fuels.blend({"Kerosene (1-K)": 0.95, "Turbine oil (ester)": 0.05})
    assert b.LHV < fuels.get_fuel("Kerosene (1-K)").LHV
    assert b.LHV > 42e6


def test_humidity_lowers_density():
    dry = atmosphere.FlightCondition(alt=0, dT=15)
    wet = atmosphere.FlightCondition(alt=0, dT=15, rh=1.0)
    assert wet.rho < dry.rho
