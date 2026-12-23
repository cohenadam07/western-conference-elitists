"""The fit over many seasons (the yearly build only; the daily refresh has its own small solver in season.py).

One ridge regression per model. Each season's cross-products are kept apart, so a fit on any set of seasons is a sum,
and the system is solved by conjugate gradients with the smaller blocks solved exactly as a starting point.
"""
import numpy as np
import scipy.sparse as sp
from scipy.linalg import cho_factor, cho_solve

import spec

WIDE = ('SKs', 'OLs', 'D', 'GAME', 'SK')     # thousands of men each: too many to solve exactly


def usual(keys):
    """The most common value of each partly recorded feature. It is the zero line, so that being charted at all never
    carries a number of its own."""
    drop = set()
    feats = np.array([k.split('=')[0] + '|' + (k[-1] if k.startswith(('box=', 'rush=')) else '') for k in keys])
    for f in np.unique(feats):
        v, c = np.unique(keys[feats == f], return_counts=True)
        drop.add(v[c.argmax()])
    return drop


class History:
    def __init__(self, blocks, y, chunk, model):
        self.y, self.chunk, self.model = np.asarray(y, float), np.asarray(chunk), model
        self.names, self.levels, self.at, mats, o = [], {}, {}, [], 0
        for b, (r, k, w) in blocks.items():
            if b != 'c:season' and b not in spec.SPREAD[model] and b[2:] not in [t for t in spec.TALENTS[model]
                                                                                if b[:2] == 't:']:
                continue
            if b in ('c:design', 'c:box', 'c:coverage', 'c:personnel') and len(k):
                keep = ~np.isin(k, list(usual(k)))
                r, k, w = r[keep], k[keep], w[keep]
            lv, c = np.unique(k, return_inverse=True)
            self.names.append(b)
            self.levels[b], self.at[b] = lv, slice(o, o + len(lv))
            mats.append(sp.csr_matrix((w, (r, c)), shape=(len(self.y), len(lv))))
            o += len(lv)
        self.X = sp.hstack(mats).tocsr()
        self.gram = {}
        for s in np.unique(self.chunk):
            i = np.where(self.chunk == s)[0]
            x = self.X[i]
            self.gram[s] = ((x.T @ x).tocsr(), x.T @ self.y[i])
        self.pen = np.concatenate([np.full(len(self.levels[b]), spec.NOISE[model]
                                           / spec.SPREAD[model].get(b, spec.FLAT) ** 2) for b in self.names])

    def fit(self, chunks, tol=1e-7):
        """The effects, learned from these chunks only."""
        A = sum(self.gram[s][0] for s in chunks).tocsr()
        rhs = sum(self.gram[s][1] for s in chunks)
        d = A.diagonal()
        small = np.concatenate([np.arange(self.at[b].start, self.at[b].stop) for b in self.names
                                if b not in WIDE and len(self.levels[b]) < 2200])
        cf = cho_factor(A[small][:, small].toarray() + np.diag(self.pen[small] + 2e-3 * d[small] + 1e-3))

        def near(r):
            z = r / (d + self.pen)
            z[small] = cho_solve(cf, r[small])
            return z
        x, r = np.zeros(len(rhs)), rhs.copy()
        z = near(r)
        p, rz, stop = z.copy(), r @ z, tol * np.linalg.norm(rhs)
        for _ in range(3000):
            if np.linalg.norm(r) < stop:
                self.seen = d
                return x
            q = A @ p + self.pen * p
            a = rz / (p @ q)
            x += a * p
            r -= a * q
            z = near(r)
            new = r @ z
            p, rz = z + new / rz * p, new
        raise RuntimeError('adjusted EPA: the %s fit did not converge' % self.model)

    def part(self, b, block, rows=slice(None)):
        if block not in self.at:
            return 0.0
        s = self.at[block]
        return self.X[rows][:, s] @ b[s]
