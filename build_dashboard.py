"""Package the validated presentation columns in a private, offline dashboard."""
import argparse
import base64
import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEFAULT_DATA = ROOT.parent / "two_way_analysis_outputs"
CONTEXTS = ("Overall", "Trailing", "Close Game", "Leading")


def read_export(path, key_fields):
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        result = {}
        for row in reader:
            key = tuple(row[k] for k in key_fields)
            if key in result or row["context"] not in CONTEXTS:
                raise ValueError(f"Unexpected row key: {key}")
            if row["season"] != "2025-2026":
                raise ValueError(f"Unexpected season: {row['season']}")
            result[key] = row
        return result


def number(row, field):
    return float(row[field]) if row[field] != "" else None


def flag(row, field):
    return {"True": True, "False": False}[row[field]]


def count(row, field):
    value = number(row, field)
    if value is None:
        return None
    if not value.is_integer() or value < 0:
        raise ValueError(f"Invalid count in {field}")
    return int(value)


def check_agreement(a, b, description):
    if a == b or (a is not None and b is not None and math.isclose(a, b, rel_tol=0, abs_tol=1e-8)):
        return
    raise ValueError(f"Contradictory exports for {description}: {a}, {b}")


def basic_stage(row, model):
    overall = row["context"] == "Overall"
    stage = {"net": number(row, "basic_net_on_off"), "low": number(row, "basic_net_ci_low"),
             "high": number(row, "basic_net_ci_high"), "offense": number(row, "basic_offense_effect"),
             "defense": number(row, "basic_defense_impact"),
             "qualified": flag(row, "passes_provisional_basic_season_threshold") if overall else None}
    for side in ("offense", "defense"):
        stage[side + "Sample"] = [count(row, f"basic_{side}_on_possessions"),
                                  count(row, f"basic_{side}_off_possessions"),
                                  count(model, side + "_classified_games") if overall else None]
    if overall:
        check_agreement(stage["net"], number(model, "net_effect"), "M0 overall net")
        if stage["qualified"] != flag(model, "passes_provisional_two_way_threshold"):
            raise ValueError("M0 overall sample flags disagree.")
    return stage


def matched_stage(source, net, low, high):
    qualified = flag(source, "passes_provisional_two_way_threshold")
    stage = {"qualified": qualified, "net": net if qualified and low is not None and high is not None else None,
             "low": low, "high": high}
    for side, field in (("offense", "offense_effect"), ("defense", "defense_impact")):
        publish_side = (flag(source, side + "_passes_sample") and number(source, side + "_ci_low") is not None
                        and number(source, side + "_ci_high") is not None)
        stage[side] = number(source, field) if publish_side else None
        stage[side + "Sample"] = [count(source, side + "_matched_" + name) for name in ("on", "off", "games")]
    return stage


def board_row(row, models):
    team, player, context = row["team_id"], row["player"], row["context"]
    adj = matched_stage(row, number(row, "display_adjusted_net_effect"), number(row, "net_ci_low"), number(row, "net_ci_high"))
    if (adj["net"] is not None) != (flag(row, "has_valid_net_ci") and adj["qualified"]):
        raise ValueError(f"Inconsistent adjusted display guard: {team}, {player}, {context}")
    if context == "Overall":
        m1_source = models[team, player, "M1"]
        check_agreement(number(row, "same_four_net_effect_m1"), number(m1_source, "net_effect"), "M1 overall net")
        for end in ("low", "high"):
            check_agreement(number(row, "m1_net_ci_" + end), number(m1_source, "net_ci_" + end), "M1 interval")
        if flag(row, "season_m1_passes_two_way") != flag(m1_source, "passes_provisional_two_way_threshold"):
            raise ValueError("M1 overall sample flags disagree.")
    else:
        # With one score band fixed, M1 and M2 form identical strata. The supplied
        # handoff explicitly verifies this and publishes the M1 net and interval.
        if row["m1_scope"] != "Within this score bin; equivalent to conditional M2":
            raise ValueError(f"Unknown conditional M1 scope: {row['m1_scope']}")
        m1_source = row
        check_agreement(number(row, "same_four_net_effect_m1"), number(row, "adjusted_net_effect_m2"), "within-band net")
        for end in ("low", "high"):
            check_agreement(number(row, "m1_net_ci_" + end), number(row, "net_ci_" + end), "within-band interval")
    same_four = matched_stage(m1_source, number(row, "same_four_net_effect_m1"),
                              number(row, "m1_net_ci_low"), number(row, "m1_net_ci_high"))
    return {"team_id": team, "player": player, "context": context, "reserve_games": count(row, "reserve_games"),
            "evidence": row["provisional_two_way_evidence_label"], "direction": row["net_evidence_direction"],
            "M0": basic_stage(row, models[team, player, "M0"]), "M1": same_four, "M2": adj}


def build(data_dir, destination):
    keys = ("team_id", "player", "context")
    overall = read_export(data_dir / "two_way_dashboard_overall.csv", keys)
    contexts = read_export(data_dir / "two_way_dashboard_context.csv", keys)
    models = read_export(data_dir / "advanced_two_way_model_comparison.csv", ("team_id", "player", "model"))
    if overall != {k: v for k, v in contexts.items() if k[2] == "Overall"}:
        raise ValueError("The overall and context handoffs disagree.")
    expected = {(team, player, ctx) for team, player, _ in overall for ctx in CONTEXTS}
    if not overall or expected != set(contexts):
        raise ValueError("Each team-player pair must have four context rows.")
    rows = [board_row(row, models) for row in contexts.values()]
    # Source-assigned interval directions identify which *observed* labels carry
    # directional evidence. No new significance test or estimated-effect threshold.
    supported = sorted({r["evidence"] for r in rows if r["direction"] in ("Positive Evidence", "Negative Evidence")})
    payload = {"rows": rows, "directionalLabels": supported}
    data = json.dumps(payload, ensure_ascii=True, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    ui = ROOT / "ui"
    font = base64.b64encode((ui / "fonts" / "BarlowCondensed-Bold.ttf").read_bytes()).decode("ascii")
    license_text = (ui / "fonts" / "OFL.txt").read_text(encoding="utf-8")
    css = (ui / "dashboard.css").read_text(encoding="utf-8").replace("/* EMBED DISPLAY FACE */",
          "/* " + license_text + " */\n@font-face{font-family:'Barlow Condensed';font-style:normal;"
          "font-weight:700;font-display:swap;src:url(data:font/ttf;base64," + font + ") format('truetype')}")
    page = (ui / "template.html").read_text(encoding="utf-8")
    for marker, content in (("/* THEME CSS */", css),
                            ("/* LOCAL PALETTES */", (ui / "team_themes.js").read_text(encoding="utf-8")),
                            ("/* BOARD LOGIC */", (ui / "dashboard.js").read_text(encoding="utf-8")),
                            ("__VALIDATED_ROWS__", data)):
        if page.count(marker) != 1:
            raise ValueError(f"Missing or duplicate template marker {marker}")
        page = page.replace(marker, content)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(page, encoding="utf-8")
    print(f"{len(overall)} team-player pairs, {len(contexts)} verified context rows -> {destination}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--out", type=Path, default=ROOT / "dashboard" / "index.html")
    args = parser.parse_args()
    build(args.data, args.out)
