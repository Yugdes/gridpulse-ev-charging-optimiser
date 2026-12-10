"""Key checks: energy balance, 5% reserve, +/-20% price band. Run: python -m pytest tests -q"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src import params as P, simulate as S, data_gen, forecast
from src.optimizer import solve_day

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _day():
    h = np.arange(24)
    peak = 1 + 0.8 * np.exp(-((h - 19) ** 2) / 6)
    d = {f"D_{s}": 20 * peak for s in S.SEGS}
    d.update(re=np.clip(30 * np.sin(np.pi * (h - 6) / 12), 0, None) + 5, iex=3 + 6 * (peak - 1) / 0.8,
             disc=np.full(24, 6.0))
    d.update({f"price_{s}": P.PRICE.get(s, P.SWAP_PRICE) for s in S.SEGS})
    c = dict(G=70.0, Cdc=90.0, Psw=60.0, E=60.0, Pb=30.0, Epk=40.0, soc0=30.0, inv0=30.0, standby=0.004)
    return d, c


def test_lp_energy_balance():
    d, c = _day()
    x = solve_day(d, c)
    assert x is not None
    supply = (1 - P.DIST_LOSS) * (x["g_iex"] + x["g_disc"] + x["re"]) + x["bd"]
    use = x["bc"] + x["pf"] + x["ps"] + (x["s_retail"] + x["s_ride"] + x["s_logistics"]) / P.ETA_DC
    assert np.allclose(supply, use, atol=1e-6)
    assert np.all(x["g_iex"] + x["g_disc"] + x["re"] <= c["G"] + 1e-6)
    assert np.all(x["re"] <= d["re"] + 1e-6)


def test_lp_reserve_kept():
    d, c = _day()
    x = solve_day(d, c)
    assert np.all(x["soc"] >= P.RESERVE * c["E"] - 1e-6)
    assert np.all(x["inv"] >= P.RESERVE * c["Epk"] - 1e-6)
    dc_in = (x["s_retail"] + x["s_ride"] + x["s_logistics"]) / P.ETA_DC
    assert np.all(dc_in <= (1 - P.RESERVE) * c["Cdc"] + 1e-6)
    assert np.all(x["pf"] + x["ps"] <= (1 - P.RESERVE) * c["Psw"] + 1e-6)


def _sim(days):
    df = data_gen.load(); fc = forecast.load(os.path.join(ROOT, "results"))
    A, F, cp = S.arrays(df, fc, 1.5)
    return S.run(A, F, cp, "ai", 0.004, 0, days=days, record=True), cp


def test_sim_reserve_balance_and_price_band():
    r, cp = _sim(range(120, 134))
    rec = r["rec"]
    assert rec["inv"].min() >= P.RESERVE - 1e-6          # packs: 5% always held back
    assert rec["soc"].min() >= P.RESERVE - 1e-6          # stationary battery
    assert np.all(rec["served"] <= rec["demand"] + 1e-6)
    K = r["K"]
    assert np.all(K["input"] > K["served"])              # no free energy: losses are positive
    assert 0 < r["total"]["loss_pct"] < 20
    daily = rec["price"].reshape(-1, 24, rec["price"].shape[1]).mean(1)
    ratio = daily[1:] / daily[:-1]
    assert ratio.max() <= 1 + P.PRICE_BAND + 1e-6 and ratio.min() >= 1 - P.PRICE_BAND - 1e-6
