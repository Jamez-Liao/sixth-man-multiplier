"""Independent home/away audit and post-estimation invariants."""
from collections import defaultdict
from itertools import combinations, groupby

import numpy as np
import pandas as pd

from possession_io import CONTEXTS, PK, situation, state
from reconcile import JOB_KEYS, values_equal


def select_spots(screen):
    leaders = screen.loc[screen.passes_sample_threshold].sort_values("screening_rank").head(2)
    return list(dict.fromkeys([("MIL","Bobby Portis"),("HOU","Clint Capela"),
                               *leaders[PK].itertuples(index=False,name=None)]))


def direct_match(rows,player,model,context):
    """Small, possession-level reference using names, with explicit OFF expansion."""
    on = defaultdict(list)
    off = []
    for game,ctx,five,opp,points in rows:
        if context and ctx!=context:
            continue
        controls = ()
        if model in ("M3","M4","M5"):
            controls += (game,)
        if model in ("M2","M4"):
            controls += (ctx,)
        if model=="M5":
            controls += (opp,)
        if player in five:
            key = (tuple(n for n in five if n!=player),*controls)
            on[key].append((game,points))
        else:
            off.append(([ (four,*controls) for four in combinations(five,4)],game,points))
    allocated = defaultdict(lambda:[0.,0.])
    off_games,off_count = set(),0
    for candidates,game,points in off:
        common = [k for k in candidates if k in on]
        if common:
            off_count += 1
            off_games.add(game)
            for k in common:
                allocated[k][0] += 1/len(common)
                allocated[k][1] += points/len(common)
    on_games,on_count,num,den = set(),0,0.,0.
    for k,(mass,score) in allocated.items():
        observations = on[k]
        on_games.update(g for g,_ in observations)
        n = len(observations)
        on_count += n
        weight = n*mass/(n+mass)
        num += weight*100*(score/mass-sum(y for _,y in observations)/n)
        den += weight
    return (num/den if den else np.nan), (on_count,off_count,len(on_games),len(off_games))


def venue_audit(pkg,game,screen,defense,jobs):
    selected = set(select_spots(screen))
    gg = defaultdict(list)
    for i,row in enumerate(game.itertuples(index=False)):
        if (row.team_id,row.player) in selected:
            gg[row.game_id].append((i,row.team_id,row.player))
    checked = np.zeros_like(defense)
    stable = defaultdict(list)
    # Independently use venue lineups, venue scoreboard, and opponent venue points.
    # No reuse of the state classifier, the focal-lineup parser, or staged matching data.
    with pkg.rows("P1_Source/possessions.csv") as poss,pkg.rows("P1_Source/possession_lineups.csv") as exp:
        key = lambda r:r["game_id"]
        for (gid,parents),(other,children) in zip(groupby(poss,key),groupby(exp,key),strict=True):
            assert gid==other
            if gid not in gg:
                continue
            children = list(children)
            home,away = children[0]["home_team"],children[0]["away_team"]
            parts = defaultdict(list)
            for ch in children:
                if float(ch["seconds"])>0 or int(ch["away_points"]) or int(ch["home_points"]):
                    parts[ch["possession_id"]].append(ch)
            for row in parents:
                for i,t,p in gg[gid]:
                    if row["offense_team"]==t:
                        continue
                    assert row["defense_team"]==t
                    loc,opp = ("home","away") if t==home else ("away","home")
                    pts = int(row[opp+"_points"])
                    margin = int(row["start_"+loc+"_score"])-int(row["start_"+opp+"_score"])
                    ctx = 1 if margin < -5 else 3 if margin > 5 else 2
                    assert pts==int(row["offense_points"]) and margin==-int(row["offense_score_margin_start"])
                    presence = []
                    valid = True
                    for ch in parts[row["possession_id"]]:
                        names = {s.strip() for s in ch[loc+"_lineup"].split("|")}
                        valid &= len(names)==5 and "" not in names
                        presence.append(p in names)
                    if row["counted_possession"]!="True": idx=5
                    elif row["analysis_eligible"]!="True": idx=4
                    elif not valid or not presence: idx=3
                    elif all(presence): idx=0
                    elif any(presence): idx=2
                    else: idx=1
                    checked[i,ctx,idx] += [1,pts]
                    if idx in (0,1) and row["same_four_whole_possession_eligible"]=="True":
                        ch, = parts[row["possession_id"]]
                        five,opponent = [tuple(sorted(s.strip() for s in ch[venue+"_lineup"].split("|")))
                                         for venue in (loc,opp)]
                        assert len(set(opponent))==5 and all(opponent)
                        stable[t,p].append((gid,ctx,five,opponent,pts))
    ix = np.array([i for v in gg.values() for i,_,_ in v])
    assert np.array_equal(checked[ix,1:],defense[ix,1:])
    assert [situation(m) for m in [-6,-5,0,5,6]]==[1,2,2,2,3]
    assert [state("P",True,True,a,b) for a,b in
            [(None,None),({"P"},{"P","A"}),(set(),{"P","A"}),(set(),{"A"})]]==[3,0,2,1]
    errors = []
    for row in jobs.itertuples(index=False):
        if (row.team_id,row.player) in selected:
            impact,support = direct_match(stable[row.team_id,row.player],row.player,row.model,CONTEXTS.index(row.context))
            errors.append(values_equal([impact],[row.defense_impact],1e-9))
            assert support==(row.defense_matched_on,row.defense_matched_off,row.defense_on_games,row.defense_off_games)
    return dict(spot_pairs=len(selected),reserve_appearances=len(ix),distinct_games=len(gg),
                defensive_player_possessions=int(checked[ix,1:,:,0].sum()),disagreements=0,
                independent_matched_rows=len(errors),matched_max_error=max(errors),matched_sample_disagreements=0)


def replay_offense_evidence(jobs,variants,original):
    from two_way_evidence import build_evidence
    # Feed independently recomputed offensive quantities through the same evidence
    # ladder. Agreement with P3 tests the implementation before interpreting Net labels.
    j = jobs.copy()
    j["passes_provisional_two_way_threshold"] = j.offense_passes_sample
    j["high_two_way_sample"] = j.offense_high_sample
    for field in ("effect","ci_low","ci_high","valid_rate","bootstrap_se"):
        j["net_"+field] = j["offense_"+field]
    influence = ["loo_games_tested","loo_valid_estimates","loo_valid_rate","loo_min","loo_max",
                 "loo_max_absolute_change","loo_same_sign_rate","most_influential_game"]
    for field in influence:
        j[field] = j["offense_"+field]
    keys = PK+["context"]
    ref = j.loc[j.model.eq("M2"),keys+["offense_effect","offense_passes_sample"]].rename(columns={"offense_effect":"baseline"})
    v = variants.merge(ref,on=keys,validate="m:1")
    v["comparable"] = (v.offense_passes_sample & v.offense_matched_on.ge(100)&v.offense_matched_off.ge(100)
                       &v.offense_on_games.ge(10)&v.offense_off_games.ge(10))
    v["same_direction"] = np.sign(v.offense_effect).eq(np.sign(v.baseline)).where(v.comparable)
    v["absolute_change"] = (v.offense_effect-v.baseline).abs().where(v.comparable)
    replay = build_evidence(j,v,original)
    d = replay.merge(original,on=keys,suffixes=("","_ref"),validate="1:1")
    assert d.provisional_two_way_evidence_label.eq(d.evidence_strength).all()
    assert d.net_evidence_direction.eq(d.evidence_direction).all()
    errors = {}
    for result,target in [("approx_net_p_value","approx_p_value"),("holm_adjusted_net_p","holm_adjusted_p"),
                  ("robustness_agreement_rate","robustness_agreement_rate_ref"),
                  ("robustness_test_coverage","robustness_test_coverage_ref"),
                  ("robustness_families_tested","robustness_families_tested_ref"),
                  ("season_direction_agreement","season_direction_agreement_ref")]:
        errors[result] = values_equal(d[result],d[target],1e-9)
    # P3 omits unqualified leave-one-out jobs. Compare the actually tested jobs.
    qualified = d[d.offense_passes_sample]
    for field in influence[:-1]:
        errors[field] = values_equal(qualified[field],qualified[field+"_ref"],1e-9)
    return dict(rows=len(d),label_disagreements=0,direction_disagreements=0,
                qualified_influence_rows=len(qualified),max_differences=errors)


def validate_results(pkg, game, basic, jobs, variants, evidence, overall, context):
    assert not basic.duplicated(PK).any() and len(basic)==game[PK].drop_duplicates().shape[0]
    assert not jobs.duplicated(JOB_KEYS).any()
    assert not overall.duplicated(PK).any() and not context.duplicated(PK+["context"]).any()
    assert len(context)==len(overall)*4
    assert set(overall[PK].itertuples(index=False,name=None))==set(
        basic.loc[basic.passes_existing_offense_threshold,PK].itertuples(index=False,name=None))
    assert context.groupby(PK).context.nunique().eq(4).all()
    assert set(context.context)==set(CONTEXTS)
    identity = {}
    for label,df in (("basic",basic),("advanced",jobs)):
        identity[label] = values_equal(df.net_effect,df.offense_effect+df.defense_impact,1e-10)
        for prefix in ("offense","defense","net"):
            lo,hi = df[prefix+"_ci_low"],df[prefix+"_ci_high"]
            assert lo.isna().equals(hi.isna()) and (lo.dropna()<=hi.dropna()).all()
    for tag in ("offense","defense"):
        missing = (jobs[tag+"_matched_on"]==0)|(jobs[tag+"_matched_off"]==0)
        metric = "offense_effect" if tag=="offense" else "defense_impact"
        assert jobs[metric].isna().equals(missing)
        assert jobs.loc[~jobs[tag+"_passes_sample"],tag+"_ci_low"].isna().all()
    assert jobs.net_effect.isna().equals(jobs.offense_effect.isna()|jobs.defense_impact.isna())
    assert jobs.loc[~jobs.passes_provisional_two_way_threshold,"net_ci_low"].isna().all()
    assert evidence.loc[~evidence.has_valid_net_ci,"display_adjusted_net_effect"].isna().all()
    assert evidence.most_influential_game.dropna().str.fullmatch(r"\d{10}").all()
    # Source sensitivity estimates allow an independent, high-dimensional check on
    # score bins, alternatives, weights, game subsets and date splits.
    base = pkg.table("P3_Advanced/sensitivity_results.csv")
    vkeys = PK+["context","test_type","variant"]
    vv = variants.merge(base,on=vkeys,how="outer",validate="1:1",indicator=True)
    assert vv._merge.eq("both").all()
    err = values_equal(vv.offense_effect,vv.variant_effect,1e-8)
    for k in ("matched_on","matched_off","on_games","off_games"):
        values_equal(vv["offense_"+k],vv[k],0)
    # Validate the published Net family-agreement metric by a separate, explicit
    # count of yes votes. A CSV round trip must never change evidence labels.
    fam_keys = PK+["context"]
    indexed = evidence.set_index(fam_keys)
    total_families_checked = 0
    primary_variants = variants[variants.comparable & ~variants.baseline_repeat & variants.test_type.ne("Season Stability")]
    for key,group in primary_variants.groupby(fam_keys):
        votes = [sum(bool(v) for v in sub.same_direction)/len(sub) for _,sub in group.groupby("test_type")]
        values_equal([indexed.loc[key,"robustness_agreement_rate"]],[sum(votes)/len(votes)],1e-12)
        total_families_checked += len(votes)
    d = context.merge(evidence,on=PK+["context"],validate="1:1",suffixes=("_export",""))
    for f in ("net_effect","offense_effect","defense_impact","net_ci_low","net_ci_high","display_adjusted_net_effect"):
        values_equal(d[f+"_export"],d[f],0)
    assert d.provisional_two_way_evidence_label_export.equals(d.provisional_two_way_evidence_label)
    return dict(identity_max_error=identity,offensive_sensitivity_rows=len(vv),
                offensive_sensitivity_max_error=err,offensive_sensitivity_count_errors=0,
                net_robustness_families_independently_counted=total_families_checked,
                dashboard_context_rows_reconciled=len(d),failed_checks=[])
