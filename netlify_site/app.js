/* Loads the pipeline's result files and fills the page. No number is typed in by hand here. */
const tag = (name, label = name) => el("span", { class: `tag ${name}` }, label[0].toUpperCase() + label.slice(1));
const nice = (name) => { const t = name.replaceAll("_", " "); return t[0].toUpperCase() + t.slice(1); };
const pText = (p) => (p < 0.0001 ? "less than 0.0001" : p.toFixed(4));
const sum = (list) => list.reduce((a, b) => a + b, 0);

Promise.all(["ingest", "incidents", "statistics", "ml", "ism"].map(load))
  .then(([ingest, incidents, stats, ml, ism]) => {
    fillNumbers(ingest, incidents, stats, ml, ism);
    // Every page loads this file; only the parts that exist on the page are filled.
    if ($("hero-chart")) skyline($("hero-chart"), stats.series, stats.alarms.fixed_limit, 170);
    if ($("closing-chart")) skyline($("closing-chart"), stats.series, stats.alarms.fixed_limit, 160);
    if ($("how")) howItWorks(incidents, stats);
    if ($("bigdata")) bigData(ingest);
    if ($("dashboard")) dashboard(ingest, incidents, stats);
    if ($("statistics")) statistics(stats);
    if ($("models")) models(ml);
    if ($("ism")) management(ism);
  })
  .catch((error) => {
    console.error(error);
    $("load-error").textContent = HOSTED ? "The results could not be loaded. Check your connection, then reload this page." : "The results could not be loaded. Start the backend and run the pipeline (see README), then reload this page.";
    $("load-error").hidden = false;
  });

function fillNumbers(ingest, incidents, stats, ml, ism) {
  const best = ml.results.reduce((a, b) => (b.f1 > a.f1 ? b : a));
  const values = {
    ssh_records: fmt(ingest.sources[0].records), all_records: fmt(sum(ingest.sources.map((s) => s.records))),
    incidents: fmt(incidents.total), critical: fmt(incidents.by_severity.critical || 0), seconds: Math.round(ingest.seconds),
    failed_lines: fmt(ingest.ssh_failed_lines), failed_total: fmt(ingest.ssh_failed_attempts),
    baseline_hours: fmt(stats.baseline.hours), new_attacks: fmt(ml.split[2].new_attacks),
    tests: stats.tests.length, best_f1: best.f1.toFixed(2), best_name: best.name, retention: ism.retention_days,
  };
  document.querySelectorAll("[data-n]").forEach((n) => { n.textContent = values[n.dataset.n]; });
}

function bigData(ingest) {
  const fills = ["var(--yellow)", "var(--teal)", "var(--violet)"];
  $("sources").replaceChildren(...ingest.sources.map((s, i) => el("article", { class: "source", style: `--fill:${fills[i]}` },
    el("span", { class: "kind" }, s.kind === "real" ? "Real data" : "Simulated data"), el("h3", {}, s.name),
    el("div", { class: "big" }, fmt(s.records)), el("p", {}, `records from ${s.origin}. ${s.raw_mb} MB of text became ${s.parquet_mb} MB of Parquet.`))));
  bars($("categories"), ingest.ssh_categories.map((c) => ({ label: tag(c.severity, nice(c.category)), value: c.lines })));
}

function howItWorks(incidents, stats) {
  skyline($("mini-chart"), stats.series.slice(20, 80), stats.alarms.fixed_limit, 150, "#111");
  const largest = incidents.incidents.reduce((a, b) => (b.attempts > a.attempts ? b : a));
  $("mini-alert").replaceChildren(tag(largest.severity, "High severity"), el("dl", { style: "margin-top:12px" },
    el("dt", {}, "source"), el("dd", {}, largest.src_ip), el("dt", {}, "attempts"), el("dd", {}, fmt(largest.attempts)), el("dt", {}, "started"), el("dd", {}, largest.start)));
}

function dashboard(ingest, incidents, stats) {
  const kpi = (value, label) => el("div", { class: "kpi" }, el("b", {}, value), el("span", {}, label));
  $("kpis").replaceChildren(
    kpi(fmt(ingest.ssh_failed_attempts), "failed logins"), kpi(fmt(incidents.total), "incidents after grouping"),
    kpi(fmt(ingest.ssh_accepted), "successful logins"), kpi(fmt(stats.alarms.either), `alarm hours out of ${fmt(stats.alarms.hours)}`));

  const fixed = stats.alarms.fixed_limit, gapStart = stats.outage[0].replace(" ", "T");
  const ranges = { all: stats.series, before: stats.series.filter((d) => d.t < gapStart), after: stats.series.filter((d) => d.t >= gapStart) };
  let range = "all";
  const draw = () => {
    volumeChart($("volume"), ranges[range], fixed);
    const busiest = [...ranges[range]].sort((a, b) => b.failed - a.failed).slice(0, 20);
    table($("volume-table"), [["Hour", (d) => d.t.replace("T", " ").slice(5)], ["Failed logins", (d) => fmt(d.failed), "num"], ["Addresses", (d) => d.ips, "num"], ["Result", (d) => (isAlarm(d, fixed) ? "Alarm" : "Within limits")]], busiest);
  };
  pills($("range"), [["all", "All days"], ["before", "10-23 Dec"], ["after", "29 Dec-7 Jan"]], range, (r) => { range = r; draw(); });
  draw();
  redrawWhenShown(draw);
  $("volume-legend").replaceChildren(
    el("span", {}, el("i", { style: "background:#b9b9b9" }), "Within limits"), el("span", {}, el("i", { style: "background:#ff5a1f" }), "Alarm"),
    el("span", {}, el("i", { class: "line dash", style: "color:#ffd84d" }), `Fixed limit: ${fmt(Math.round(fixed))} per hour`),
    el("span", {}, el("i", { class: "line", style: "color:#5eead4" }), `Rolling limit: last ${stats.alarms.rolling_hours} hours (hidden where it is above the chart)`));

  // Incidents
  const rule = incidents.rule, covered = incidents.attempts_covered / incidents.attempts_total;
  $("rule-note").textContent = `Rule: ${rule.max_retry} or more failed logins from one address in ${rule.window}. Nearby alerts are joined. These incidents hold ${pct(covered, 0)} of all failed logins.`;
  let level = "all", shown = 10;
  const drawIncidents = () => {
    const rows = incidents.incidents.filter((i) => level === "all" || i.severity === level);
    table($("incident-table"), [
      ["Severity", (i) => tag(i.severity)], ["Source", (i) => i.src_ip, "nowrap"], ["Started", (i) => i.start, "nowrap hide-mobile"],
      ["Ended", (i) => i.end, "nowrap hide-mobile"], ["Failed logins", (i) => fmt(i.attempts), "num"],
      ["Usernames", (i) => fmt(i.usernames), "num hide-mobile"], ["Peak in 10 min", (i) => fmt(i.peak_10min), "num hide-mobile"],
      ["Login after?", (i) => (i.logins_after ? `Yes, as ${i.login_user}` : "No"), "nowrap"]], rows.slice(0, shown));
    $("more").hidden = shown >= rows.length;
  };
  const counts = incidents.by_severity;
  pills($("severity"), [["all", `All ${fmt(incidents.total)}`], ...["critical", "high", "medium", "low"].map((s) => [s, `${nice(s)} ${fmt(counts[s] || 0)}`])], level, (s) => { level = s; shown = 10; drawIncidents(); });
  $("more").onclick = () => { shown += 10; drawIncidents(); };
  drawIncidents();

  bars($("top-ips"), incidents.top_ips.slice(0, 8).map((r) => ({ label: r.src_ip, value: r.attempts })));
  bars($("top-users"), incidents.top_users.slice(0, 8).map((r) => ({ label: r.user, value: r.attempts })));
}

function statistics(stats) {
  const show = (t) => {
    const row = (name, value) => el("div", {}, el("dt", {}, name), el("dd", {}, value));
    $("test-stage").replaceChildren(el("h3", {}, t.title), el("dl", {},
      row("H0, the “nothing special” claim", t.h0), row("H1, the alternative", t.h1), row("Test used", t.test), row("Why this test fits", t.why),
      row("Result", `${t.statistic_name} = ${fmt(Math.round(t.statistic * 10) / 10)}, adjusted p-value ${t.p_adjusted < 0.0001 ? "" : "= "}${pText(t.p_adjusted)}. ${t.effect[0].toUpperCase() + t.effect.slice(1)}.`)),
      el("div", { class: "verdict" }, el("b", {}, t.reject ? "Reject H0" : "Do not reject H0"), t.conclusion));
  };
  pills($("test-list"), stats.tests.map((t) => [t.id, t.title]), stats.tests[0].id, (id) => show(stats.tests.find((t) => t.id === id)));
  show(stats.tests[0]);

  table($("thresholds"), [
    ["Method", (t) => t.method], ["Limit per hour", (t) => fmt(Math.round(t.limit)), "num"],
    ["Alarm hours while learning", (t) => `${t.baseline_flagged} (${pct(t.baseline_flagged / t.baseline_hours)})`, "num"],
    ["Alarm hours after the gap", (t) => `${t.later_flagged} (${pct(t.later_flagged / t.later_hours)})`, "num"]], stats.thresholds);
  const a = stats.alarms;
  $("threshold-note").textContent = `We chose the 99th percentile because it needs no bell-shaped data and flags about 1 in 100 hours in the learning period. We also use a rolling limit. The fixed limit raised ${a.fixed} alarms (long attacks), the rolling limit ${a.rolling} (sudden jumps), and ${a.both} hours were flagged by both.`;
  $("checks").replaceChildren(...stats.checks.map((c) => el("div", { class: "check" }, el("b", {}, c.name), el("span", {}, `p-value ${c.p < 0.0001 ? "" : "= "}${pText(c.p)}. ${c.meaning}`))));

  const box = el("div", { class: "bars" });
  for (const p of stats.firewall_ports) {
    const total = p.allowed + p.blocked, share = p.blocked / total;
    const stack = el("div", { class: "stack" }, p.blocked === 0 ? null : el("i", { style: `width:${share * 100}%;background:var(--series-2)` }), p.allowed === 0 ? null : el("i", { style: `width:${(1 - share) * 100}%;background:var(--series-1)` }));
    box.append(el("span", {}, p.port), el("div", { class: "stack-row" }, stack, el("small", {}, `${pct(share)} blocked of ${fmt(total)}`)));
  }
  $("ports").replaceChildren(el("div", { class: "legend" }, el("span", {}, el("i", { style: "background:var(--series-2)" }), "Blocked"), el("span", {}, el("i", { style: "background:var(--series-1)" }), "Allowed")), box);
}

function models(ml) {
  const results = ml.results, best = (key) => Math.max(...results.map((r) => r[key]));
  const cell = (key) => (r) => el(r[key] === best(key) ? "b" : "span", {}, pct(r[key]));
  table($("scores"), [
    ["Detector", (r) => r.name], ["Precision", cell("precision"), "num"], ["Recall", cell("recall"), "num"], ["F1", cell("f1"), "num"],
    ["PR-AUC", cell("pr_auc"), "num"], ["False alarms", (r) => fmt(r.confusion.fp), "num"], ["Missed attacks", (r) => fmt(r.confusion.fn), "num"]], results);

  const box = el("div", { class: "bars" });
  for (const r of results) {
    const bar = (v, n) => el("div", { class: "bar" }, v === 0 ? null : el("i", { style: `width:${v * 82}%;--fill:var(--series-${n})` }), el("b", {}, pct(v)));
    box.append(el("span", {}, r.name), el("div", { class: "pair" }, bar(r.recall_known, 1), bar(r.recall_new, 2)));
  }
  $("known-new").replaceChildren(box);
  const rf = results.find((r) => r.name === "Random Forest"), rule = results.find((r) => r.name === "Rule-based");
  const scan = rule.recall_by_attack.find((a) => a.attack === "dns_scan");
  $("ml-callout").textContent = `Random Forest had ${fmt(rf.confusion.fp)} false alarms but found ${rf.new_found} of ${ml.split[2].new_attacks} new attack queries. The simple rule found ${scan.found} of ${scan.total} DNS scan queries. That is why we keep both.`;

  let chosen = "Random Forest";
  const look = (name) => {
    chosen = name;
    const r = results.find((x) => x.name === name), c = r.confusion;
    const box = (n, total, text) => el("div", { style: `--p:${n / total}` }, el("b", {}, fmt(n)), text);
    $("confusion").replaceChildren(el("div", { class: "matrix" },
      el("span", {}, ""), el("span", {}, "No alert"), el("span", {}, "Alert"),
      el("span", {}, "Normal"), box(c.tn, c.tn + c.fp, "correctly ignored"), box(c.fp, c.tn + c.fp, "false alarms"),
      el("span", {}, "Attack"), box(c.fn, c.fn + c.tp, "missed"), box(c.tp, c.fn + c.tp, "caught")));
    prChart($("pr"), ml.curves, name, r);
  };
  pills($("detectors"), results.map((r) => [r.name, r.name]), "Random Forest", look);
  look(chosen);
  redrawWhenShown(() => look(chosen));

  const real = ml.real_log;
  $("real-note").textContent = `Isolation Forest on the real SSH log. It learned December and scored ${fmt(real.scored)} address-hours after the gap. There are no attack labels here, so we show the most unusual addresses and claim no accuracy. All ${real.top_count} in the top 1% also break the 5-failure rule.`;
  table($("real-table"), [["Source", (r) => r.src_ip, "nowrap"], ["Hour", (r) => r.hour, "nowrap"], ["Failed", (r) => fmt(r.failed), "num"], ["Usernames", (r) => r.usernames, "num"], ["Score", (r) => r.score.toFixed(2), "num"]], real.top.slice(0, 8));
  tryModel();
}

function tryModel() {
  const name = $("dns-name"), rate = $("dns-rate"), out = $("try-result");
  const sync = () => { $("rate-out").textContent = rate.value; };
  rate.oninput = sync;
  const run = async () => {
    try {
      const r = await classify(name.value, Number(rate.value));
      out.replaceChildren(
        el("p", {}, el("b", {}, r.model_alert ? "Random Forest: alert. " : "Random Forest: looks normal. "), `Attack score ${pct(r.probability, 0)}, limit ${pct(r.limit, 0)}.`),
        el("p", {}, el("b", {}, r.rule_alert ? "Simple rule: alert. " : "Simple rule: looks normal. "), `Name length ${r.features.name_length}, ${r.features.queries_60s} queries in a minute.`));
    } catch { out.replaceChildren(el("p", {}, HOSTED ? "The check did not run. Check your connection, then try again." : "The check did not run. Make sure the backend is running, then try again.")); }
  };
  // Made-up example: random letters and digits, the shape that hidden data has.
  const letters = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz0123456789";
  const chunk = () => Array.from({ length: 45 }, () => letters[Math.floor(Math.random() * letters.length)]).join("");
  const examples = { normal: () => ["www.wikipedia.org", 4], theft: () => [`3x6-.12-.${chunk()}-.${chunk()}-.${chunk()}-.${chunk()}-.example.com`, 4], scan: () => ["mail.example.com", 135] };
  document.querySelectorAll("[data-example]").forEach((b) => { b.onclick = () => { [name.value, rate.value] = examples[b.dataset.example](); sync(); run(); }; });
  $("try").onsubmit = (e) => { e.preventDefault(); run(); };
}

function management(ism) {
  $("lifecycle").replaceChildren(...ism.lifecycle.map((s) => el("li", {}, el("b", {}, s.step), el("small", {}, `NIST CSF: ${s.csf}`), s.does)));
  $("timeline").replaceChildren(
    el("div", {}, `Day 0 to ${ism.searchable_days}`, el("small", {}, "Fast search")), el("div", {}, `Day ${ism.searchable_days} to ${ism.retention_days}`, el("small", {}, "Archive")),
    el("div", {}, "After", el("small", {}, "Delete")));
  table($("retention"), [["Records", (r) => r.type], ["Searchable", (r) => r.searchable], ["Kept for", (r) => r.total], ["Reason", (r) => r.basis]], ism.retention);
  const c = ism.retention_check;
  $("retention-note").textContent = `Worked example: at a review on ${new Date(c.review_date).toLocaleDateString("en-GB", { day: "numeric", month: "long" })}, ${c.expired} of ${c.partitions} daily folders would be past ${ism.retention_days} days. The script only lists them. A person must approve deletion.`;
  const x = ism.example_critical;
  $("playbook-note").textContent = `Worked example: address ${x.src_ip} failed ${x.attempts} times on ${x.start}, then logged in as ${x.login_user}. This user logged in from the same address ${x.logins_same_user_ip} times in the log, so a typing mistake is likely. Step 1 still has to confirm it.`;
  $("playbook").replaceChildren(...ism.playbook.map((s) => el("li", {}, el("b", {}, el("span", {}, s.step), el("small", {}, s.time)), s.does)));
  table($("compliance"), [["What is needed", (r) => r.need], ["ISO 27001:2022", (r) => r.iso], ["NIST CSF 2.0", (r) => r.csf || "No direct match"], ["In this project", (r) => r.evidence], ["Status", (r) => tag(r.status)]], ism.compliance);
}
