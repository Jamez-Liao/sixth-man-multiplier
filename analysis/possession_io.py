"""Read the handoff ZIP in bounded streams. Game IDs are strings throughout."""
import csv
import gzip
import hashlib
import io
import json
import sqlite3
from collections import defaultdict
from contextlib import contextmanager
from functools import lru_cache
from itertools import groupby, zip_longest

import numpy as np
import pandas as pd


STATES = ("on", "off", "mixed", "unknown", "ineligible", "noncounted")
CONTEXTS = ("Overall", "Trailing", "Close Game", "Leading")
PK = ["team_id", "player"]
GAME_KEY = ["game_id", *PK]


def sha_stream(stream):
    digest = hashlib.sha256()
    for block in iter(lambda: stream.read(1 << 20), b""):
        digest.update(block)
    return digest.hexdigest()


class Package:
    def __init__(self, archive):
        self.archive = archive
        self.prefix, = [n[:-len("README_FOR_CODEX.md")] for n in archive.namelist()
                        if n.endswith("/README_FOR_CODEX.md")]

    def table(self, name, **options):
        with self.archive.open(self.prefix + name) as stream:
            return pd.read_csv(stream, dtype={"game_id": str}, **options)

    def verify_manifest(self):
        manifest = self.table("SOURCE_HASHES.tsv", sep="\t")
        for row in manifest.itertuples(index=False):
            info = self.archive.getinfo(row.path)
            with self.archive.open(info) as stream:
                assert info.file_size == row.size_bytes and sha_stream(stream) == row.sha256, row.path
        return len(manifest)

    @contextmanager
    def rows(self, name):
        with self.archive.open(self.prefix + name) as raw:
            binary = gzip.GzipFile(fileobj=raw) if name.endswith(".gz") else raw
            with io.TextIOWrapper(binary, encoding="utf-8-sig", newline="") as stream:
                yield csv.DictReader(stream)


@lru_cache(maxsize=32768)
def parse_lineup(raw):
    names = tuple(sorted(p.strip() for p in raw.split(" | ")))
    return names if len(names) == len(set(names)) == 5 and all(names) else ()


def situation(margin, cutoff=5):
    return 1 if margin < -cutoff else 3 if margin > cutoff else 2


def state(player, counted, eligible, intersection, union):
    if not counted:
        return 5
    if not eligible:
        return 4
    if intersection is None:
        return 3
    if player in intersection:
        return 0
    return 2 if player in union else 1


def packed_digest(records):
    # The two producers have different orderings. A game fits in a few hundred KB.
    return hashlib.sha256("\n".join("\t".join(r) for r in sorted(records)).encode()).hexdigest()


def check_status_file(pkg, expected):
    total = 0
    with pkg.rows("P2_Basic/player_possession_status.csv.gz") as rows:
        for gid, group in groupby(rows, key=lambda r: r["game_id"]):
            records = [(r["possession_id"], r["team_id"], r["player"], r["status"],
                        r["offense_points"], r["offense_score_margin_start"], r["period"])
                       for r in group]
            assert packed_digest(records) == expected.pop(gid), ("P2 status", gid)
            total += len(records)
    assert not expected
    return total


def build_side(pkg, game, cache, side):
    """Reconstruct one orientation at a time. Defense is called after the offense gate."""
    offense = side == "offense"
    db = sqlite3.connect(cache / "possessions.sqlite")
    if offense:
        db.execute("CREATE TABLE stable (game_id TEXT, offense TEXT, defense TEXT, "
                   "own INT, opp INT, period INT, margin INT, pts INT)")
    lookup = defaultdict(list)
    assert not game.duplicated(GAME_KEY).any()
    assert game.game_id.str.fullmatch(r"\d{10}").all() and game.season.eq("2025-2026").all()
    for i, r in enumerate(game.itertuples(index=False)):
        lookup[r.game_id, r.team_id].append((r.player, i))
    # Game x context (overall is sum of 1..3) x status x (possessions, points).
    totals = np.zeros((len(game), 4, len(STATES), 2), dtype=np.int32)
    registry = {}
    def lineup_id(line):
        return registry.setdefault(line, len(registry)) if line else -1
    seen_games = set()
    status_digests = {}
    audit = defaultdict(int)
    with pkg.rows("P1_Source/possessions.csv") as poss, pkg.rows("P1_Source/possession_lineups.csv") as lines:
        by_game = lambda rows: groupby(rows, key=lambda r: r["game_id"])
        for a, b in zip_longest(by_game(poss), by_game(lines)):
            assert a and b and a[0] == b[0] and a[0] not in seen_games
            gid, p_rows = a
            seen_games.add(gid)
            assert len(gid) == 10 and gid.isdigit()
            exposures = defaultdict(list)
            pairs = set()
            home_away = set()
            for e in b[1]:
                pid = e["possession_id"]
                pair = (pid, e["away_lineup"], e["home_lineup"])
                assert pair not in pairs
                pairs.add(pair)
                away, home = e["away_team"], e["home_team"]
                home_away.add((away, home))
                assert {e["offense_team"], e["defense_team"]} == {away, home}
                for direction in ("offense", "defense"):
                    physical = "away_lineup" if e[direction+"_team"] == away else "home_lineup"
                    assert e[direction+"_lineup"] == e[physical]
                assert float(e["seconds"]) > 0 or int(e["offense_points"]) or int(e["defense_points"])
                exposures[pid].append((e["offense_team"], e["defense_team"],
                                       parse_lineup(e["offense_lineup"]), parse_lineup(e["defense_lineup"])))
                audit["exposure_rows"] += 1
            (away, home), = home_away
            stable_rows, status_records, seen_possessions = [], [], set()
            for r in p_rows:
                pid = r["possession_id"]
                assert pid not in seen_possessions and r["season"] == "2025-2026"
                seen_possessions.add(pid)
                ot, dt = r["offense_team"], r["defense_team"]
                assert {ot, dt} == {away, home}
                focal = ot if offense else dt
                shots = exposures.pop(pid, [])
                assert all(e[:2] == (ot, dt) for e in shots)
                counted = r["counted_possession"] == "True"
                eligible = r["analysis_eligible"] == "True"
                pts, margin = int(r["offense_points"]), int(r["offense_score_margin_start"])
                focal_margin = margin if offense else -margin
                away_minus_home = int(r["start_away_score"]) - int(r["start_home_score"])
                assert focal_margin == (away_minus_home if focal == away else -away_minus_home)
                ctx = situation(focal_margin)
                if not offense:
                    assert ctx == 4 - situation(margin)
                audit["possessions"] += 1
                audit["eligible"] += int(eligible and counted)
                audit["eligible_missing_exposure"] += int(eligible and counted and not shots)
                audit["eligible_defense_points_excluded_as_numerator"] += int(r["defense_points"]) if eligible and counted else 0
                audit["eligible_opponent_offense_points"] += pts if eligible and counted else 0
                lines_here = [e[2 if offense else 3] for e in shots]
                shared = union = None
                if lines_here and all(lines_here):
                    shared = set(lines_here[0]).intersection(*lines_here[1:])
                    union = set(lines_here[0]).union(*lines_here[1:])
                if eligible and r["same_four_whole_possession_eligible"] == "True":
                    assert counted and len(shots) <= 1
                    if shots and offense:
                        stable_rows.append((gid,ot,dt,lineup_id(shots[0][2]),lineup_id(shots[0][3]),
                                            int(r["period"]),margin,pts))
                        audit["stable_staged"] += 1
                for player, i in lookup.get((gid, focal), ()):
                    st = state(player, counted, eligible, shared, union)
                    totals[i,ctx,st,0] += 1
                    totals[i,ctx,st,1] += pts
                    if eligible and counted and len(shots) > 1 and st < 2:
                        audit["multiple_exposures_focal_state_stable"] += 1
                    if offense:
                        status_records.append((pid, focal, player, STATES[st].upper(), str(pts),
                                               r["offense_score_margin_start"], r["period"]))
            assert not exposures
            if offense:
                status_digests[gid] = packed_digest(status_records)
                db.executemany("INSERT INTO stable VALUES(?,?,?,?,?,?,?,?)", stable_rows)
    assert seen_games == set(game.game_id)
    if offense:
        db.execute("CREATE TABLE lineups (id INTEGER PRIMARY KEY, names TEXT)")
        db.executemany("INSERT INTO lineups VALUES (?,?)", ((i, " | ".join(v)) for v,i in registry.items()))
        for direction in ("offense", "defense"):
            db.execute(f"CREATE INDEX idx_{direction} ON stable({direction}, game_id)")
        db.commit()
        audit["player_status_rows_verified"] = check_status_file(pkg, status_digests)
    db.close()
    totals[:,0] = totals[:,1:].sum(axis=1)
    np.save(cache / f"{side}.npy", totals)
    audit["games"] = len(seen_games)
    return dict(audit)
