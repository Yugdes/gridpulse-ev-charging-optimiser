"""Day-ahead LP for one cluster (24 hourly steps), solved with HiGHS via scipy.linprog.
Full formulation in docs/MODEL.md. Units: energy MWh per hour, prices Rs/kWh, so the
objective is in Rs thousand."""
import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix
from . import params as P

V = ["g_iex", "g_disc", "re", "bc", "bd", "soc", "pf", "ps", "inv",
     "s_retail", "s_ride", "s_logistics", "s_swap",
     "o_retail", "i_retail", "o_ride", "i_ride", "o_logistics", "i_logistics", "o_swap", "i_swap"]
NV, T = len(V), 24
SEGS = ["retail", "ride", "logistics", "swap"]
ix = {v: i for i, v in enumerate(V)}


def col(v, t):
    return t * NV + ix[v]


def solve_day(d, c, use_shift=True):
    """d: dict of 24-length arrays: D_<seg>, re, iex, disc; scalars: price_<seg>.
    c: dict of scalars: G, Cdc, Psw, E, Pb, Epk, soc0, inv0, standby.
    Returns dict of 24-length arrays per variable, or None if the solve fails."""
    n = NV * T
    eta_c = eta_d = np.sqrt(P.BESS_RTE)
    lam, R = P.DIST_LOSS, P.RESERVE
    cost = np.zeros(n)
    lb, ub = np.zeros(n), np.full(n, np.inf)
    Er, Ec, Eb = [], [], []          # equality triplets (row, col, val)
    Ur, Uc, Ub = [], [], []
    beq, bub = [], []
    re_ = re_u = 0

    def eq(terms, rhs):
        nonlocal re_
        for cc, vv in terms: Er.append(re_); Ec.append(cc); Eb.append(vv)
        beq.append(rhs); re_ += 1

    def ub_(terms, rhs):
        nonlocal re_u
        for cc, vv in terms: Ur.append(re_u); Uc.append(cc); Ub.append(vv)
        bub.append(rhs); re_u += 1

    for t in range(T):
        C = lambda v: col(v, t)
        # objective (min cost - revenue + penalty)
        cost[C("g_iex")] = d["iex"][t]
        cost[C("g_disc")] = d["disc"][t]
        cost[C("bd")] = P.DEG_COST
        cost[C("bc")] = 0.01
        for s in SEGS:
            pr = d[f"price_{s}"]
            cost[C(f"s_{s}")] = -pr - P.VOLL
            cost[C(f"i_{s}")] = P.SHIFT_DISCOUNT * pr + P.VOLL
            cost[C(f"o_{s}")] = -P.VOLL
            cost[C(f"s_{s}")] += P.DEG_COST if s == "swap" else 0
            D = d[f"D_{s}"][t]
            ub[C(f"o_{s}")] = P.FLEX[s] * D if use_shift else 0
            ub[C(f"i_{s}")] = 2 * P.FLEX[s] * d[f"D_{s}"].mean() if use_shift else 0
            # served <= demand - out + in
            ub_([(C(f"s_{s}"), 1), (C(f"o_{s}"), 1), (C(f"i_{s}"), -1)], D)
        ub[C("re")] = d["re"][t]
        ub[C("bc")] = ub[C("bd")] = c["Pb"]
        lb[C("soc")], ub[C("soc")] = R * c["E"], c["E"]
        lb[C("inv")], ub[C("inv")] = R * c["Epk"], c["Epk"]
        # bus balance
        eq([(C("g_iex"), 1 - lam), (C("g_disc"), 1 - lam), (C("re"), 1 - lam), (C("bd"), 1), (C("bc"), -1),
            (C("pf"), -1), (C("ps"), -1)] + [(C(f"s_{s}"), -1 / P.ETA_DC) for s in SEGS[:3]], 0)
        # grid connection limit (open-access RE is wheeled through the same connection)
        ub_([(C("g_iex"), 1), (C("g_disc"), 1), (C("re"), 1)], c["G"])
        # charger and swap-rack limits with 5% kept uncommitted
        ub_([(C(f"s_{s}"), 1 / P.ETA_DC) for s in SEGS[:3]], (1 - R) * c["Cdc"])
        ub_([(C("pf"), 1), (C("ps"), 1)], (1 - R) * c["Psw"])
        # battery state of charge
        terms = [(C("soc"), 1), (C("bc"), -eta_c), (C("bd"), 1 / eta_d)]
        if t: terms.append((col("soc", t - 1), -(1 - P.BESS_AUX))); rhs = 0
        else: rhs = (1 - P.BESS_AUX) * c["soc0"]
        eq(terms, rhs)
        # pack inventory (charged energy) and C-rate on empty packs
        terms = [(C("inv"), 1), (C("pf"), -P.ETA_PACK_FAST), (C("ps"), -P.ETA_PACK_SLOW), (C("s_swap"), 1)]
        crate = [(C("pf"), 1 / P.PACK_C_FAST), (C("ps"), 1 / P.PACK_C_SLOW)]
        if t:
            terms.append((col("inv", t - 1), -(1 - c["standby"]))); rhs = 0
            ub_(crate + [(col("inv", t - 1), 1)], c["Epk"])
        else:
            rhs = (1 - c["standby"]) * c["inv0"]
            ub_(crate, c["Epk"] - c["inv0"])
        eq(terms, rhs)
    # daily shift must balance per segment
    for s in SEGS:
        eq([(col(f"i_{s}", t), 1) for t in range(T)] + [(col(f"o_{s}", t), -1) for t in range(T)], 0)
    # end-of-day storage: do not borrow from tomorrow
    lb[col("soc", T - 1)] = max(lb[col("soc", T - 1)], min(c["soc0"], 0.5 * c["E"]))
    lb[col("inv", T - 1)] = max(lb[col("inv", T - 1)], min(c["inv0"], 0.6 * c["Epk"]))

    A_eq = coo_matrix((Eb, (Er, Ec)), shape=(re_, n)).tocsr()
    A_ub = coo_matrix((Ub, (Ur, Uc)), shape=(re_u, n)).tocsr()
    r = linprog(cost, A_ub=A_ub, b_ub=bub, A_eq=A_eq, b_eq=beq, bounds=np.c_[lb, ub], method="highs")
    if r.status != 0:
        return None
    x = r.x.reshape(T, NV)
    return {v: x[:, i] for i, v in enumerate(V)}
