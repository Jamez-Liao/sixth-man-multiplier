"""Phase 0 gates and P2 paired whole-game computations."""
from pathlib import Path

import numpy as np
import pandas as pd

from possession_io import CONTEXTS, PK, STATES
from same_four import NAN, PlayerData, summarize

JOB_KEYS = PK + ["model","context"]
MEASURES = ("offense","defense","net")


def values_equal(left, right, tolerance):
    a,b = np.array(left,dtype=float),np.array(right,dtype=float)
    assert a.shape == b.shape and np.array_equal(np.isfinite(a),np.isfinite(b)), "Missingness mismatch"
    valid = np.isfinite(a)
    error = np.max(np.abs(a[valid]-b[valid]),initial=0)
    assert error <= tolerance, (float(error),tolerance)
    return float(error)


def ratios(counts):
    n,y = counts[...,0], counts[...,1]
    return np.divide(100.*y,n,out=np.full(n.shape,NAN),where=n>0)


def basic_rows(game, screen, off, defense=None):
    """Keep original P2 ordered game draws, including its restriction to screened pairs."""
    rng = np.random.default_rng(20261202)
    ref = screen.set_index(PK)
    basic, context = [], []
    for (t,p),ii in game.groupby(PK,sort=True).indices.items():
        n = len(ii)
        a = off[ii,0]
        sides = [("offense",a)]
        if defense is not None:
            sides += [("defense",defense[ii,0])]
        row = dict(team_id=t,player=p,season="2025-2026",reserve_games=n)
        for side,cube in sides:
            total = cube.sum(axis=0)
            for st,(count,pts) in zip(STATES,total):
                row[f"{side}_{st}_possessions"] = int(count)
                row[f"{side}_{st}_points"] = int(pts)
            row[f"{side}_on_games"],row[f"{side}_off_games"] = (cube[:,:2,0]>0).sum(axis=0)
            row[f"{side}_classified_games"] = int((cube[:,:2,0].sum(axis=1)>0).sum())
            on,of = ratios(total[:2])
            rating = "ortg" if side == "offense" else "drtg"
            row[rating+"_on"],row[rating+"_off"] = on,of
            row[side+"_effect" if side=="offense" else "defense_impact"] = (on-of) if side=="offense" else (of-on)
        passed = n >= 20 and min(row["offense_on_possessions"],row["offense_off_possessions"]) >= 500
        assert passed == ref.loc[(t,p),"passes_sample_threshold"]
        row["passes_existing_offense_threshold"] = passed
        draws = {}
        if passed:
            mult = rng.multinomial(n,np.repeat(1/n,n),size=1000)
        for side,cube in sides:
            reps = np.empty(0)
            if passed:
                sampled = (mult @ cube[:,:2,:].reshape(n,4)).reshape(-1,2,2)
                rating = ratios(sampled)
                reps = (rating[:,0]-rating[:,1]) * (1 if side=="offense" else -1)
            draws[side] = reps
        if defense is not None:
            row["defensive_rating_difference"] = -row["defense_impact"]
            row["net_rating_on"] = row["ortg_on"]-row["drtg_on"]
            row["net_rating_off"] = row["ortg_off"]-row["drtg_off"]
            row["net_effect"] = row["net_rating_on"]-row["net_rating_off"]
            assert np.isclose(row["net_effect"],row["offense_effect"]+row["defense_impact"],equal_nan=True)
            draws["net"] = draws["offense"]+draws["defense"]
            dpass = n>=20 and min(row["defense_on_possessions"],row["defense_off_possessions"])>=500
            row["passes_analogous_defense_threshold"] = dpass
            row["passes_provisional_two_way_threshold"] = dpass and passed
            for ctx,label in enumerate(CONTEXTS):
                obs,ctx_draws = {},{}
                for side,src in (("offense",off),("defense",defense)):
                    each = src[ii,ctx,:2]
                    both = each.sum(axis=0)
                    on_val,off_val = ratios(both)
                    obs[side] = on_val-off_val if side=="offense" else off_val-on_val
                    obs[side+"_on"],obs[side+"_off"] = both[:,0]
                    if passed:
                        sampled = ratios((mult @ each.reshape(n,4)).reshape(-1,2,2))
                        ctx_draws[side] = (sampled[:,0]-sampled[:,1])*(1 if side=="offense" else -1)
                ctx_ci = summarize(ctx_draws["offense"]+ctx_draws["defense"],minimum=0) if passed else summarize(np.empty(0))
                context.append(dict(team_id=t,player=p,context=label,basic_net_on_off=obs["offense"]+obs["defense"],
                               basic_offense_effect=obs["offense"],basic_defense_impact=obs["defense"],
                               basic_net_ci_low=ctx_ci["ci_low"],basic_net_ci_high=ctx_ci["ci_high"],
                               basic_net_valid_reps=ctx_ci["valid_reps"],
                               **{"basic_"+k+"_possessions":v for k,v in obs.items() if k.endswith(("_on","_off"))}))
        for side,rep in draws.items():
            # P2 takes percentiles for any nonempty valid set.
            summary = summarize(rep,minimum=0)
            if np.isfinite(rep).sum()==1:
                summary["ci_low"] = summary["ci_high"] = rep[np.isfinite(rep)][0]
            row.update({side+"_"+k:v for k,v in summary.items()})
        basic.append(row)
    return pd.DataFrame(basic),pd.DataFrame(context)


def check_basic(cache,game,screen):
    cube = np.load(cache/"offense.npy",mmap_mode="r")
    checks = {}
    for j,s in enumerate(STATES):
        for h,col in enumerate(("possessions","points")):
            checks["game_"+s+"_"+col] = values_equal(cube[:,0,j,h],game[s+"_"+col],0)
    b,_ = basic_rows(game,screen,cube)
    r = screen.merge(b,on=PK,validate="1:1",suffixes=("_ref",""))
    for target,result in [("on_efficiency","ortg_on"),("off_efficiency","ortg_off"),("basic_on_off","offense_effect"),
                          ("bootstrap_ci_low","offense_ci_low"),("bootstrap_ci_high","offense_ci_high"),
                          ("bootstrap_valid_reps","offense_valid_reps"),("reserve_games_ref","reserve_games"),
                          ("games_with_on","offense_on_games"),("games_with_off","offense_off_games")]:
        checks[target] = values_equal(r[target],r[result],5.1e-9)
    for s in STATES:
        for f in ("points","possessions"):
            k = s+"_"+f
            checks[k] = values_equal(r[k],r["offense_"+k],0)
    ranks = r.offense_effect.where(r.passes_existing_offense_threshold).rank(ascending=False,method="min")
    checks["screening_rank"] = values_equal(r.screening_rank,ranks,0)
    return checks


def build_jobs(pkg, game, screen):
    ref = pkg.table("P3_Advanced/person3_final_outputs/dashboard_all_models.csv")
    assert not ref.duplicated(JOB_KEYS).any()
    ref["seed"] = 42+np.arange(1,len(ref)+1)
    chosen = ref[ref.context_type.ne("Game Half")].copy()
    allowed = set(screen.loc[screen.passes_sample_threshold,PK].itertuples(index=False,name=None))
    pools = game.groupby(PK).game_id.apply(lambda x: sorted(x))
    tasks = []
    for i,((team,player),g) in enumerate(chosen.groupby(PK,sort=True)):
        assert (team,player) in allowed and len(g)==11
        games = pools[team,player]
        # P3 uses all reserve games that had at least one P2 eligible ON or OFF row.
        ix = (game.team_id==team)&(game.player==player)
        assert (game.loc[ix,["on_possessions","off_possessions"]].sum(axis=1)>0).all()
        tasks.append((i,team,player,games,list(g[["model","context","seed"]].itertuples(index=False,name=None))))
    assert len(tasks)==len(allowed)
    return tasks,chosen


def game_draws(n,seed):
    return np.random.default_rng(seed).multinomial(n,np.full(n,1/n),size=1000)


def run_offensive_task(args):
    cache,task = args
    i,t,p,games,jobs = task
    data = PlayerData(cache/"possessions.sqlite",t,p,games,"offense")
    rows,rep_store = [],{}
    for model,ctx,seed in jobs:
        match = data.prepare(model,CONTEXTS.index(ctx))
        reps = match.resample(game_draws(len(games),seed)) if match.passes() else np.empty(0)
        label = model+str(CONTEXTS.index(ctx))
        rep_store[label] = reps
        rows.append(dict(team_id=t,player=p,model=model,context=ctx,**match.info(),**summarize(reps)))
    np.savez(cache/f"reps_{i}.npz",**rep_store)
    return rows


def check_advanced(observed,ref):
    d = ref.merge(observed,on=JOB_KEYS,how="outer",validate="1:1",indicator=True,suffixes=("_ref",""))
    assert d._merge.eq("both").all()
    fields = {"advanced_on_off":"effect","matched_on_ref":"matched_on","matched_off_ref":"matched_off",
              "matched_games_ref":"matched_games","on_games_ref":"on_games","off_games_ref":"off_games",
              "same_four_groups_ref":"same_four_groups","on_coverage_ref":"on_coverage","off_coverage_ref":"off_coverage",
              "passes_sample_ref":"passes_sample","bootstrap_reps_ref":"bootstrap_reps","valid_bootstrap_reps":"valid_reps",
              "bootstrap_valid_rate":"valid_rate","ci_low_ref":"ci_low","ci_high_ref":"ci_high","bootstrap_se_ref":"bootstrap_se"}
    checks = {}
    for old,new in fields.items():
        try:
            checks[new] = values_equal(d[old],d[new],1e-8)
        except AssertionError:
            eq = np.isclose(d[old].astype(float),d[new].astype(float),atol=1e-8,rtol=0,equal_nan=True)
            raise AssertionError(d.loc[~eq,JOB_KEYS+[old,new]].head().to_string(index=False)) from None
    return checks
