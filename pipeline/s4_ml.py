"""Stage 4 (AI/ML): compare four detectors on labelled attacks, then use one on real logs.

Part A - labelled evaluation (SIMULATED AIT testbed, one row = one DNS query)
  train      21-22 January   learn from the past
  validation 23 January      choose each model's alert threshold
  test       24 January      used once, for the final scores
Splitting by time prevents leakage: a random split would put near-identical queries from
the same minute in both train and test. 24 January also has scans never seen in training.

Part B - Isolation Forest on the REAL OpenSSH log. It has no attack labels, so we report
which IPs look most unusual but no accuracy.
"""
import joblib
import matplotlib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.metrics import (average_precision_score, confusion_matrix, f1_score,
                             precision_recall_curve, precision_score, recall_score)

from common import PARQUET, RESULTS, ROOT, save_json

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

SEED = 42
NAME_FEATURES = ["name_length", "name_parts", "distinct_chars", "digit_ratio", "is_reverse_lookup"]
FEATURES = NAME_FEATURES + ["queries_60s", "unique_names_60s"]
SSH_FEATURES = ["failed", "invalid_user", "usernames", "connections", "accepted"]

# Rule baseline, two round numbers fixed before scoring the test day: a very long name OR a burst of queries.
RULE_NAME_LENGTH, RULE_QUERIES = 100, 100


def rule_score(df):
    """Above 1 means at least one rule limit is exceeded."""
    return np.maximum(df.name_length / RULE_NAME_LENGTH, df.queries_60s / RULE_QUERIES).to_numpy()


def fit_statistical(train):
    """Robust z-score: distance from the training median in robust SDs (same idea as stage 3)."""
    columns = train[["name_length", "queries_60s"]]
    median = columns.median()
    spread = 1.4826 * (columns - median).abs().median()
    return lambda df: ((df[columns.columns] - median) / spread).max(axis=1).to_numpy()


def best_threshold(y, score):
    """Score limit with the highest F1 on the validation day."""
    precision, recall, limits = precision_recall_curve(y, score)
    f1 = 2 * precision * recall / np.maximum(precision + recall, 1e-12)
    return float(limits[np.argmax(f1[:-1])])


def evaluate(name, score, limit, test):
    y, flagged = test.is_attack.to_numpy(), score > limit
    known = (test.attack == "dns_exfiltration").to_numpy()
    new = y & ~known
    tn, fp, fn, tp = confusion_matrix(y, flagged).ravel()
    return {
        "name": name, "threshold": float(limit),
        "precision": precision_score(y, flagged, zero_division=0), "recall": recall_score(y, flagged),
        "f1": f1_score(y, flagged), "pr_auc": average_precision_score(y, score),
        "confusion": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "recall_known": float(flagged[known].mean()), "recall_new": float(flagged[new].mean()),
        "new_found": int(flagged[new].sum()),
        "recall_by_attack": [{"attack": a, "found": int(flagged[(test.attack == a)].sum()),
                              "total": int((test.attack == a).sum())}
                             for a in ["dns_exfiltration", "dns_scan", "service_scan", "network_scan",
                                       "web_attack_or_other"]],
    }


def forest(features, train):
    return RandomForestClassifier(n_estimators=200, min_samples_leaf=5, class_weight="balanced",
                                  random_state=SEED, n_jobs=-1).fit(train[features], train.is_attack)


def isolation(train_rows):
    return IsolationForest(n_estimators=200, random_state=SEED, n_jobs=-1).fit(train_rows)


def labelled_evaluation():
    df = pd.read_parquet(PARQUET / "dns_features").sort_values("line")
    day = df.ts.dt.day
    train, valid, test = df[day <= 22], df[day == 23], df[day == 24]
    assert train.ts.max() < valid.ts.min() and valid.ts.max() < test.ts.min(), "time leakage"

    statistical = fit_statistical(train)
    rf = forest(FEATURES, train)
    # Isolation Forest assumes attacks are rare. In training 24% of queries are attacks, so
    # we test it both ways: on everything (truly unsupervised) and on normal traffic only.
    iso_all = isolation(train[FEATURES])
    iso_normal = isolation(train.loc[~train.is_attack, FEATURES])

    detectors = [
        ("Rule-based", rule_score, 1.0),
        ("Statistical threshold", statistical, 3.0),
        ("Isolation Forest (all data)", lambda d: -iso_all.score_samples(d[FEATURES]), None),
        ("Isolation Forest (normal only)", lambda d: -iso_normal.score_samples(d[FEATURES]), None),
        ("Random Forest", lambda d: rf.predict_proba(d[FEATURES])[:, 1], None),
    ]
    results, curves = [], []
    for name, score, limit in detectors:
        if limit is None:
            limit = best_threshold(valid.is_attack, score(valid))
        test_score = score(test)
        results.append(evaluate(name, test_score, limit, test))
        precision, recall, _ = precision_recall_curve(test.is_attack, test_score)
        keep = np.unique(np.linspace(0, len(recall) - 1, 150).astype(int))
        curves.append({"name": name, "recall": recall[keep].round(4).tolist(),
                       "precision": precision[keep].round(4).tolist()})

    # Ablation: how good is Random Forest without the giveaway features of the DNS name?
    behaviour = ["queries_60s", "unique_names_60s"]
    rf_behaviour = forest(behaviour, train)
    limit = best_threshold(valid.is_attack, rf_behaviour.predict_proba(valid[behaviour])[:, 1])
    ablation = evaluate("Random Forest without name features",
                        rf_behaviour.predict_proba(test[behaviour])[:, 1], limit, test)

    joblib.dump({"model": rf, "features": FEATURES, "threshold": results[-1]["threshold"]},
                ROOT / "models" / "random_forest_dns.joblib")
    return {
        "split": [{"name": n, "days": d, "rows": len(x), "attacks": int(x.is_attack.sum()),
                   "new_attacks": int((x.is_attack & (x.attack != "dns_exfiltration")).sum())}
                  for n, d, x in [("Train", "21-22 Jan", train), ("Validation", "23 Jan", valid), ("Test", "24 Jan", test)]],
        "results": results, "curves": curves, "ablation": ablation,
        "importance": sorted(({"feature": f, "value": float(v)} for f, v in zip(FEATURES, rf.feature_importances_)),
                             key=lambda r: -r["value"]),
    }


def real_log_anomalies():
    """Unusual IP-hours in the real SSH log. log1p stops huge counts from dominating."""
    df = pd.read_parquet(PARQUET / "ssh_ip_hour")
    x = np.log1p(df[SSH_FEATURES])
    model = isolation(x[df.hour < "2016-12-29"])     # learn from December only
    joblib.dump({"model": model, "features": SSH_FEATURES}, ROOT / "models" / "isolation_forest_ssh.joblib")
    df["score"] = -model.score_samples(x)
    later = df[df.hour >= "2016-12-29"].sort_values("score", ascending=False)
    top = later.head(max(1, round(len(later) * 0.01)))      # alert budget: the top 1%
    show = later.drop_duplicates("src_ip").head(10)
    return {
        "scored": len(later), "top_count": len(top),
        "top_passing_rule": int((top.failed >= 5).sum()),
        "top": [{"src_ip": r.src_ip, "hour": r.hour.strftime("%b %d %H:00"), "score": round(r.score, 3),
                 **{f: int(getattr(r, f)) for f in SSH_FEATURES}} for r in show.itertuples()],
    }


def draw_charts(evaluation):
    plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False})
    results = evaluation["results"]
    fig, axes = plt.subplots(1, len(results), figsize=(15, 3.4))
    for ax, r in zip(axes, results):
        c = r["confusion"]
        grid = np.array([[c["tn"], c["fp"]], [c["fn"], c["tp"]]])
        ax.imshow(grid / grid.sum(axis=1, keepdims=True), cmap="Blues", vmin=0, vmax=1.4)
        for i in range(2):
            for j in range(2):
                ax.text(j, i, f"{grid[i, j]:,}", ha="center", va="center", fontsize=12)
        ax.set(xticks=[0, 1], xticklabels=["normal", "attack"], yticks=[0, 1], yticklabels=["normal", "attack"],
               xlabel="Predicted")
        ax.set_title(r["name"].replace(" (", "\n("), fontsize=10.5)
    axes[0].set_ylabel("Actual")
    fig.suptitle("Confusion matrices, test day (simulated AIT data)")
    fig.tight_layout()
    fig.savefig(RESULTS / "chart_confusion.png", dpi=150)
    plt.close("all")


def main():
    (ROOT / "models").mkdir(exist_ok=True)
    evaluation = labelled_evaluation()
    real = real_log_anomalies()
    save_json("ml", {**evaluation, "features": FEATURES,
                     "rule": {"name_length": RULE_NAME_LENGTH, "queries_60s": RULE_QUERIES}, "real_log": real})
    draw_charts(evaluation)

    pd.set_option("display.width", 200, "display.max_columns", 30)
    print(pd.DataFrame(evaluation["split"]).to_string(index=False))
    columns = ["name", "threshold", "precision", "recall", "f1", "pr_auc", "recall_known", "recall_new", "confusion"]
    print(pd.DataFrame(evaluation["results"] + [evaluation["ablation"]])[columns].round(4).to_string(index=False))
    for r in evaluation["results"]:
        print(r["name"], {a["attack"]: f"{a['found']}/{a['total']}" for a in r["recall_by_attack"]})
    print("Importance:", {i["feature"]: round(i["value"], 3) for i in evaluation["importance"]})
    print("Real SSH:", {k: v for k, v in real.items() if k != "top"})
    print(pd.DataFrame(real["top"]).to_string(index=False))


if __name__ == "__main__":
    main()
