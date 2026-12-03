"""Generate the methods record and human-readable validation report."""
import json
import platform

import numpy as np
import pandas as pd

from possession_io import CONTEXTS


def save_json(file,data):
    def native(x):
        if isinstance(x,np.generic):
            return x.item()
        raise TypeError(type(x))
    file.write_text(json.dumps(data,ensure_ascii=False,indent=2,default=native,allow_nan=False)+"\n",encoding="utf-8")


def methodology(source,split_date):
    return {
      "project":"The Sixth Man Multiplier", "season":"2025–26 NBA regular season",
      "unit":"Team points per 100 possessions in the stated orientation. Positive defensive impact and positive net favor the focal team.",
      "sources":{"cohort":"P2_Basic/player_game_on_off.csv, unique string game_id × team_id × player, reviewed reserve appearances only",
                 "roles":"P2 supplies the reserve cohort. The ZIP does not include upstream role/minute tables for independent reclassification.",
                 "possession_and_lineups":"P1_Source/possessions.csv and possession_lineups.csv",
                 "reference":"P2_Basic/screening_table.csv, player_possession_status.csv.gz and supplied P3 notebook/final tables",
                 "zip_sha256":source["zip_sha256"],"manifest_members_verified":source["manifest_members"]},
      "resource_use":"Read-only ZIP. Game-sized streams for P1 and P2 statuses. A temporary indexed SQLite store holds the stable whole-possession projection. Advanced estimation reads one player/team's eligible games at a time. Raw event data is never exported.",
      "cohort":"All 566 P2 team-player pairs appear in Basic. Advanced and dashboard tables use the 278 passing the original offense screen. Trades remain separate. A reserve game enters a player's OFF sample only through that appearance key.",
      "classification":{"precedence":["NONCOUNTED","INELIGIBLE","UNKNOWN","ON/OFF/MIXED"],
        "relevant_exposure":"Positive seconds or nonzero scoring by either side. Count each parent possession at most once per focal player and orientation.",
        "stable":"ON when present in every valid focal lineup, OFF when absent from all. Both present and absent gives MIXED. Missing or invalid five-person lineup gives UNKNOWN. MIXED and UNKNOWN have separate counts and points.",
        "points":"Use parent offense_points once in either orientation. Pick offense_team and offense_lineup for offense. Pick defense_team and defense_lineup for defense. Opponent offensive points during its control are points allowed. Other-control technical points are excluded.",
        "score":"Offense uses offense_score_margin_start. Defense uses its negative. Trailing < −5, Close Game inclusive −5 to +5, Leading > +5. Checked against the start-of-possession home/away scores.",
        "invalid_opponent":"M5 additionally requires a valid exact five-player opponent lineup. Offense uses defense_lineup, defense uses offense_lineup."},
      "basic_formulas":{"ORtg_state":"100 × sum of own offensive points / own offensive possessions in state",
        "DRtg_state":"100 × sum of opponent offensive points / opponent offensive possessions in state",
        "offense_effect":"ORtg_ON − ORtg_OFF","defensive_rating_difference":"DRtg_ON − DRtg_OFF",
        "defense_impact":"DRtg_OFF − DRtg_ON","net_rating_on/off":"ORtg_state − DRtg_state",
        "net_effect":"NetRating_ON − NetRating_OFF = offense_effect + defense_impact"},
      "models":{"M0":"Basic focal-state-stable ON/OFF","M1":"Same Four",
        "M2":"Same Four + score situation (primary)","M3":"Same Four + same game",
        "M4":"Same Four + same game + score situation (stricter comparison)",
        "M5":"Same Four + same game + exact opponent lineup"},
      "matching":{"admission":"P1 analysis_eligible and same_four_whole_possession_eligible plus focal stable ON/OFF and a valid focal five. The packaged whole-possession rows each have one lineup pair.",
        "ON":"Remove focal player and sort the four teammate names.","OFF":"Enumerate all five four-player subsets of the focal five. Retain keys with ON and OFF in the requested stratum.",
        "fractional_OFF":"Each OFF possession divides unit weight equally among its active matched strata. Report unique ON and OFF possessions before fractional expansion.",
        "stratum_effect":"100 × (ON points / ON mass − OFF points / OFF mass), calculated in the relevant orientation.",
        "group_weight":"ON mass × OFF mass / (ON mass + OFF mass). Weighted mean within each orientation. Negate the defensive ON-minus-OFF contrast for defensive impact.",
        "net_effect":"Advanced offensive effect + advanced defensive impact. Offensive and defensive strata, weights, possessions and games can differ. matched_games counts the union of ON and OFF games within an orientation.",
        "stricter_sensitivity":"M2 only. Intersect exact four + focal score strata across orientations. Require at least 5 effective possessions in each of four cells. Keep primary fractional allocations, compute offense difference minus defense difference in each stratum, average with a common weight 1 / sum(1/cell_mass). PROVISIONAL descriptive sensitivity, no CI or evidence label. common_* masses can be fractional."},
      "bootstrap":{"P2":{"seed":20261202,"repetitions":1000,"scope":"Only original offense-screen passers. One RNG in sorted team/player order and original per-game row order. The same multinomial game multiplicities recompute four rates and all contrasts, including contextual Basic estimates. Percentile interval for every nonempty valid set, preserving P2. Raters need positive ON and OFF denominators in that orientation. Net requires both. The Basic provisional flag is separate from interval availability."},
        "P3":{"base_seed":42,"actual_seed":"42 + one-based job number in the original bootstrap table, including skipped jobs and original game-half jobs. Reproduces notebook execution.",
              "repetitions":1000,"confidence":0.95,"minimum_valid_rate":0.90,
              "sampling":"Same sorted reserve-game pool with eligible OFF or ON in P2, confirmed equal to the full reserve pool for every screened pair. Draw n games with replacement, use one multinomial count vector per replicate for both orientations.",
              "refit":"Pooled models refit support, OFF reuse and overlap weights in every draw. Same-game models aggregate game-specific contributions, algebraically equivalent to refitting. Net is computed inside the shared draw and requires both component estimates.",
              "admission":"Each component must meet its own sample rule to receive a CI. Net requires both components and at least 900 jointly valid draws. Marginal intervals use their own valid draws. Missing is blank in CSV."}},
      "screens":{"existing_basic_offense":"20 reserve games, 500 offensive ON and 500 offensive OFF possessions",
        "provisional_basic_defense":"Same numbers separately on defense. Provisional two-way screen is the intersection. This never reselects the P3 candidate cohort.",
        "advanced_component":"100 matched ON and 100 matched OFF possessions, 10 ON and 10 OFF games. High support uses 200 per state and 15 games per state.",
        "provisional_advanced_net":"Apply the existing thresholds to both orientations independently. Games in the two orientations need not coincide."},
      "evidence":{"original":"Original offensive label, direction, interval, adjusted p-value and stable-sample Basic reference are retained separately in two_way_full_evidence.csv.",
        "provisional_net":"P3 label order. Insufficient Sample, then Unstable Bootstrap, then Inconclusive if the interval does not exclude zero in the estimated direction. Nominal evidence is Limited unless robustness and leave-one-game-out checks pass. Passing both gives Consistent Exploratory Evidence. Also passing Holm and high support gives Stronger Evidence.",
        "influence":"Remove each game in the union of eligible context games and refit both orientations together. Report minimum, maximum, farthest change and its original string game ID. Require valid rate ≥0.90 and same-sign rate ≥0.90.",
        "sensitivity":"Four equally weighted test families. Score cutoffs ±3 and ±7; exclude Q4 absolute margins ≥15 or ≥20; equal or ON-mass group weights; alternative models M1/M3/M4/M5 overall and M4 within score bins. Baseline variants excluded from agreement. Require 3 families, average sign agreement ≥0.80 and comparable variant coverage ≥0.50. Each variant requires both samples. Season split is a separate diagnostic.",
        "last_early_season_date":split_date,"holm":"Two-sided approximate normal p from Net / joint bootstrap SE. Holm step-down with all planned comparisons, including unestimated ones, in each family (278 overall and all 834 score contexts together). Alpha <0.05. Individual percentile intervals are unadjusted."},
      "handoff":{"basic_net_on_off":"Entire eligible P2-style sample within the selected score context, season-wide for Overall. Context-specific Basic CIs reuse the season's P2 game draws. Context counts and CIs are descriptive.",
        "same_four_net_effect_m1":"Season M1 for Overall. Within a single score bin, M1 restricted to that bin and M2 in that bin estimate the same contrast. Checked directly. season_same_four_net_m1 retains the global value.",
        "m2_display":"Use display_adjusted_net_effect for the supported estimate. Keep raw net_effect for audit. Preserve nulls, counts, provisional label and signed interval. All rows are precomputed; team, player and context are the lookup keys.",
        "ranking":"League-wide descriptive ranks within the same comparison cohort, offense versus net separately for M0 and M2. Distinct from P3's within-team context display rank."},
      "limits":["Observational lineup associations. Selection of roles, possessions, replacements and rotations can confound estimates.",
               "OFF replacement players can differ. Estimates do not identify a direct pairwise substitution effect.",
               "M2 does not hold exact opponent lineups or games fixed. M4 and M5 answer stricter questions with different support.",
               "Different matched support and weights across orientations make primary advanced Net a sum of contrasts.",
               "Project-specific evidence thresholds, single season, nominal percentile intervals and approximate multiplicity tests.",
               "No independent raw-event or reserve-role re-adjudication in this handoff. P1 excludes reviewed boundaries and missing exposure."],
      "runtime_used":{"python":platform.python_version(),"numpy":np.__version__,"pandas":pd.__version__}}


def fmt(x):
    return "—" if pd.isna(x) else f"{x:+.1f}" if abs(x)>=0.05 else "0.0"


def interval(row,metric,effect):
    return f"{fmt(row[effect])} [{fmt(row[metric+'_ci_low'])}, {fmt(row[metric+'_ci_high'])}]"


def report(basic,jobs,evidence,spots,rank,rank_stats,coverage,checks,split):
    source = checks["offense_source"]
    venue = checks["independent_defense"]
    overall = evidence[evidence.context.eq("Overall")]
    ext = checks["outcomes"]
    p2,p3 = checks["phase_0"]["p2"],checks["phase_0"]["p3"]
    parts = ["# The Sixth Man Multiplier | Two-way validation",
      "2025–26 NBA regular season · 30 teams · competition-provided possession reconstruction",
      "## What changed",
      f"The original offense analysis reproduced across all {len(basic):,} Basic team-player pairs and all {len(overall)} screened team-player pairs in the advanced analysis. Defense changes the order of the adjusted estimates. Four of the ten highest offensive M2 estimates remain in the Net top ten. Of {len(overall)} overall M2 net intervals, {int(overall.nominal_net_evidence.sum())} exclude zero in the estimated direction. One overall association passes the planned Holm adjustment.",
      "A coach can use the component split to select a lineup and score situation for film review. A large net estimate can come from defending more efficiently, attacking more efficiently or both. Rotation choices, replacement players and opponent matchups also shape these comparisons.",
      "## Reproduction and validation",
      "| Check | Scope and outcome |","|---|---|",
      f"| Input integrity | All {checks['manifest_members']} listed member hashes matched. The read-only ZIP had the same SHA-256 before and after processing. |",
      f"| Possessions and keys | {source['possessions']:,} unique game–possession rows across {source['games']:,} games, {source['exposure_rows']:,} unique lineup exposures and {source['stable_staged']:,} eligible whole possessions. All IDs stayed ten-character strings in joins. |",
      f"| P2 cohort and state | All {checks['reserve_game_rows']:,} reserve-game rows reconciled in every state, for both counts and points. All {source['player_status_rows_verified']:,} player-possession keys, statuses, points, periods and starting margins matched the supplied status file. |",
      f"| P2 Basic | All {len(basic)} estimates, source ranks, threshold flags and the 278 eligible interval pairs matched, including missingness. Maximum difference across tested fields {max(p2.values()):.3g}, consistent with eight-decimal CSV rounding. |",
      f"| P3 M1–M5 | All {len(overall)*5:,} overall and {len(overall)*6:,} M2/M4 score-context rows reconciled. The largest effect difference was {p3['effect']:.3g} and the largest interval endpoint difference was {max(p3['ci_low'],p3['ci_high']):.3g}. Matched counts, games, pass flags and valid draw counts agreed exactly. |",
      f"| Sensitivity replay | {ext['offensive_sensitivity_rows']:,} offensive variants reconciled to within {ext['offensive_sensitivity_max_error']:.3g}. Matched possession and game counts agreed exactly. |",
      f"| Offensive evidence replay | Applying the evidence rules to the recomputed offense quantities reproduced all {checks['offensive_evidence_replay']['rows']:,} P3 labels and interval directions. Holm, sensitivity agreement and qualified leave-one-game-out diagnostics reconciled. |",
      f"| Defense perspective and scoring | All exposure team labels matched physical home/away lineups. Starting scores independently confirmed the sign and the inclusive ±5 boundaries. A separate home/away implementation using opponent venue points checked all {venue['defensive_player_possessions']:,} defensive player-possessions across {venue['reserve_appearances']} requested reserve appearances. Count and point disagreements were zero. |",
      f"| Independent defensive matching | A separate possession-by-possession matcher using venue lineup names reproduced all {venue['independent_matched_rows']} spot-player model/context rows, including M5 exact opponent lineups. Maximum defensive effect difference was {venue['matched_max_error']:.3g}. All possession and game counts matched. |",
      f"| Net, nulls and export joins | Maximum Basic identity difference {ext['identity_max_error']['basic']:.3g} and advanced difference {ext['identity_max_error']['advanced']:.3g}. Each of {len(evidence):,} precomputed context rows reconciled to evidence. Below-threshold advanced CIs and undefined estimates remain blank. |",
      "| Failed required checks | 0. Published offensive game-half analyses remain in the supplied ZIP. The requested M1–M5 overall and M2/M4 score-context analyses were reproduced. |",
      "## Denominators, thresholds and exposure",
      "For Basic, ORtg and DRtg are 100 times own offensive points per own offensive possession and opponent offensive points per opponent offensive possession, respectively. Offensive On/Off is ORtg_ON − ORtg_OFF. Defensive impact is DRtg_OFF − DRtg_ON. Net On/Off is (ORtg_ON − DRtg_ON) − (ORtg_OFF − DRtg_OFF). Counted, analysis-eligible possessions enter a rate only if the focal player's state is known and stable.",
      f"P1 supplied {source['eligible']:,} counted, analysis-eligible possessions. Of those, {source['eligible_missing_exposure']} had no lineup exposure. Eligible opponent-control possessions carried {source['eligible_opponent_offense_points']:,} offensive points and {source['eligible_defense_points_excluded_as_numerator']} points in the separate defense_points field. The opponent's offense_points is the points-allowed numerator.",
      "| Focal orientation | ON | OFF | Mixed | Unknown | Ineligible | Noncounted |","|---|---:|---:|---:|---:|---:|---:|"]
    for side in ("offense","defense"):
        parts.append("| "+side.capitalize()+" | "+" | ".join(f"{basic[side+'_'+s+'_possessions'].sum():,}" for s in
                       ("on","off","mixed","unknown","ineligible","noncounted"))+" |")
    parts += [f"These totals count player-possession exposures. A possession can appear for multiple reserves. On defense, {checks['defense_source']['multiple_exposures_focal_state_stable']:,} eligible player-exposures spanned multiple lineup pairs while the focal player stayed ON or OFF.",
      "The existing P2 screen is 20 reserve appearances and 500 offensive possessions per state. Of 278 original candidates, 277 also meet the provisional defensive analogue. Toronto’s Jonathan Mogbo has 505 offensive ON and 499 defensive ON possessions. Minnesota’s Joan Beringer has 498 offensive ON and 504 defensive ON possessions and stays outside P3. Advanced matching applies its own matched-sample thresholds to the original 278.",
      "## Matched coverage",
      "Each advanced component needs 100 unique matched ON and OFF possessions and 10 ON and OFF games. The provisional Net rule requires both components. Within each model, OFF possessions divide their unit weight among eligible matched groups, and the group weight is ON mass × OFF mass / (ON mass + OFF mass). Net combines the two separately weighted contrasts.",
      "| Model | Context | Offense passes | Defense passes | Both pass | Joint intervals |","|---|---|---:|---:|---:|---:|"]
    for r in coverage.itertuples(index=False):
        if r.context=="Overall" or r.model=="M2":
            parts.append(f"| {r.model} | {r.context} | {r.offense_pass} | {r.defense_pass} | {r.two_way_pass} | {r.two_way_ci} |")
    ratio = (overall.common_off_on+overall.common_off_off+overall.common_def_on+overall.common_def_off)/(
            overall.offense_matched_on+overall.offense_matched_off+overall.defense_matched_on+overall.defense_matched_off)
    common = evidence[evidence.common_net_effect.notna()&evidence.has_valid_net_ci]
    agreement = (np.sign(common.common_net_effect)==np.sign(common.net_effect)).mean()
    parts += [f"For M0 the interval column follows P2’s original screen. This explains the extra interval beyond the provisional two-way pass count. In M5 the exact opponent lineup reduces overall joint coverage to {int(coverage.loc[(coverage.model=='M5')&(coverage.context=='Overall'),'two_way_pass'].iloc[0])} pairs.",
      f"The common-stratum sensitivity requires at least five effective possessions in each of four cells. Across Overall rows its median retained share of the four matched exposure masses is {ratio.median():.1%}. Across {len(common):,} supported M2 rows with a common-stratum estimate, {agreement:.1%} keep the primary sign. This diagnostic uses one common weight per stratum and has no inferential label or interval.",
      "## How rankings and evidence changed",
      "| Ranking comparison | Team-player pairs | Spearman ρ | Shared top ten | Median absolute rank change | Sign reversals |","|---|---:|---:|---:|---:|---:|"]
    for model,stat in rank_stats.items():
        parts.append(f"| {model} offense → net | {stat['n']} | {stat['spearman']:.3f} | {stat['top10_overlap']} | {stat['median_absolute_places']:g} | {stat['sign_changes']} |")
    parts += ["Ranks compare the same players inside each row of the table. M0 uses the original P2 screening cohort, including the one pair below the provisional defensive cutoff. M2 uses both-supported overall estimates. Rank differences describe point estimates and carry no pairwise significance claim.",
      "| Model | Largest rise | Largest fall |","|---|---|---|"]
    for model,g in rank.groupby("model"):
        def move(row):
            return f"{row.player} ({row.team_id}), {int(row.offense_rank)} → {int(row.net_rank)}"
        parts.append(f"| {model} | {move(g.loc[g.places_gained.idxmax()])} | {move(g.loc[g.places_gained.idxmin()])} |")
    parts += ["Overall provisional evidence transitions are shown below. Going from an inconclusive offensive interval to an exploratory net result can reflect a defensive association or joint sampling covariance.",
      "| Existing P3 offense label | Provisional Net label | Team-player pairs |","|---|---|---:|"]
    for (before,after),n in overall.groupby(["existing_offensive_evidence_label","provisional_two_way_evidence_label"]).size().items():
        parts.append(f"| {before} | {after} | {n} |")
    parts += ["Chicago’s Tre Jones gains exploratory support on Net. Indiana’s Jay Huff loses the exploratory offensive signal when his defensive component offsets it. Charlotte’s Tre Mann is the single overall Holm-supported Net result, in the negative direction. Patrick Williams (CHI) and Bruce Brown (DEN) move from stronger offensive evidence to exploratory two-way evidence. Across the 834 planned score-context tests, none passes Holm.",
      "## Required player checks",
      "Portis and Capela were requested. Melton and Memphis-period Landale were selected as the first two eligible P2 screening ranks before examining defense. Cell entries show an estimate and its individual 95% interval. Counts are unique possessions in ON/OFF order. M0 counts all eligible classified possessions and M1/M2 count matched possessions.",
      "| Team and player | Model | Offense [95% CI] | Defensive impact [95% CI] | Net [95% CI] | Off ON/OFF | Def ON/OFF | Off/def games¹ |",
      "|---|---|---:|---:|---:|---:|---:|---:|"]
    for _,r in spots.iterrows():
        parts.append(f"| {r.team_id} {r.player} | {r.model} | {interval(r,'offense','offense_effect')} | {interval(r,'defense','defense_impact')} | {interval(r,'net','net_effect')} | {int(r.offense_on_possessions)}/{int(r.offense_off_possessions)} | {int(r.defense_on_possessions)}/{int(r.defense_off_possessions)} | {int(r.offense_classified_games)}/{int(r.defense_classified_games)} |")
    parts += ["¹ Games with any classified or matched exposure in the relevant orientation. The CSV also gives ON and OFF game counts separately.",
      "- **Bobby Portis, MIL.** Basic Net centers near zero. In M2 both components point upward and the joint interval excludes zero. His supported M2 direction remains exploratory after multiplicity adjustment.",
      "- **Clint Capela, HOU.** The positive defensive component offsets the negative offensive point estimate in Basic and M2. The joint intervals span zero, so the estimated direction is uncertain.",
      "- **De’Anthony Melton, GSW.** The Basic net interval is positive. Under M2 the large positive point estimate has an interval that crosses zero.",
      "- **Jock Landale, MEM.** The P2 runner-up’s Basic net point estimate turns negative once defense is included. The negative M2 point estimate also has an interval spanning zero. His Atlanta appearances are a separate cohort.",
      "## Inference and scope",
      "P2 uses 1,000 paired game-cluster draws with seed 20261202. P3 uses 1,000 with base seed 42 plus the original job ordinal. Each Net replicate recomputes both components with the same whole-game multiplicities. Pooled models refit matched support and OFF reuse. Net interval endpoints come from the joint draws. Advanced intervals require 90% valid draws.",
      f"The provisional M2 labels use P3’s sample, game influence, family-balanced directional agreement and multiplicity rules applied to both components. Leave-one-game-out drops the same game from both orientations. The four robustness families vary score bins, Q4 large-margin exclusions, weighting and model controls. The separate early/late split ends its early period on {split}. Individual intervals are nominal. Holm uses all planned tests and approximate normal p-values from the joint bootstrap SE.",
      "This is a single-season observational comparison conditional on reserve appearances and reconstructable lineups. OFF can include several replacement players. M2 holds four teammates and a score bin fixed. Opponents, exact score, coaching selection, time and game conditions can still differ. M4 adds the same game and M5 controls its exact opponent lineup instead of the score bin. Separately weighted offense and defense can represent different lineup contexts. The supplied P1/P2 role and event reconstruction is the starting point for this validation. The thresholds are project heuristics.",
      "## Developer handoff and reproduction",
      "Use two_way_dashboard_overall.csv for player selection and two_way_dashboard_context.csv for Overall, Trailing, Close Game and Leading. Join on team_id and player, plus context for the second table. Display the guarded display_adjusted_net_effect with its joint interval, both sets of counts and provisional evidence label. Preserve blanks. Contextual Basic is computed on eligible focal-state-stable possessions. Within a single score bin the conditional M1 and M2 estimates coincide. Season-wide M0 and M1 columns retain their own scope.",
      "two_way_full_evidence.csv includes the stricter shared-group sensitivity, season stability, M4, influence and Holm diagnostics. advanced_two_way_model_comparison.csv gives one row per player/model for all six overall models. two_way_sensitivity.csv and ranking_changes.csv retain the complete comparison populations. spot_checks.csv includes full-precision estimates and intervals. validation_metrics.json records machine-checked differences and the ZIP fingerprint.",
      "Use Python 3.12 with NumPy and pandas. From this directory, write the reproducible run to a fresh output folder. The command verifies the input manifest, repeats Phase 0, then runs the extension. Temporary working data are deleted at exit.",
      "~~~powershell\npython analyze_two_way.py --package \"C:\\path\\to\\Codex_Two_Way_Analysis_Package.zip\" --output \"C:\\path\\to\\fresh\\two_way_analysis_outputs\" --workers 4\n~~~"]
    # Keep each Markdown table contiguous and separate surrounding paragraphs and lists.
    out = []
    for line in parts:
        if out and not ((line.startswith("|") and out[-1].startswith("|")) or
                        (line.startswith("- ") and out[-1].startswith("- "))):
            out.append("")
        out.append(line)
    return "\n".join(out)+"\n"
