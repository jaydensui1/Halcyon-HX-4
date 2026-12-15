"""HX-4D demonstrator, sequences, qualification, fuel system and noise."""
import pytest

from hx4sim import acoustics, demonstrator as demo, mission, sequences as S, structures


@pytest.fixture(scope="module")
def des():
    return demo.design()


@pytest.fixture(scope="module")
def line(des):
    return S.RunningLine.from_demonstrator(des)


def test_design_point(des):
    o = des["o"]
    assert 380 < o["Fn"] < 460
    assert o["EGT"] <= des["d"]["EGTmax"] + 1
    assert 40000 < des["geo"]["N_rpm"] < 90000


def test_afterburner_augments(des):
    w = demo.offdesign(des, des["o"]["T4"], {"T0": 288.15, "P0": 101325.0, "M0": 0.0, "ab": 1.0}, des["x"])["o"]
    assert w["Fn"] > 1.25 * des["o"]["Fn"]
    assert w["A8"] > des["geo"]["A8"]


def test_running_line_monotonic(line):
    assert all(b > a for a, b in zip(line.Fn, line.Fn[1:]))
    assert all(s > 0.05 for s in line.SM)


def _hw(des, line):
    return S.Hardware.sized_for(line, S.spool_inertia_demonstrator(des))


def test_nominal_sequence_passes(des, line):
    R = S.simulate(line, _hw(des, line))
    assert R.aborted is None
    assert all(c["pass"] for c in R.checks), [c for c in R.checks if not c["pass"]]


@pytest.mark.parametrize("fault,key", [("no_lightoff", "no light-off"), ("hot_start", "hot start")])
def test_start_faults_abort(des, line, fault, key):
    R = S.simulate(line, _hw(des, line), faults=(fault,))
    assert R.aborted and key in R.aborted


def test_stuck_nozzle_inhibits_afterburner_without_surge(des, line):
    R = S.simulate(line, _hw(des, line), faults=("a8_stuck",))
    assert not R.aborted
    assert any("AB INHIBIT" in e[1] for e in R.events)


def test_rotor_margins(des):
    r = structures.demonstrator_rotor(des)
    assert r["impeller"]["burst_margin"] > 1.25
    assert r["turbine"]["burst"]["burst_margin"] > 1.25
    assert r["shaft"]["critical_margin"] >= 1.2


def test_fuel_system(des, line):
    fs = mission.fuel_system(des, line)
    assert fs["pump_pressure_bar"] > des["o"]["P3"] / 1e5
    assert fs["line_ID_mm"] > 3


def test_noise_falls_with_distance(des):
    near = acoustics.simple_engine_observer(des["o"], 10, 135)["dBA"]
    far = acoustics.simple_engine_observer(des["o"], 100, 135)["dBA"]
    assert near - far > 18
