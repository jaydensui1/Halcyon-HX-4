import pytest

from hx4sim import calibrate, demonstrator as demo


def test_recovers_compressor_efficiency_from_synthetic_runs():
    des = demo.design()
    truth = calibrate._with(des, {"eta_c": 0.72, "eta_t": 0.82})
    pts = (1.0, 0.9, 0.8, 0.7)
    rows, x = [], None
    for N in pts:
        s = demo.at_speed(truth, N, None, x)
        x = s["x"]
        o = s["o"]
        rows.append({"rpm": N * des["geo"]["N_rpm"], "thrust_N": o["Fn"], "fuel_g_s": o["Wf"] * 1e3, "EGT_C": o["EGT"] - 273.15,
                     "T_amb_C": 15.0, "P_amb_kPa": 101.325})
    res = calibrate.calibrate(rows, des, params=("eta_c", "eta_t"), maxiter=60)
    assert res["rms_after"] < res["rms_before"]
    assert res["params"]["eta_c"] == pytest.approx(0.72, abs=0.02)
