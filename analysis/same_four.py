"""Sufficient-statistic implementation of the P3 matching and game resampling."""
import sqlite3
from itertools import combinations

import numpy as np

from possession_io import situation

MODELS = ("M1", "M2", "M3", "M4", "M5")
NAN = float("nan")


class PlayerData:
    def __init__(self, db, team, player, games, side):
        connection = sqlite3.connect(db)
        # Only integer indexing inside arrays. SQL joins always use original TEXT IDs.
        gi = {g: i for i,g in enumerate(games)}
        lines = {i: tuple(names.split(" | ")) for i,names in connection.execute("SELECT * FROM lineups")}
        self.four = {}
        self.on = {}
        lookup = {}
        for i, names in lines.items():
            keys = [lookup.setdefault(key,len(lookup)) for key in combinations(names,4)]
            self.four[i] = keys
            if player in names:
                self.on[i] = lookup[tuple(n for n in names if n != player)]
        own, opp, margin = ("own","opp","margin") if side == "offense" else ("opp","own","-margin")
        q = (f"SELECT game_id,{own},{opp},period,{margin},pts FROM stable WHERE {side}=? "
             f"AND game_id IN ({','.join('?' for _ in games)})")
        self.rows = [(gi[g],l,o,p,m,y) for g,l,o,p,m,y in connection.execute(q,[team,*games]) if l >= 0]
        connection.close()
        self.n_games = len(games)
        self.games = games
        self._buckets = {}

    def prepare(self, model, context=0, cutoff=5, garbage=0, season_games=None):
        by_game = model in ("M3","M4","M5")
        use_score = model in ("M2","M4")
        use_opp = model == "M5"
        # A score-specific subset has the same admission rule for M1 and M2.
        split_score = use_score or bool(context)
        key = (split_score, use_opp, cutoff, garbage, season_games)
        if key not in self._buckets:
            groups = {}
            for g, l, o, period, margin, pts in self.rows:
                if (use_opp and o < 0) or (garbage and period == 4 and abs(margin) >= garbage):
                    continue
                if season_games is not None and g not in season_games:
                    continue
                c = situation(margin,cutoff) if split_score else 0
                k = (g,l,c,o if use_opp else -1)
                if k in groups:
                    groups[k][0] += 1
                    groups[k][1] += pts
                else:
                    groups[k] = [1,pts]
            self._buckets[key] = groups
        available = self._buckets[key]
        ons, offs = [], []
        pool = set()
        for (g,l,c,o),(n,y) in available.items():
            if context and context != c:
                continue
            pool.add(g)
            extra = (g if by_game else -1,c if use_score else 0,o)
            if l in self.on:
                ons.append(((self.on[l], *extra), g,n,y))
            else:
                offs.append((self.four[l],extra,g,n,y))
        return Match(ons,offs,pool,self.n_games,by_game)


def _int(x):
    return np.array(x,dtype=np.intp)


class Match:
    def __init__(self, ons, offs, pool, n_games, by_game):
        self.pool, self.n_games, self.by_game = pool, n_games, by_game
        on_keys = {r[0] for r in ons}
        keys, off_rows, edge_o, edge_s = {}, [], [], []
        self.original_on = sum(r[2] for r in ons)
        self.original_off = sum(r[3] for r in offs)
        for fours,extra,g,n,p in offs:
            strata = []
            for four in fours:
                k = (four,*extra)
                if k in on_keys:
                    strata.append(keys.setdefault(k,len(keys)))
            if strata:
                edge_o.extend([len(off_rows)]*len(strata))
                edge_s.extend(strata)
                off_rows.append((g,n,p))
        self.keys = list(keys)
        self.k = len(keys)
        self.effect = self.equal = self.on_weighted = NAN
        self.on_games, self.off_games = set(), set()
        self.n_on = self.n_off = 0
        self.cell = {}
        if not self.k:
            return
        on_rows = [(keys[k],g,n,p) for k,g,n,p in ons if k in keys]
        self.si,self.og,self.onn,self.onp = _int(on_rows).T.copy()
        self.fg,self.ofn,self.ofp = _int(off_rows).T.copy()
        self.eo,self.es = _int(edge_o),_int(edge_s)
        self.on_games = set(self.og.tolist())
        self.off_games = set(self.fg.tolist())
        self.n_on, self.n_off = int(self.onn.sum()), int(self.ofn.sum())
        self.sg = _int([k[1] for k in keys])
        self.edge_g = self.fg[self.eo]
        self.edge_n, self.edge_p = self.ofn[self.eo], self.ofp[self.eo]
        on_n = np.bincount(self.si, self.onn, minlength=self.k)
        on_p = np.bincount(self.si, self.onp, minlength=self.k)
        edge_weight = 1 / np.bincount(self.eo)[self.eo]
        off_n = np.bincount(self.es, self.edge_n * edge_weight, minlength=self.k)
        off_p = np.bincount(self.es, self.edge_p * edge_weight, minlength=self.k)
        assert np.isclose(off_n.sum(),self.n_off) and np.all(on_n > 0) and np.all(off_n > 0)
        effects = 100 * (on_p/on_n - off_p/off_n)
        weight = on_n * off_n / (on_n+off_n)
        self.effect = float(np.average(effects,weights=weight))
        self.equal = float(effects.mean())
        self.on_weighted = float(np.average(effects,weights=on_n))
        self.cell = dict(zip(self.keys, zip(on_n,off_n,effects)))
        if by_game:
            self.gnum = np.bincount(self.sg,effects*weight,minlength=n_games)
            self.gden = np.bincount(self.sg,weight,minlength=n_games)

    def passes(self, possessions=100, games=10):
        return min(self.n_on,self.n_off) >= possessions and min(len(self.on_games),len(self.off_games)) >= games

    def info(self):
        return dict(effect=self.effect, matched_on=self.n_on, matched_off=self.n_off,
                    on_games=len(self.on_games), off_games=len(self.off_games),
                    matched_games=len(self.on_games | self.off_games), shared_games=len(self.on_games & self.off_games),
                    same_four_groups=len({k[0] for k in self.keys}), matched_strata=self.k,
                    on_coverage=self.n_on/self.original_on if self.original_on else NAN,
                    off_coverage=self.n_off/self.original_off if self.original_off else NAN,
                    passes_sample=self.passes(), high_sample=self.passes(200,15))

    def resample(self, draws):
        result = np.full(len(draws), np.nan)
        if not self.k:
            return result
        if self.by_game:
            # Repeating a same-game stratum multiplies numerator and denominator equally.
            den = draws @ self.gden
            return np.divide(draws @ self.gnum,den,out=result,where=den>0)
        # Refit matched edges and fractional OFF reuse for every draw. Reduce each
        # batch of independent resamples via bincount with disjoint stratum indices.
        batch = min(64,max(1,50000//max(len(self.eo),len(self.si))))
        for start in range(0,len(draws),batch):
            d = draws[start:start+batch]
            index = np.arange(len(d))[:,None]
            def bins(ids, size, w):
                flat_ids = (ids + index*size).ravel()
                return np.bincount(flat_ids,w.ravel(),minlength=len(d)*size).reshape(len(d),size)
            mult = d[:,self.og]
            a = bins(self.si,self.k,mult*self.onn)
            ay = bins(self.si,self.k,mult*self.onp)
            active = a[:,self.es] > 0
            reuse = bins(self.eo,len(self.fg),active)
            ew = d[:,self.edge_g] * active / np.maximum(reuse[:,self.eo],1)
            b = bins(self.es,self.k,ew*self.edge_n)
            by = bins(self.es,self.k,ew*self.edge_p)
            # Algebraically, overlap*(a_y/a-b_y/b) = (a_y*b-b_y*a)/(a+b).
            ab = np.where(a+b>0,a+b,1.0)
            num = (100*(ay*b-by*a)/ab).sum(axis=1)
            den = (a*b/ab).sum(axis=1)
            np.divide(num,den,out=result[start:start+len(d)],where=den>0)
        return result


def summarize(draws, minimum=0.90):
    valid = draws[np.isfinite(draws)]
    rate = len(valid)/len(draws) if len(draws) else NAN
    enough = len(valid) >= 2 and rate >= minimum
    bounds = np.percentile(valid,[2.5,97.5]) if enough else [NAN,NAN]
    return dict(ci_low=bounds[0],ci_high=bounds[1],bootstrap_se=valid.std(ddof=1) if enough else NAN,
                bootstrap_reps=len(draws),valid_reps=len(valid),valid_rate=rate)


def common_support(off, defense, minimum=5):
    cells = []
    for key in off.cell.keys() & defense.cell.keys():
        a,b,x = off.cell[key]
        c,d,y = defense.cell[key]
        if min(a,b,c,d) >= minimum:
            cells.append((a,b,c,d,x-y))
    if not cells:
        return dict(common_strata=0, common_net_effect=NAN, common_off_on=0., common_off_off=0.,
                    common_def_on=0., common_def_off=0.)
    values = np.array(cells)
    weights = 1 / (1/values[:,:4]).sum(axis=1)
    return dict(common_strata=len(cells), common_net_effect=np.average(values[:,4],weights=weights),
                **dict(zip(("common_off_on","common_off_off","common_def_on","common_def_off"),values[:,:4].sum(axis=0))))
