"""Joint game draws, M2 sensitivity variants, and parallel Net evidence labels."""
from math import erfc, sqrt

import numpy as np
import pandas as pd

from possession_io import CONTEXTS, PK
from reconcile import game_draws
from same_four import NAN, PlayerData, common_support, summarize


def game_influence(a,d,baseline):
    result = dict(loo_games_tested=0,loo_valid_estimates=0,loo_valid_rate=NAN,loo_min=NAN,loo_max=NAN,
                  loo_max_absolute_change=NAN,loo_same_sign_rate=NAN,most_influential_game=None)
    if not a.passes() or (d is not None and not d.passes()):
        return result
    selected = np.array(sorted(a.pool if d is None else a.pool | d.pool))
    draws = np.ones((len(selected),a.n_games),dtype=int)
    draws[np.arange(len(selected)),selected] = 0
    estimates = a.resample(draws)
    if d is not None:
        estimates -= d.resample(draws)
    valid = np.isfinite(estimates)
    result.update(loo_games_tested=len(selected),loo_valid_estimates=int(valid.sum()),loo_valid_rate=valid.mean())
    if valid.any():
        estimates = estimates[valid]
        change = np.abs(estimates-baseline)
        result.update(loo_min=estimates.min(),loo_max=estimates.max(),loo_max_absolute_change=change.max(),
                      loo_same_sign_rate=(np.sign(estimates)==np.sign(baseline)).mean(),
                      most_influential_game=int(selected[valid][np.argmax(change)]))
    return result


def run_two_way_task(args):
    cache,task,early_games = args
    i,t,p,games,jobs = task
    left = PlayerData(cache/"possessions.sqlite",t,p,games,"offense")
    right = PlayerData(cache/"possessions.sqlite",t,p,games,"defense")
    assert left.four == right.four
    pairs,rows,variants = {},[],[]
    saved = np.load(cache/f"reps_{i}.npz")
    for model,context,seed in jobs:
        ctx = CONTEXTS.index(context)
        a,d = left.prepare(model,ctx),right.prepare(model,ctx)
        pairs[model,ctx] = a,d
        ar = saved[model+str(ctx)]
        dr = -d.resample(game_draws(len(games),seed)) if d.passes() else np.empty(0)
        joint = ar+dr if len(ar) and len(dr) else np.empty(0)
        # Each array is indexed by the same P3 multinomial draw for this job.
        row = dict(team_id=t,player=p,model=model,context=context,bootstrap_seed=seed,
                   offense_effect=a.effect,defensive_rating_difference=d.effect,defense_impact=-d.effect,
                   net_effect=a.effect-d.effect,passes_provisional_two_way_threshold=a.passes() and d.passes(),
                   high_two_way_sample=a.passes(200,15) and d.passes(200,15),
                   matched_games_both_orientations=len((a.on_games|a.off_games)&(d.on_games|d.off_games)))
        for side,obj,rep in [("offense",a,ar),("defense",d,dr)]:
            row.update({side+"_"+k:v for k,v in obj.info().items() if k!="effect"})
            row.update({side+"_"+k:v for k,v in summarize(rep).items()})
        row.update({"net_"+k:v for k,v in summarize(joint).items()})
        if model=="M2":
            row.update(common_support(a,d))
            for prefix, side, baseline in (("",d,row["net_effect"]),("offense_",None,a.effect)):
                loo = game_influence(a,side,baseline)
                ix = loo["most_influential_game"]
                if ix is not None:
                    loo["most_influential_game"] = games[ix]
                row.update({prefix+k:v for k,v in loo.items()})
        rows.append(row)
    saved.close()
    early = frozenset(j for j,g in enumerate(games) if g in early_games)
    late = frozenset(range(len(games))) - early
    for ctx,context in enumerate(CONTEXTS):
        base_a,base_d = pairs["M2",ctx]
        base = base_a.effect-base_d.effect
        if ctx:
            for data,base_match in ((left,base_a),(right,base_d)):
                same_four = data.prepare("M1",ctx)
                assert (same_four.n_on,same_four.n_off)==(base_match.n_on,base_match.n_off)
                assert np.isclose(same_four.effect,base_match.effect,atol=1e-10,rtol=0,equal_nan=True)
        def variant(family,name,a,d,method="effect",baseline=False):
            x,y = getattr(a,method),getattr(d,method)
            net = x-y
            comparable = a.passes() and d.passes() and base_a.passes() and base_d.passes()
            variants.append(dict(team_id=t,player=p,context=context,test_type=family,variant=name,
                 offense_effect=x,defense_impact=-y,net_effect=net,
                 offense_matched_on=a.n_on,offense_matched_off=a.n_off,
                 defense_matched_on=d.n_on,defense_matched_off=d.n_off,
                 offense_on_games=len(a.on_games),offense_off_games=len(a.off_games),
                 defense_on_games=len(d.on_games),defense_off_games=len(d.off_games),
                 comparable=comparable,baseline_repeat=baseline,
                 same_direction=(np.sign(base)==np.sign(net)) if comparable else None,
                 absolute_change=abs(net-base) if comparable else NAN))
        for n in (3,5,7):
            a,d = (base_a,base_d) if n==5 else (left.prepare("M2",ctx,cutoff=n),right.prepare("M2",ctx,cutoff=n))
            variant("Score Margin Threshold",f"+/-{n} points",a,d,baseline=n==5)
        for n in (15,20):
            variant("Garbage Time",f"Exclude Q4 margin >= {n}",left.prepare("M2",ctx,garbage=n),right.prepare("M2",ctx,garbage=n))
        for method,label in (("effect","Overlap Weight"),("equal","Equal Group Weight"),("on_weighted","ON Possession Weight")):
            variant("Weighting Method",label,base_a,base_d,method,baseline=method=="effect")
        for model in (("M1","M3","M4","M5") if ctx==0 else ("M4",)):
            variant("Model Robustness",model,*pairs[model,ctx])
        for sub,label in ((early,"Early Season"),(late,"Late Season")):
            variant("Season Stability",label,left.prepare("M2",ctx,season_games=sub),right.prepare("M2",ctx,season_games=sub))
    return rows,variants


def build_evidence(jobs,variants,original):
    k = PK+["context"]
    main = jobs[jobs.model.eq("M2")].copy()
    original = original[k+["advanced_on_off","ci_low","ci_high","passes_sample","evidence_strength",
                           "evidence_direction","holm_adjusted_p","dashboard_effect","context_basic_on_off"]].rename(columns={
        "advanced_on_off":"original_p3_offense_effect","ci_low":"original_p3_offense_ci_low","ci_high":"original_p3_offense_ci_high",
        "passes_sample":"original_p3_offense_passes_sample","evidence_strength":"existing_offensive_evidence_label",
        "evidence_direction":"existing_offensive_evidence_direction","holm_adjusted_p":"original_p3_offense_holm_p",
        "dashboard_effect":"original_p3_offense_display_effect","context_basic_on_off":"original_p3_stable_offense_basic"})
    main = main.merge(original,on=k,validate="1:1")
    assert len(main)==len(original)
    robustness = []
    for key,g in variants[~variants.baseline_repeat].groupby(k,sort=False):
        good = g[g.comparable]
        core = g[g.test_type.ne("Season Stability")]
        tested = core[core.comparable]
        # Explicit numeric indicators prevent object-typed NumPy booleans from
        # summing by logical OR when estimates arrive directly from worker processes.
        votes = tested.same_direction.astype(float).groupby(tested.test_type).mean()
        season = good[good.test_type.eq("Season Stability")]
        robustness.append(dict(zip(k,key),robustness_families_tested=len(votes),total_robustness_variants=len(core),
               comparable_robustness_variants=len(tested),robustness_test_coverage=len(tested)/len(core),
               robustness_agreement_rate=votes.mean(),max_sensitivity_change=tested.absolute_change.max(),
               season_parts_tested=len(season),season_direction_agreement=season.same_direction.astype(float).mean()))
    main = main.merge(pd.DataFrame(robustness),on=k,validate="1:1")
    m4 = jobs[jobs.model.eq("M4")][k+["net_effect","net_ci_low","net_ci_high","passes_provisional_two_way_threshold"]].rename(columns={
        "net_effect":"m4_net_effect","net_ci_low":"m4_net_ci_low","net_ci_high":"m4_net_ci_high",
        "passes_provisional_two_way_threshold":"m4_passes_two_way"})
    main = main.merge(m4,on=k,validate="1:1")
    main["m4_comparable"] = main.passes_provisional_two_way_threshold & main.m4_passes_two_way
    main["m4_same_direction"] = (np.sign(main.m4_net_effect)==np.sign(main.net_effect)).where(main.m4_comparable)
    main["has_valid_net_ci"] = main.net_ci_low.le(main.net_ci_high) & main.net_valid_rate.ge(0.90)
    main["nominal_net_evidence"] = main.has_valid_net_ci & (
        (main.net_ci_low.gt(0)&main.net_effect.gt(0)) | (main.net_ci_high.lt(0)&main.net_effect.lt(0)))
    main["testing_family"] = np.where(main.context.eq("Overall"),"Overall","All score situations")
    tested = main.passes_provisional_two_way_threshold & main.has_valid_net_ci & main.net_bootstrap_se.gt(0)
    main["approx_net_p_value"] = NAN
    main.loc[tested,"approx_net_p_value"] = [erfc(abs(z)/sqrt(2)) for z in
        main.loc[tested,"net_effect"]/main.loc[tested,"net_bootstrap_se"]]
    main["holm_adjusted_net_p"] = NAN
    for _,g in main.groupby("testing_family"):
        ps = g.approx_net_p_value.dropna().sort_values()
        main.loc[ps.index,"holm_adjusted_net_p"] = np.minimum(1,np.maximum.accumulate((len(g)-np.arange(len(ps)))*ps))
    main["passes_net_holm_005"] = main.holm_adjusted_net_p.lt(0.05)
    main["robustness_pass"] = main.robustness_families_tested.ge(3)&main.robustness_agreement_rate.ge(.8)&main.robustness_test_coverage.ge(.5)
    main["game_influence_pass"] = main.loo_valid_rate.ge(.9)&main.loo_same_sign_rate.ge(.9)
    stable = main.robustness_pass & main.game_influence_pass
    main["provisional_two_way_evidence_label"] = np.select(
        [~main.passes_provisional_two_way_threshold,~main.has_valid_net_ci,~main.nominal_net_evidence,
         main.passes_net_holm_005 & main.high_two_way_sample & stable,stable],
        ["Insufficient Sample","Unstable Bootstrap","Inconclusive","Stronger Evidence","Consistent Exploratory Evidence"],
        default="Limited Evidence")
    main["net_evidence_direction"] = np.select([~main.has_valid_net_ci,main.net_ci_low.gt(0),main.net_ci_high.lt(0)],
                    ["Not Estimated","Positive Evidence","Negative Evidence"],default="Uncertain Direction")
    main["display_adjusted_net_effect"] = main.net_effect.where(main.has_valid_net_ci&main.passes_provisional_two_way_threshold)
    return main
