"use strict";
const byId = id => document.getElementById(id);
const packet = JSON.parse(byId("validated-data").textContent);
const rows = packet.rows;
const directionalLabels = new Set(packet.directionalLabels);
const observedLabels = [...new Set(rows.map(row => row.evidence))].sort((a,b) => a.localeCompare(b,"en"));
const pairId = row => JSON.stringify([row.team_id, row.player]);
const pairs = new Map();
for (const row of rows) {
  const key = pairId(row);
  if (!pairs.has(key)) pairs.set(key, new Map());
  pairs.get(key).set(row.context, row);
}
const candidates = rows.filter(row => row.context === "Overall");
const teamCodes = [...new Set(candidates.map(row => row.team_id))].sort();
const byName = (a, b) => a.player.localeCompare(b.player, "en") || a.team_id.localeCompare(b.team_id, "en");
const pageSize = 7;
const initialPair = JSON.stringify(["MIL", "Bobby Portis"]);
const defaultPair = pairs.has(initialPair) ? initialPair : pairId([...candidates].sort(byName)[0]);
const state = {team: "ALL", player: defaultPair, context: "Overall", model: "M2", view: "all",
  qualifiedOnly: false, statuses: new Set(), page: 0};
const teamMemory = new Map();
const stages = {M0: "Basic", M1: "Same Four", M2: "Adjusted"};
const evidenceLabels = {
  "Consistent Exploratory Evidence": ["Exploratory", "exploratory"],
  "Stronger Evidence": ["Stronger", "stronger"], "Inconclusive": ["Inconclusive", "inconclusive"],
  "Limited Evidence": ["Limited", "limited"], "Insufficient Sample": ["Low sample", "insufficient"]
};
const numberFormat = new Intl.NumberFormat("en-US");

function el(tag, css, text) {
  const node = document.createElement(tag);
  if (css) node.className = css;
  if (text !== undefined) node.textContent = text;
  return node;
}
function signed(value) {
  if (!Number.isFinite(value)) return "—";
  if (Math.abs(value) < 0.05) return "0.0";
  return (value < 0 ? "−" : "+") + Math.abs(value).toFixed(1);
}
function badge(label) {
  const [short, style] = evidenceLabels[label] || [label, ""];
  const b = el("span", "badge " + style, short);
  b.title = label + " · provisional two-way evidence";
  b.setAttribute("aria-label", label);
  return b;
}
function teamBadge(code, extra = "") {
  const b = el("span", "team-badge " + extra, code);
  b.title = teamThemes[code].name;
  return b;
}
function initials(name) {
  const parts = name.split(/\s+/).filter(part => !/^(Jr\.?|Sr\.?|I{1,3}|IV|V)$/i.test(part));
  return [parts[0], parts.length > 1 ? parts[parts.length - 1] : ""].map(part => Array.from(part || "")[0] || "").join("").toUpperCase();
}
function isDirectional(row) {
  return directionalLabels.has(row.evidence) && (row.direction === "Positive Evidence" || row.direction === "Negative Evidence");
}
function hasQualification() {
  return state.model !== "M0" || state.context === "Overall";
}
function useQualification() {
  return state.qualifiedOnly && hasQualification();
}
function orderedRows() {
  const active = candidates.filter(r => state.team === "ALL" || r.team_id === state.team)
    .map(r => pairs.get(pairId(r)).get(state.context))
    .filter(r => (state.view !== "supported" || isDirectional(r)) &&
      (!useQualification() || r[state.model].qualified === true) && (!state.statuses.size || state.statuses.has(r.evidence)));
  return active.sort((a, b) => {
    const x = a[state.model].net, y = b[state.model].net;
    if (x === null && y !== null) return 1;
    if (x !== null && y === null) return -1;
    if (x !== null && y !== null && x !== y) return y - x;
    return byName(a, b);
  });
}
function syncTheme() {
  const theme = teamThemes[state.team];
  const root = document.documentElement;
  root.style.setProperty("--field", theme.field);
  root.style.setProperty("--accent", theme.ink);
  root.style.setProperty("--trim", theme.trim);
  document.body.toggleAttribute("data-selected-team", state.team !== "ALL");
  byId("hero-scope").textContent = (state.team === "ALL" ? "NBA" : state.team) + " / RESERVE ANALYSIS";
  byId("hero-team").textContent = state.team === "ALL" ? "" : state.team;
  byId("board-scope").textContent = state.team === "ALL" ? "League view" : theme.name;
}
let lastOptions = "";
function fillPlayerSelect(visible) {
  const choices = [...visible].sort(byName);
  const signature = JSON.stringify([state.team, choices.map(pairId)]);
  if (signature !== lastOptions) {
    byId("player").replaceChildren(new Option("Board overview", ""), ...choices.map(row =>
      new Option(row.player + (state.team === "ALL" ? " · " + row.team_id : ""), pairId(row))));
    lastOptions = signature;
  }
  byId("player").disabled = choices.length === 0;
  byId("player").value = state.player || "";
}
function countText(n) {
  const team = state.team === "ALL" ? "" : state.team + " ";
  if (state.view === "supported") return n + " " + team + (n === 1 ? "supported signal" : "supported signals");
  const prefix = useQualification() ? "sample-qualified " : "";
  if (team) return n + " " + prefix + team + (n === 1 ? "reserve" : "reserves");
  return n + " " + prefix + (n === 1 ? "candidate" : "candidates");
}
function renderBoard(ordered) {
  const pages = Math.ceil(ordered.length / pageSize);
  state.page = Math.max(0, Math.min(state.page, pages - 1));
  const start = state.page * pageSize;
  const visible = ordered.slice(start, start + pageSize);
  byId("count-chip").textContent = countText(ordered.length);
  document.querySelectorAll("th[data-metric]").forEach(th => {
    const key = th.dataset.metric, active = state.model === key;
    const button = th.querySelector("button");
    th.setAttribute("aria-sort", active ? "descending" : "none");
    button.setAttribute("aria-label", "Compare " + stages[key] + " Net, highest first");
    button.querySelector(".sort-icon").innerHTML = active ? '<svg class="icon" aria-hidden="true"><use href="#i-down"/></svg>' : "";
  });
  const body = byId("candidate-rows");
  body.replaceChildren();
  for (const row of visible) {
    const key = pairId(row);
    const tr = el("tr", key === state.player ? "selected" : "");
    tr.dataset.pair = key;
    const playerCell = el("td");
    const player = el("button", "player-button", row.player);
    player.type = "button";
    player.setAttribute("aria-label", "Inspect " + row.player + ", " + row.team_id);
    player.setAttribute("aria-pressed", String(key === state.player));
    playerCell.append(player, teamBadge(row.team_id, "badge-in-name"));
    const team = el("td", "team-cell");
    team.append(teamBadge(row.team_id));
    tr.append(playerCell, team);
    for (const column of Object.keys(stages)) {
      const td = el("td", "metric-number" + (state.model === column ? " current" : ""), signed(row[column].net));
      td.dataset.value = column;
      if (td.textContent === "—") td.title = "Estimate unavailable under the sample or interval rule.";
      tr.append(td);
    }
    const status = el("td", "evidence-cell");
    status.append(badge(row.evidence));
    tr.append(status);
    body.append(tr);
  }
  byId("prev").disabled = state.page === 0;
  byId("next").disabled = state.page >= pages - 1;
  byId("locate").hidden = !state.player || visible.some(row => pairId(row) === state.player);
  if (!ordered.length) {
    const empty = el("td", "no-results", "No candidates match these filters.");
    empty.colSpan = 6;
    const tr = el("tr"); tr.append(empty); body.append(tr);
  }
  byId("page-range").textContent = ordered.length ?
    (start + 1) + "–" + (start + visible.length) + " of " + ordered.length + (ordered.length === 1 ? " candidate" : " candidates") : "0 candidates";
}
function renderInterval(row, stage) {
  const point = stage.net, low = stage.low, high = stage.high;
  const available = Number.isFinite(point) && Number.isFinite(low) && Number.isFinite(high);
  const plot = byId("ci-plot");
  plot.hidden = !available;
  byId("ci-value").textContent = available ? "[" + signed(low) + ", " + signed(high) + "]" : "—";
  byId("focus-evidence").replaceChildren(badge(row.evidence));
  if (!available) {
    byId("ci-reading").textContent = stage.qualified === false ?
      "Matched sample below threshold." : "Interval unavailable.";
    return;
  }
  const bound = Math.max(10, Math.ceil(Math.max(Math.abs(point), Math.abs(low), Math.abs(high)) / 10) * 10);
  const percent = value => (value / bound + 1) * 50;
  const whisker = plot.querySelector(".ci-whisker");
  whisker.style.left = percent(low) + "%";
  whisker.style.width = (percent(high) - percent(low)) + "%";
  plot.querySelector(".ci-point").style.left = percent(point) + "%";
  byId("ci-min").textContent = "−" + bound;
  byId("ci-max").textContent = "+" + bound;
  byId("ci-reading").textContent = low > 0 ? "Interval above zero." : high < 0 ? "Interval below zero." : "Interval includes zero.";
}
function rankLine(row, visible) {
  const line = byId("rank-change");
  const pool = visible.filter(r => Number.isFinite(r.M0.net) && Number.isFinite(r.M2.net));
  line.hidden = !row || !Number.isFinite(row.M0.net) || !Number.isFinite(row.M2.net) || pool.length < 2;
  if (line.hidden) {line.textContent = ""; return;}
  const rank = model => 1 + pool.filter(r => r[model].net > row[model].net).length;
  line.replaceChildren(el("span","","Basic rank "), el("strong","","#" + rank("M0")),
    el("span","rank-arrow"," → "), el("span","","Adjusted rank "), el("strong","","#" + rank("M2")),
    el("span","rank-pool"," · of " + pool.length));
  line.title = "Both ranks use the same filtered candidates with available Basic and Adjusted estimates.";
}
function keyInsight(row, visible) {
  const title = stages[state.model], model = state.model;
  if (!visible.length) return "No team-player pairs meet this combination. Change the view or clear an advanced filter to widen the board.";
  if (!row) {
    const estimates = visible.map(r => r[model]).filter(s => Number.isFinite(s.net) && Number.isFinite(s.low) && Number.isFinite(s.high));
    if (!estimates.length) return "The current filters yield no " + title + " net intervals.";
    const above = estimates.filter(s => s.low > 0).length, below = estimates.filter(s => s.high < 0).length;
    return "Of " + estimates.length + " " + title + " net intervals on this board, " + above + " lie above zero and " +
      below + " lie below. " + (estimates.length - above - below) + " span zero.";
  }
  const s = row[model], name = row.player;
  if (!Number.isFinite(s.net)) return name + (s.qualified === false ?
    " has too few matched possessions or games for a supported " + title + " net estimate in this situation." :
    " has no published " + title + " net estimate in this situation.");
  let interval = "The 95% interval is unavailable.";
  if (Number.isFinite(s.low) && Number.isFinite(s.high)) interval = s.low > 0 ? "The 95% interval lies above zero." :
    s.high < 0 ? "The 95% interval lies below zero." : "The 95% interval spans zero.";
  if (model === "M0" && s.qualified === false) {
    return name + " has a descriptive Basic net of " + signed(s.net) + " and falls short of the provisional season sample screen. " + interval;
  }
  if (Number.isFinite(s.offense) && Number.isFinite(s.defense) && s.offense * s.net < 0) {
    return name + "’s " + title + " offense is " + signed(s.offense) + ". Defensive impact of " + signed(s.defense) +
      " puts net at " + signed(s.net) + ". " + interval;
  }
  if (model === "M0") return name + " has a Basic net of " + signed(s.net) + " per 100 possessions before teammate matching. " + interval;
  if (state.context !== "Overall") return name + " has a " + title + " net of " + signed(s.net) +
    " in this score band, where Same Four and Adjusted use identical matches. " + interval;
  if (model === "M2" && Number.isFinite(row.M0.net) && Number.isFinite(row.M1.net)) {
    return name + " moves from " + signed(row.M0.net) + " Basic to " + signed(row.M1.net) + " with the same four teammates and " +
      signed(s.net) + " after score adjustment. " + interval;
  }
  if (model === "M1" && Number.isFinite(row.M0.net)) return name + " moves from " + signed(row.M0.net) + " Basic to " +
    signed(s.net) + " with the same four teammates. " + interval;
  return name + " has a " + title + " net of " + signed(s.net) + " per 100 possessions. " + interval;
}
function renderFocus(row, visible) {
  const focus = byId("focus");
  const palette = teamThemes[row ? row.team_id : state.team];
  for (const [key, value] of Object.entries({field:palette.field, accent:palette.ink, trim:palette.trim})) {
    focus.style.setProperty("--" + key, value);
  }
  byId("insight-text").textContent = keyInsight(row, visible);
  byId("focus-context").textContent = state.context === "Close Game" ? "Close game" : state.context;
  byId("focus-prompt").hidden = Boolean(row);
  byId("focus-content").hidden = !row;
  byId("identity-meta").hidden = !row;
  byId("initials").hidden = !row;
  rankLine(row, visible);
  if (!row) {
    byId("focus-player").textContent = state.team === "ALL" ? "League overview" : teamThemes[state.team].name;
    byId("focus-prompt").textContent = visible.length ? "Choose a focus player or select a row to inspect its comparison." :
      "A player can be selected when the filters return candidates.";
    return;
  }
  const stage = row[state.model], label = stages[state.model];
  byId("initials").textContent = initials(row.player);
  byId("focus-player").textContent = row.player;
  byId("focus-team").textContent = row.team_id;
  byId("focus-team").title = teamThemes[row.team_id].name;
  byId("reserve-games").textContent = row.reserve_games + " reserve games";
  byId("metric-label").textContent = label + " net effect";
  byId("scoreboard").setAttribute("aria-label", label + " results per 100 possessions");
  byId("ci-label").textContent = "95% " + label + " net interval";
  for (const [id, key] of [["focus-net", "net"], ["focus-off", "offense"], ["focus-def", "defense"]]) {
    byId(id).textContent = signed(stage[key]);
  }
  renderInterval(row, stage);
  byId("sample-label").textContent = state.model === "M0" ? "Eligible possessions" : "Matched possessions";
  const sample = byId("sample-rows");
  sample.replaceChildren();
  for (const side of ["offense", "defense"]) {
    const tr = el("tr");
    const name = el("th", "", side === "offense" ? "Offense" : "Defense");
    name.scope = "row";
    tr.append(name);
    for (const value of stage[side + "Sample"]) {
      const cell = el("td", "", value === null ? "—" : numberFormat.format(value));
      if (value === null) cell.title = "The export does not provide this count for the selected situation.";
      tr.append(cell);
    }
    sample.append(tr);
  }
}
function syncControls() {
  document.querySelector('input[name="comparison"][value="'+state.model+'"]').checked = true;
  document.querySelector('input[name="view"][value="'+state.view+'"]').checked = true;
  byId("signal-scope").hidden = state.model === "M2";
  const q = byId("qualified");
  q.disabled = !hasQualification();
  q.checked = useQualification();
  byId("qualifier-note").textContent = !hasQualification() ?
    "Basic qualification is available for Overall only." + (state.qualifiedOnly ? " Your filter resumes where a flag is available." : "") :
    state.model === "M0" ? "Uses the delivered Basic season screen on both sides." :
    "Uses the " + stages[state.model] + " sample flag for both sides in this score situation.";
  document.querySelectorAll("#status-options input").forEach(input => {input.checked = state.statuses.has(input.value);});
  const filters = state.statuses.size + Number(useQualification());
  byId("advanced-count").hidden = !filters;
  byId("advanced-count").textContent = String(filters);
  byId("clear-advanced").disabled = !state.qualifiedOnly && !state.statuses.size;
  const units = byId("board-units");
  if (state.context === "Overall") units.textContent = stages[state.model] + " Net, highest first · Team points per 100 possessions";
  else if (state.model === "M0") units.textContent = "Points per 100 possessions · The Basic sample screen is available for Overall only.";
  else units.textContent = "Points per 100 possessions · Same Four and Adjusted coincide within this score band.";
}
function render({locate = false, announce = true, chooseTeamPlayer = false} = {}) {
  const ordered = orderedRows();
  if (state.player && !ordered.some(row => pairId(row) === state.player)) {
    state.player = chooseTeamPlayer && ordered.length ?
      pairId([...ordered].sort((a,b) => b.reserve_games-a.reserve_games || byName(a,b))[0]) : null;
  }
  if (locate && state.player) state.page = Math.floor(ordered.findIndex(row => pairId(row) === state.player) / pageSize);
  byId("team").value = state.team;
  fillPlayerSelect(ordered);
  byId("context").value = state.context;
  byId("context").classList.toggle("active-filter", state.context !== "Overall");
  syncControls(); renderBoard(ordered);
  const focused = state.player ? pairs.get(state.player).get(state.context) : null;
  renderFocus(focused, ordered);
  if (announce) byId("notice").textContent = countText(ordered.length) + ". " + stages[state.model] + " Net, " + state.context +
    (focused ? ". " + focused.player + ", " + signed(focused[state.model].net) : ". Board overview") + ".";
}

byId("team").replaceChildren(new Option("All Teams", "ALL"), ...teamCodes.map(code => new Option(code + " · " + teamThemes[code].name, code)));
byId("team").addEventListener("change", event => {
  teamMemory.set(state.team, state.player);
  state.team = event.target.value;
  if (teamMemory.has(state.team)) state.player = teamMemory.get(state.team);
  state.page = 0;
  syncTheme(); render({locate: state.team !== "ALL",chooseTeamPlayer:true});
});
byId("player").addEventListener("change", event => {state.player = event.target.value || null; render({locate: true});});
byId("context").addEventListener("change", event => {state.context = event.target.value; state.page = 0; render();});
function selectModel(model) {state.model = model; state.page = 0; render();}
document.querySelectorAll('input[name="comparison"]').forEach(input => input.addEventListener("change", () => selectModel(input.value)));
document.querySelectorAll("button[data-sort]").forEach(button => button.addEventListener("click", () => selectModel(button.dataset.sort)));
document.querySelectorAll('input[name="view"]').forEach(input => input.addEventListener("change", () => {
  state.view = input.value; state.page = 0; render();
}));
byId("advanced-toggle").addEventListener("click", () => {
  const panel = byId("advanced-panel");
  panel.hidden = !panel.hidden;
  byId("advanced-toggle").setAttribute("aria-expanded", String(!panel.hidden));
});
byId("qualified").addEventListener("change", event => {state.qualifiedOnly = event.target.checked; state.page = 0; render();});
for (const label of observedLabels) {
  const choice = el("label"), input = el("input"); input.type = "checkbox"; input.value = label;
  choice.append(input, document.createTextNode(label)); byId("status-options").append(choice);
  input.addEventListener("change", () => {
    if (input.checked) state.statuses.add(label); else state.statuses.delete(label);
    state.page = 0; render();
  });
}
byId("method-supported").textContent = new Intl.ListFormat("en", {style:"long",type:"conjunction"}).format([...directionalLabels]);
byId("clear-advanced").addEventListener("click", () => {state.qualifiedOnly = false; state.statuses.clear(); state.page = 0; render();});
byId("candidate-rows").addEventListener("click", event => {
  const row = event.target.closest("tr[data-pair]");
  if (!row) return;
  const keepFocus = document.activeElement.classList.contains("player-button");
  state.player = row.dataset.pair;
  render();
  if (keepFocus) document.querySelector("#candidate-rows .selected button").focus({preventScroll:true});
  if (window.matchMedia("(max-width:940px)").matches) byId("focus").scrollIntoView({block:"start"});
});
byId("prev").addEventListener("click", () => {if (state.page > 0) {state.page--; render();}});
byId("next").addEventListener("click", () => {state.page++; render();});
byId("locate").addEventListener("click", () => {
  render({locate: true});
  document.querySelector("#candidate-rows .selected button").focus();
});
byId("reset").addEventListener("click", () => {
  Object.assign(state, {team: "ALL", player: defaultPair, context: "Overall", model: "M2", view: "all", qualifiedOnly:false, page: 0});
  state.statuses.clear(); teamMemory.clear();
  byId("advanced-panel").hidden = true; byId("advanced-toggle").setAttribute("aria-expanded","false");
  syncTheme(); render();
});
const notes = byId("methods");
byId("methods-open").addEventListener("click", () => notes.showModal());
byId("methods-close").addEventListener("click", () => notes.close());
notes.addEventListener("click", event => {
  if (event.target !== notes) return;
  const box = notes.getBoundingClientRect();
  if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) notes.close();
});
syncTheme(); render({announce: false});

// Local Streamlit custom component transport, inactive in the portable HTML.
if (window.parent !== window && location.pathname.includes("/component/")) {
  const host = new URL(document.referrer || location.href).origin;
  const post = message => window.parent.postMessage({isStreamlitMessage: true, ...message}, host);
  let lastHeight = -1;
  function resizeFrame() {
    const height = Math.ceil(document.body.getBoundingClientRect().height);
    if (height > 0 && height !== lastHeight) {lastHeight = height; post({type:"streamlit:setFrameHeight",height});}
  }
  window.addEventListener("message", event => {
    if (event.source === window.parent && event.origin === host && event.data?.type === "streamlit:render") {
      lastHeight = -1; resizeFrame();
    }
  });
  new ResizeObserver(resizeFrame).observe(document.body);
  post({type:"streamlit:componentReady",apiVersion:1});
  resizeFrame();
}
