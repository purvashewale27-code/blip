"""Checks on the real pipeline output. Run:  .venv\\Scripts\\python -m pytest"""
import sys
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "pipeline")]
from backend.main import app  # noqa: E402
from common import PARQUET, RAW, load_json  # noqa: E402
from features import describe_query  # noqa: E402

client = TestClient(app)


def test_failed_logins_match_the_raw_file():
    """Count failures a second way, straight from the text, without Spark."""
    import re
    total = 0
    with open(RAW / "openssh" / "SSH.log", encoding="utf-8", errors="replace") as f:
        for line in f:
            if "Failed password for" in line:
                repeat = re.search(r"message repeated (\d+) times", line)
                total += int(repeat[1]) if repeat else 1
    assert total == load_json("ingest")["ssh_failed_attempts"]
    assert total == pd.read_parquet(PARQUET / "ssh_hourly").failed.sum()


def test_python_features_equal_spark_features():
    rows = pd.read_parquet(PARQUET / "dns_features").sample(2000, random_state=1)
    for row in rows.itertuples():
        mine = describe_query(row.name, row.query_type, row.queries_60s, row.unique_names_60s)
        for key, value in mine.items():
            assert getattr(row, key) == pytest.approx(value), (key, row.name)


def test_confusion_matrices_add_up():
    ml = load_json("ml")
    test_rows = ml["split"][2]["rows"]
    for r in ml["results"]:
        c = r["confusion"]
        assert sum(c.values()) == test_rows
        assert r["recall"] == pytest.approx(c["tp"] / (c["tp"] + c["fn"]))
        assert r["precision"] == pytest.approx(c["tp"] / (c["tp"] + c["fp"]))


def test_model_uses_no_identity_or_label():
    assert not {"client", "ts", "line", "attack", "is_attack", "name"} & set(load_json("ml")["features"])


@pytest.mark.parametrize("name", ["ingest", "incidents", "statistics", "ml", "ism"])
def test_api_serves_results(name):
    assert client.get(f"/api/results/{name}").json() == load_json(name)


def test_api_rejects_bad_input():
    assert client.get("/api/results/..%2Fsecret").status_code in (404, 422)
    assert client.post("/api/classify", json={"name": ""}).status_code == 422
    assert client.post("/api/classify", json={"name": "a" * 254}).status_code == 422


def test_live_model():
    assert not client.post("/api/classify", json={"name": "www.wikipedia.org"}).json()["model_alert"]


def test_every_website_page_and_link_opens():
    """Each page loads, and every page, script and style it points to exists."""
    import re
    pages = sorted(p.name for p in (ROOT / "website").glob("*.html"))
    menu = re.findall(r'\["(\w+\.html)"', (ROOT / "website" / "layout.js").read_text(encoding="utf-8"))
    assert set(menu) | {"index.html"} == set(pages)
    for page in pages:
        html = client.get(f"/{page}").text
        for link in re.findall(r'(?:href|src)="([^"#:]+)"', html):
            assert client.get(f"/{link}").status_code == 200, f"{page} -> {link}"


def test_browser_model_equals_python_model():
    """The Netlify version runs the Random Forest in JavaScript. Both must give the same answer."""
    import json
    import random
    import shutil
    import subprocess
    from build_netlify import model_to_dict
    if not shutil.which("node"):
        pytest.skip("Node.js is not installed")
    rng = random.Random(1)
    letters = "abcXYZ0123456789-."
    cases = [["www.wikipedia.org", 4], [" mail.example.com ", 135], ["  ", 1], ["\u00fcber.\U0001f600.de", 9]]
    cases += [["".join(rng.choices(letters, k=rng.randint(1, 253))), rng.randint(1, 300)] for _ in range(300)]
    code = (ROOT / "website" / "source.js").read_text(encoding="utf-8")
    code += "\nconst d = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
    code += "console.log(JSON.stringify(d.cases.map(([n, q]) => scoreQuery(d.model, n, q))));"
    run = subprocess.run(["node", "-e", code], input=json.dumps({"model": model_to_dict(), "cases": cases}),
                         capture_output=True, text=True, encoding="utf-8", check=True)
    answers = json.loads(run.stdout)
    assert len(answers) == len(cases)
    for (name, queries), browser in zip(cases, answers):
        python = client.post("/api/classify", json={"name": name, "queries_60s": queries}).json()
        assert browser["probability"] == pytest.approx(python["probability"], abs=1e-9), name
        assert browser["features"] == pytest.approx(python["features"]), name
        assert (browser["model_alert"], browser["rule_alert"]) == (python["model_alert"], python["rule_alert"]), name
