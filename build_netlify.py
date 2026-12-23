"""Make the folder to upload to Netlify:  .venv\\Scripts\\python build_netlify.py

Netlify's folder upload hosts files only, it does not run Python. So this copies the website and the
result files into netlify_site/ and saves the trained Random Forest as JSON for the browser to run.
"""
import json
import shutil
import sys
from pathlib import Path

import joblib

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "netlify_site"
RESULTS = ["ingest", "incidents", "statistics", "ml", "ism"]
sys.path.insert(0, str(ROOT / "pipeline"))
from s4_ml import RULE_NAME_LENGTH, RULE_QUERIES  # noqa: E402

# Security headers. Netlify reads them from a file called _headers.
HEADERS = """/*
  Content-Security-Policy: default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'
  X-Content-Type-Options: nosniff
  X-Frame-Options: DENY
  Referrer-Policy: no-referrer
"""


def tree_to_list(tree):
    """[feature, limit, left step, right step] for a question, [share of attacks] for an answer."""
    steps = []
    for i in range(tree.node_count):
        if tree.children_left[i] == -1:
            normal, attack = tree.value[i][0]
            steps.append([float(attack / (normal + attack))])
        else:
            steps.append([int(tree.feature[i]), float(tree.threshold[i]),
                          int(tree.children_left[i]), int(tree.children_right[i])])
    return steps


def model_to_dict():
    saved = joblib.load(ROOT / "models" / "random_forest_dns.joblib")
    return {"features": saved["features"], "threshold": float(saved["threshold"]),
            "rule": {"name_length": RULE_NAME_LENGTH, "queries_60s": RULE_QUERIES},
            "trees": [tree_to_list(t.tree_) for t in saved["model"].estimators_]}


def build():
    if OUT.exists():
        shutil.rmtree(OUT)          # only ever holds copies made by this script
    shutil.copytree(ROOT / "website", OUT)
    source = OUT / "source.js"
    text = source.read_text(encoding="utf-8")
    assert text.count("const HOSTED = false;") == 1
    source.write_text(text.replace("const HOSTED = false;", "const HOSTED = true;"), encoding="utf-8")
    (OUT / "results").mkdir()
    for name in RESULTS:
        shutil.copy(ROOT / "results" / f"{name}.json", OUT / "results")
    (OUT / "results" / "model.json").write_text(json.dumps(model_to_dict(), separators=(",", ":")), encoding="utf-8")
    (OUT / "_headers").write_text(HEADERS, encoding="utf-8")
    files = [f for f in OUT.rglob("*") if f.is_file()]
    print(f"Ready to upload: {OUT} ({len(files)} files, {sum(f.stat().st_size for f in files) / 1e6:.1f} MB)")


if __name__ == "__main__":
    build()
