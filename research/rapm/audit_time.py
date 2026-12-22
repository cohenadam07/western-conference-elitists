import gzip, json, time, numpy as np, pandas as pd, scipy.sparse as sp
def load(s):
    d = json.load(gzip.open(f"public/bcs/data/stints/{s}.json.gz")); st = pd.DataFrame(d["rows"], columns=d["columns"]); st["gid"] = st.gid.astype(str)
    g = json.load(gzip.open(f"public/bcs/data/games/{s}.json.gz")); gm = pd.DataFrame(g["rows"], columns=g["columns"]); gm["gid"] = gm.gid.astype(str)
    st = st[st.gid.isin(set(gm.loc[gm.type == "RS", "gid"]))]
    st = st[st.home5.map(len).eq(5) & st.away5.map(len).eq(5)]
    R = []
    for r in st.itertuples():
        if r.poss_home > 0: R.append((r.home5, r.away5, 1.0, r.poss_home, r.pts_home, r.gid))
        if r.poss_away > 0: R.append((r.away5, r.home5, 0.0, r.poss_away, r.pts_away, r.gid))
    return R
def fit(R, lam):
    ids = sorted({p for r in R for p in r[0] + r[1]}); ix = {p: i for i, p in enumerate(ids)}; n = len(ids)
    I, J, V = [], [], []
    for k, r in enumerate(R):
        for p in r[0]: I.append(k); J.append(ix[p]); V.append(1.0)
        for p in r[1]: I.append(k); J.append(n + ix[p]); V.append(-1.0)
        I.append(k); J.append(2 * n); V.append(r[2]); I.append(k); J.append(2 * n + 1); V.append(1.0)
    X = sp.csr_matrix((V, (I, J)), shape=(len(R), 2 * n + 2))
    w = np.array([r[3] for r in R], float); y = np.array([100.0 * r[4] / r[3] for r in R])
    XtW = X.T.multiply(w).tocsr(); A = (XtW @ X).toarray(); b = XtW @ y
    P = np.full(2 * n + 2, lam); P[-2:] = 0
    t = time.time(); beta = np.linalg.solve(A + np.diag(P), b); dt = time.time() - t
    return beta, n, dt
for label, seasons in (("2025-26", ["2025-26"]), ("3yr 2023-26", ["2023-24", "2024-25", "2025-26"])):
    t0 = time.time(); R = sum((load(s) for s in seasons), []); tl = time.time() - t0
    t0 = time.time(); beta, n, dt = fit(R, 3000.0); tf = time.time() - t0
    print(f"{label}: rows {len(R):,}, players {n}, unknowns {2*n+2}, load {tl:.1f}s, build+solve {tf:.2f}s (solve alone {dt:.3f}s)")
