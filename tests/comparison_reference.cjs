// Independently project the original handoff CSVs for browser assertions.
const {execFileSync} = require("node:child_process");
const path = require("node:path");
const data = path.resolve(__dirname, "..", "..", "two_way_analysis_outputs");
function read(name) {
  return JSON.parse(execFileSync(process.env.PYTHON || "python", ["-X","utf8","-c",
    "import csv,json,sys; print(json.dumps(list(csv.DictReader(open(sys.argv[1],encoding='utf-8-sig',newline='')))))",
    path.join(data,name+".csv")], {encoding:"utf8",maxBuffer:16*1024*1024}));
}
const source = read("two_way_dashboard_context");
const overall = read("advanced_two_way_model_comparison");
const modelIndex = new Map(overall.map(r=>[JSON.stringify([r.team_id,r.player,r.model]),r]));
const num = value => value === "" ? null : Number(value);
const flag = value => value==="True";
function expected(r, model) {
  const all = r.context==="Overall";
  const m = modelIndex.get(JSON.stringify([r.team_id,r.player,model]));
  const x = all ? m : r;
  const basic = model==="M0", four = model==="M1";
  const qualifies = basic ? (all ? flag(m.passes_provisional_two_way_threshold) : null) : flag(x.passes_provisional_two_way_threshold);
  const interval = basic ? [r.basic_net_ci_low,r.basic_net_ci_high] : four ? [r.m1_net_ci_low,r.m1_net_ci_high] : [r.net_ci_low,r.net_ci_high];
  const net = basic ? num(r.basic_net_on_off) : four ?
    (qualifies && interval[0]!=="" && interval[1]!=="" ? num(all ? m.net_effect : r.same_four_net_effect_m1) : null) : num(r.display_adjusted_net_effect);
  const out = {net, low:num(interval[0]), high:num(interval[1]), qualified:qualifies,sample:[]};
  for (const side of ["offense","defense"]) {
    const name = side==="offense"?"offense_effect":"defense_impact";
    out[side] = basic ? num(r["basic_"+name]) : flag(x[side+"_passes_sample"]) && x[side+"_ci_low"]!=="" && x[side+"_ci_high"]!=="" ? num(x[name]) : null;
    if (basic) out.sample.push(num(r["basic_"+side+"_on_possessions"]),num(r["basic_"+side+"_off_possessions"]),all?num(m[side+"_classified_games"]):null);
    else out.sample.push(...["on","off","games"].map(k=>num(x[side+"_matched_"+k])));
  }
  return out;
}
const reference=source.map(r=>({
  key:JSON.stringify([r.team_id,r.player]),team:r.team_id,player:r.player,context:r.context,label:r.provisional_two_way_evidence_label,
  direction:r.net_evidence_direction,supported:["Positive Evidence","Negative Evidence"].includes(r.net_evidence_direction),
  M0:expected(r,"M0"),M1:expected(r,"M1"),M2:expected(r,"M2")
}));
module.exports={reference, contexts:["Overall","Trailing","Close Game","Leading"], models:["M0","M1","M2"]};
