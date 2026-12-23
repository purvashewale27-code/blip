/* Where the pages get their data.
   On our laptop: from the FastAPI backend.
   On Netlify: from files, because a folder upload cannot run Python. build_netlify.py sets HOSTED to true there. */
const HOSTED = false;

const getJson = (url, options) => fetch(url, options).then((r) => {
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return r.json();
});
const load = (name) => getJson(HOSTED ? `/results/${name}.json` : `/api/results/${name}`);

/* Same features as pipeline/features.py */
function describeQuery(text, queries) {
  const chars = [...text];
  return {
    name_length: chars.length, name_parts: text.split(".").length, distinct_chars: new Set(chars).size,
    digit_ratio: chars.filter((c) => c >= "0" && c <= "9").length / chars.length,
    is_reverse_lookup: 0, queries_60s: queries, unique_names_60s: queries,
  };
}

/* The trained Random Forest: walk down every tree, then average the answers.
   A tree is a list of steps: [feature, limit, step if at or below, step if above], or [answer] at the end. */
function scoreQuery(model, text, queries) {
  const features = describeQuery(text.trim() || "-", queries);
  const row = model.features.map((name) => Math.fround(features[name]));   // scikit-learn also rounds to 32 bits
  let total = 0;
  for (const tree of model.trees) {
    let step = tree[0];
    while (step.length > 1) step = tree[row[step[0]] <= step[1] ? step[2] : step[3]];
    total += step[0];
  }
  const probability = total / model.trees.length;
  return {
    features, probability, limit: model.threshold, model_alert: probability > model.threshold,
    rule_alert: features.name_length > model.rule.name_length || features.queries_60s > model.rule.queries_60s,
  };
}

let savedModel;
async function classify(text, queries) {
  if (!HOSTED) return getJson("/api/classify", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: text, queries_60s: queries }) });
  savedModel ??= await getJson("/results/model.json");
  return scoreQuery(savedModel, text, queries);
}
