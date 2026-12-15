"""HX-4 cycle: golden values from the original design-study JavaScript model (run in Node)."""
import pytest

from hx4sim.engine import HX4Engine, SLS, cruise_cond, tsfc


@pytest.fixture(scope="module")
def eng():
    return HX4Engine()


def test_design_scale_and_airflow(eng):
    assert eng.des["W2"] == pytest.approx(1356.2026, rel=5e-4)
    assert eng.des["BPR"] == pytest.approx(1.36465, rel=5e-4)


def test_cruise_rating_matches_reference(eng):
    r = eng.rated(dict(cruise_cond(eng.d), noEj=True), "maxcont")
    o = r["o"]
    assert o["Fn"] == pytest.approx(233180.0, rel=1e-4)
    assert o["W2"] == pytest.approx(820.98, rel=5e-4)
    assert o["Wf"] == pytest.approx(6.6521, rel=5e-4)
    assert r["limit"] == "T4"
    assert 0.09 < tsfc(o) < 0.11


def test_sls_takeoff_rating_matches_reference(eng):
    r = eng.rated(dict(SLS, noEj=True), "takeoff")
    assert r["o"]["Fn"] == pytest.approx(732938.0, rel=2e-3)
    assert r["limit"] == "fan choke"


def test_afterburner_raises_thrust():
    e = HX4Engine({"ab_fit": True})
    r = e.rated(dict(SLS, noEj=True), "takeoff")
    w = e.with_afterburner(dict(SLS, noEj=True), 1.0, r)["o"]
    assert w["Fn"] > 1.6 * r["o"]["Fn"]
    assert w["T7"] == pytest.approx(2000.0, abs=1.0)
