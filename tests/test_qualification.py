"""Test batteries run end-to-end and grade every item."""
import pytest

from hx4sim import qualification as Q


@pytest.mark.slow
def test_demonstrator_battery_has_no_failures():
    B = Q.demonstrator_battery()
    assert len(B.results) > 40
    assert B.counts["FAIL"] == 0, [r.row() for r in B.results if r.status == "FAIL"]


def test_hx4_battery_quick():
    B = Q.hx4_battery(quick=True)
    ids = {r.id for r in B.results}
    assert "P1" in ids and "E1" in ids
    assert B.counts["FAIL"] == 0, [r.row() for r in B.results if r.status == "FAIL"]
