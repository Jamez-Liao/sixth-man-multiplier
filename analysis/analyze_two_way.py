"""Reproduce the handoff's offense gate, then generate all two-way analysis outputs."""
import argparse
import os
import shutil
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from zipfile import ZipFile

for setting in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS"):
    os.environ[setting] = "1"
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
sys.dont_write_bytecode = True

import numpy as np
import pandas as pd

from handoff import coverage_table, dashboard_tables, model_table, prepare_basic, rankings, spot_table
from possession_io import Package, build_side, sha_stream
from reconcile import basic_rows, build_jobs, check_advanced, check_basic, run_offensive_task
from reporting import methodology, report, save_json
from two_way_evidence import build_evidence, run_two_way_task
from verification import replay_offense_evidence, validate_results, venue_audit


SCRIPTS = ("analyze_two_way.py","possession_io.py","same_four.py","reconcile.py",
           "two_way_evidence.py","verification.py","handoff.py","reporting.py")


def execute(fn,args,workers):
    if workers==1:
        yield from map(fn,args)
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            yield from pool.map(fn,args)


def output_bundle(pkg, game, screen, cache, release, jobs, variants, checks, split):
    off = np.load(cache/"offense.npy",mmap_mode="r")
    defense = np.load(cache/"defense.npy",mmap_mode="r")
    basic,bctx = basic_rows(game,screen,off,defense)
    checks["independent_defense"] = venue_audit(pkg,game,screen,defense,jobs)
    basic = prepare_basic(basic,screen)
    original = pkg.table("P3_Advanced/person3_final_outputs/dashboard_full_evidence.csv")
    checks["offensive_evidence_replay"] = replay_offense_evidence(jobs,variants,original)
    evidence = build_evidence(jobs,variants,original)
    overall,context = dashboard_tables(basic,bctx,jobs,evidence)
    models = model_table(basic,jobs)
    ranking,stats = rankings(basic,evidence)
    coverage = coverage_table(basic,jobs)
    spots = spot_table(models,screen,evidence)
    checks["outcomes"] = validate_results(pkg,game,basic,jobs,variants,evidence,overall,context)
    checks["reserve_game_rows"] = len(game)
    checks["ranks"] = stats
    checks["stage_counts"] = dict(basic=len(basic),advanced_overall_model_rows=len(models),
         advanced_overall_and_context_rows=len(jobs),primary_evidence=len(evidence),
         dashboard_players=len(overall),dashboard_contexts=len(context),sensitivity_rows=len(variants))
    for name,df in [("basic_two_way_on_off",basic),("advanced_two_way_model_comparison",models),
                    ("two_way_full_evidence",evidence),("two_way_dashboard_overall",overall),
                    ("two_way_dashboard_context",context),("two_way_sensitivity",variants),
                    ("coverage_summary",coverage),("ranking_changes",ranking),("spot_checks",spots)]:
        df.to_csv(release/(name+".csv"),index=False,encoding="utf-8",lineterminator="\n")
    save_json(release/"two_way_methodology.json",methodology(checks,split))
    save_json(release/"validation_metrics.json",checks)
    (release/"validation_report.md").write_text(report(basic,jobs,evidence,spots,ranking,stats,coverage,checks,split),encoding="utf-8")
    for name in SCRIPTS:
        shutil.copyfile(Path(__file__).with_name(name),release/name)


def analyze(source,out,workers):
    if out.exists():
        raise FileExistsError(f"Choose a fresh output directory. Already exists: {out}")
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="two_way_work_",dir=out.parent) as temp:
        cache = Path(temp)
        release = cache/"release"
        release.mkdir()
        with source.open("rb") as stream:
            checksum = sha_stream(stream)
        with ZipFile(source,"r") as z:
            pkg = Package(z)
            audit = dict(zip_sha256=checksum,manifest_members=pkg.verify_manifest())
            game = pkg.table("P2_Basic/player_game_on_off.csv")
            screen = pkg.table("P2_Basic/screening_table.csv")
            print("Phase 0: checking every offensive player-possession and reserve game.",flush=True)
            audit["offense_source"] = build_side(pkg,game,cache,"offense")
            p2 = check_basic(cache,game,screen)
            tasks,ref = build_jobs(pkg,game,screen)
            print("P2 passed. Replaying offensive M1–M5 and M2/M4 score contexts.",flush=True)
            rows = []
            for group in execute(run_offensive_task,[(cache,t) for t in tasks],workers):
                rows.extend(group)
            p3 = check_advanced(pd.DataFrame(rows),ref)
            audit["phase_0"] = {"p2":p2,"p3":p3}
            print("Offensive estimates, counts and intervals reconciled. Starting defense.",flush=True)
            audit["defense_source"] = build_side(pkg,game,cache,"defense")
            days = sorted(game.date.unique())
            split = days[(len(days)-1)//2]
            early = frozenset(game.loc[game.date.le(split),"game_id"])
            jobs,variants = [],[]
            for group,sens in execute(run_two_way_task,[(cache,t,early) for t in tasks],workers):
                jobs.extend(group)
                variants.extend(sens)
            print("Running independent defense, sensitivity and handoff checks.",flush=True)
            with source.open("rb") as stream:
                assert sha_stream(stream)==checksum, "Input ZIP changed"
            audit["source_zip_unchanged"] = True
            output_bundle(pkg,game,screen,cache,release,pd.DataFrame(jobs),pd.DataFrame(variants),audit,split)
        release.rename(out)
    print(f"Validated analysis written to {out}",flush=True)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package",type=Path,required=True)
    parser.add_argument("--output",type=Path,default=Path("two_way_analysis_outputs"))
    parser.add_argument("--workers",type=int,default=2,choices=range(1,9),metavar="1..8")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run Python with assertions enabled for validation.")
    analyze(args.package.resolve(),args.output.resolve(),args.workers)
