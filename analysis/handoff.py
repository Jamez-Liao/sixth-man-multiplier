"""Create analysis tables and precomputed exports from validated estimates."""
import numpy as np
import pandas as pd

from possession_io import PK
from reconcile import values_equal
from verification import select_spots


def prepare_basic(basic,screen):
    supplied = screen[PK+["screening_rank","basic_on_off","bootstrap_ci_low","bootstrap_ci_high"]].rename(columns={
        "screening_rank":"existing_offense_rank","basic_on_off":"published_p2_offense_effect",
        "bootstrap_ci_low":"published_p2_offense_ci_low","bootstrap_ci_high":"published_p2_offense_ci_high"})
    return basic.merge(supplied,on=PK,validate="1:1")


def model_table(basic,jobs):
    advanced = jobs[jobs.context.eq("Overall")].copy()
    for side in ("offense","defense"):
        advanced[side+"_on_possessions"] = advanced[side+"_matched_on"]
        advanced[side+"_off_possessions"] = advanced[side+"_matched_off"]
        advanced[side+"_classified_games"] = advanced[side+"_matched_games"]
    advanced["exposure_basis"] = "Matched eligible whole possessions"
    advanced["season"] = "2025-2026"
    advanced = advanced.merge(basic[PK+["reserve_games"]],on=PK,validate="m:1")
    base = basic[basic.passes_existing_offense_threshold].copy()
    base["exposure_basis"] = "Eligible focal-state-stable possessions"
    base["model"],base["context"] = "M0","Overall"
    base["offense_passes_sample"] = base.passes_existing_offense_threshold
    base["defense_passes_sample"] = base.passes_analogous_defense_threshold
    keep = ["season",*PK,"model","context","reserve_games","exposure_basis",
            "offense_effect","defensive_rating_difference","defense_impact","net_effect"]
    for side in ("offense","defense"):
        keep.extend(side+"_"+col for col in ("on_possessions","off_possessions","on_games","off_games",
                    "classified_games","matched_on","matched_off","matched_games","same_four_groups","matched_strata",
                    "on_coverage","off_coverage","passes_sample"))
    for side in ("offense","defense","net"):
        keep.extend(side+"_"+col for col in ("ci_low","ci_high","bootstrap_se","bootstrap_reps","valid_reps","valid_rate"))
    keep += ["passes_provisional_two_way_threshold","matched_games_both_orientations"]
    out = pd.concat([base.reindex(columns=keep),advanced[keep]],ignore_index=True).sort_values(PK+["model"])
    assert not out.duplicated(PK+["model"]).any() and out.groupby(PK).model.nunique().eq(6).all()
    return out


def dashboard_tables(basic,bctx,jobs,evidence):
    k = PK+["context"]
    keep = ["model","offense_effect","defense_impact","net_effect","net_ci_low","net_ci_high",
            "offense_ci_low","offense_ci_high","defense_ci_low","defense_ci_high","net_valid_rate",
            "has_valid_net_ci","passes_provisional_two_way_threshold","display_adjusted_net_effect",
            "matched_games_both_orientations","existing_offensive_evidence_label","provisional_two_way_evidence_label",
            "net_evidence_direction","holm_adjusted_net_p","m4_net_effect","m4_net_ci_low","m4_net_ci_high","m4_comparable"]
    keep += [side+"_"+c for side in ("offense","defense") for c in
             ("matched_on","matched_off","matched_games","on_games","off_games","passes_sample","on_coverage","off_coverage")]
    out = evidence[k+keep].merge(bctx,on=k,validate="1:1")
    out = out.merge(basic[PK+["season","reserve_games","net_effect","passes_existing_offense_threshold",
                              "passes_analogous_defense_threshold","passes_provisional_two_way_threshold"]].rename(columns={
                    "net_effect":"season_basic_net_on_off","passes_provisional_two_way_threshold":"passes_provisional_basic_season_threshold"}),
                    on=PK,validate="m:1")
    m1 = jobs[jobs.model.eq("M1")][PK+["net_effect","net_ci_low","net_ci_high","passes_provisional_two_way_threshold"]].rename(
            columns={"net_effect":"season_same_four_net_m1","net_ci_low":"season_m1_ci_low","net_ci_high":"season_m1_ci_high",
                     "passes_provisional_two_way_threshold":"season_m1_passes_two_way"})
    out = out.merge(m1,on=PK,validate="m:1")
    full = out.context.eq("Overall")
    out["same_four_net_effect_m1"] = np.where(full,out.season_same_four_net_m1,out.net_effect)
    out["m1_net_ci_low"] = np.where(full,out.season_m1_ci_low,out.net_ci_low)
    out["m1_net_ci_high"] = np.where(full,out.season_m1_ci_high,out.net_ci_high)
    out["m1_scope"] = np.where(full,"Season M1","Within this score bin; equivalent to conditional M2")
    out["adjusted_net_effect_m2"] = out.net_effect
    lead = ["season",*PK,"context","reserve_games","basic_net_on_off","same_four_net_effect_m1",
            "adjusted_net_effect_m2","display_adjusted_net_effect","offense_effect","defense_impact","net_ci_low","net_ci_high",
            "provisional_two_way_evidence_label"]
    out = out[lead+[c for c in out if c not in lead]]
    overall = out[full].copy()
    values_equal(overall.basic_net_on_off,overall.season_basic_net_on_off,1e-10)
    return overall,out


def rankings(basic,evidence):
    tables,stats = [],{}
    a = basic[basic.passes_existing_offense_threshold].copy()
    e = evidence[evidence.context.eq("Overall")&evidence.has_valid_net_ci].copy()
    for model,df in [("M0",a),("M2",e)]:
        df["model"] = model
        df["offense_rank"] = df.offense_effect.rank(ascending=False,method="min")
        df["net_rank"] = df.net_effect.rank(ascending=False,method="min")
        df["places_gained"] = df.offense_rank-df.net_rank
        columns = PK+["model","offense_effect","defense_impact","net_effect","offense_rank","net_rank","places_gained",
                "passes_provisional_two_way_threshold"]
        if model=="M2":
            columns += ["existing_offensive_evidence_label","provisional_two_way_evidence_label","net_evidence_direction"]
        tables.append(df[columns].sort_values("net_rank"))
        average_ranks = df[["offense_effect","net_effect"]].rank()
        stats[model] = dict(n=len(df),spearman=average_ranks.corr().iloc[0,1],
                       top10_overlap=int((df.offense_rank.le(10)&df.net_rank.le(10)).sum()),
                       sign_changes=int((np.sign(df.offense_effect)!=np.sign(df.net_effect)).sum()),
                       median_absolute_places=float(df.places_gained.abs().median()))
    return pd.concat(tables,ignore_index=True),stats


def coverage_table(basic,jobs):
    rows = []
    for (model,ctx),g in jobs.groupby(["model","context"],sort=True):
        rows.append(dict(model=model,context=ctx,team_players=len(g),offense_pass=int(g.offense_passes_sample.sum()),
              defense_pass=int(g.defense_passes_sample.sum()),two_way_pass=int(g.passes_provisional_two_way_threshold.sum()),
              two_way_ci=int(g.net_ci_low.notna().sum()),
              median_offense_matched_on=g.offense_matched_on.median(),median_offense_matched_off=g.offense_matched_off.median(),
              median_defense_matched_on=g.defense_matched_on.median(),median_defense_matched_off=g.defense_matched_off.median()))
    base = basic[basic.passes_existing_offense_threshold]
    rows.insert(0,dict(model="M0",context="Overall",team_players=len(base),
                       offense_pass=len(base),defense_pass=int(base.passes_analogous_defense_threshold.sum()),
                       two_way_pass=int(base.passes_provisional_two_way_threshold.sum()),two_way_ci=int(base.net_ci_low.notna().sum())))
    return pd.DataFrame(rows)


def spot_table(models,screen,evidence):
    chosen = select_spots(screen)
    spots = pd.concat([models[(models.team_id==t)&(models.player==p)&models.model.isin(["M0","M1","M2"])]
                       for t,p in chosen],ignore_index=True)
    spots = spots.merge(evidence.loc[evidence.context.eq("Overall"),PK+["existing_offensive_evidence_label",
                    "provisional_two_way_evidence_label"]],on=PK,validate="m:1")
    spots.loc[spots.model.ne("M2"),["existing_offensive_evidence_label","provisional_two_way_evidence_label"]] = pd.NA
    return spots
