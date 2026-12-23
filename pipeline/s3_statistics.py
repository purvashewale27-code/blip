"""Stage 3 (TESTING OF HYPOTHESIS): baselines, thresholds and hypothesis tests.

Data: real OpenSSH log (hourly failed logins) and real UCI firewall records.
All tests use significance level alpha = 0.05 with Holm's correction, because running
several tests raises the chance that one is "significant" by luck.
"""
import matplotlib
import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.diagnostic import acorr_ljungbox
from statsmodels.stats.multitest import multipletests

from common import PARQUET, RESULTS, save_json

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

ALPHA = 0.05
# The log has almost no lines in this period (9 lines in 6 days). That is a logging
# outage, not "zero attacks", so these hours are left out instead of counted as 0.
OUTAGE = (pd.Timestamp("2016-12-23 11:00"), pd.Timestamp("2016-12-29 17:00"))
MAD_TO_SD = 1.4826      # makes the MAD comparable to a standard deviation
ROLLING_HOURS = 72


def load_hourly():
    df = pd.read_parquet(PARQUET / "ssh_hourly").set_index("hour").sort_index()
    df = df.reindex(pd.date_range(df.index.min(), df.index.max(), freq="h"), fill_value=0)
    return df[(df.index < OUTAGE[0]) | (df.index >= OUTAGE[1])]


def robust_limit(values):
    """median + 3 robust SDs on the log scale, converted back to counts."""
    logs = np.log1p(values)
    median = np.median(logs)
    mad = np.median(np.abs(logs - median))
    return float(np.expm1(median + 3 * MAD_TO_SD * mad))


def compare_thresholds(baseline, later):
    options = {
        "Poisson: mean + 3√mean": baseline.mean() + 3 * np.sqrt(baseline.mean()),
        "Normal: mean + 3 SD": baseline.mean() + 3 * baseline.std(),
        "99th percentile": np.percentile(baseline, 99),
        "Robust: median + 3 MAD (log scale)": robust_limit(baseline),
    }
    return [{"method": k, "limit": round(float(v), 1),
             "baseline_flagged": int((baseline > v).sum()), "baseline_hours": len(baseline),
             "later_flagged": int((later > v).sum()), "later_hours": len(later)} for k, v in options.items()]


def rolling_threshold(failed):
    """Limit for each hour, learned only from the 72 recorded hours before it."""
    return failed.shift(1).rolling(ROLLING_HOURS, min_periods=24).apply(robust_limit, raw=True)


def complete_days(failed):
    counts = failed.groupby(failed.index.date).size()
    good = counts[counts == 24].index
    return failed[np.isin(failed.index.date, good)]


def test_poisson(baseline):
    n, mean = len(baseline), baseline.mean()
    statistic = ((baseline - mean) ** 2).sum() / mean
    return {
        "id": "T1", "title": "Do failed logins arrive at a steady random rate?",
        "h0": "Hourly failed logins follow a Poisson distribution (variance = mean).",
        "h1": "The variance is larger than the mean (attacks come in bursts).",
        "test": "Chi-square index-of-dispersion test, one-sided",
        "why": f"The data are counts per equal time interval (n = {n} hours) and the expected count per hour "
               f"({mean:.0f}) is far above 5, so the chi-square approximation holds under H0.",
        "statistic": statistic, "statistic_name": "χ²", "p": stats.chi2.sf(statistic, n - 1),
        "effect": f"variance / mean = {baseline.var() / mean:.0f} (1 expected under H0)",
        "if_reject": "Attacks come in bursts. A Poisson limit would raise far too many alarms, so it is not used.",
        "if_keep": "A steady random rate is plausible, so a Poisson limit could be used.",
    }


def test_drift(failed):
    daily = complete_days(failed)
    daily = daily.groupby(daily.index.date).sum()
    before = daily[daily.index < OUTAGE[0].date()]
    after = daily[daily.index > OUTAGE[1].date()]
    u, p = stats.mannwhitneyu(before, after, alternative="two-sided", method="exact")
    return {
        "id": "T2", "title": "Did the attack level change after the logging gap?",
        "h0": "Daily failed logins have the same distribution before and after the gap.",
        "h1": "The two distributions differ.",
        "test": "Mann-Whitney U test, two-sided, exact",
        "why": f"Two separate groups of complete days ({len(before)} before, {len(after)} after). The totals are very "
               "skewed, so a t-test is unsafe; this test uses ranks. It assumes days are independent, which is only "
               "roughly true because a few attacks last 2 to 3 days, so read the p-value as approximate.",
        "statistic": u, "statistic_name": "U", "p": p,
        "effect": f"median {before.median():,.0f} per day before, {after.median():,.0f} after; "
                  f"rank-biserial r = {1 - 2 * u / (len(before) * len(after)):.2f}",
        "if_reject": "The normal level changed, so one fixed limit goes out of date and we add a rolling limit. The "
                     "fixed limit stays too, because a rolling limit slowly accepts a long attack as normal.",
        "if_keep": "There is not enough evidence that the daily level changed.",
    }


def test_night(failed):
    full = complete_days(failed)
    is_day = (full.index.hour >= 8) & (full.index.hour < 20)
    table = pd.DataFrame({"day": full[is_day].groupby(full[is_day].index.date).sum(),
                          "night": full[~is_day].groupby(full[~is_day].index.date).sum()})
    difference = np.log1p(table.night) - np.log1p(table.day)
    w, p = stats.wilcoxon(difference, alternative="two-sided", method="exact")
    return {
        "id": "T3", "title": "Are there more attacks outside working hours?",
        "h0": "The median difference (night minus day) in log failed logins is zero.",
        "h1": "The median difference is not zero.",
        "test": "Wilcoxon signed-rank test, two-sided, exact",
        "why": f"Each of {len(table)} complete days gives one pair: 08:00-20:00 and the other 12 hours. Pairing removes "
               "differences between days. The log scale makes the differences roughly symmetric "
               f"(skewness {stats.skew(difference):.2f}), as this test needs.",
        "statistic": w, "statistic_name": "W", "p": p,
        "effect": f"night / day ratio of typical volume = {np.exp(difference.median()):.2f}; "
                  f"night was busier on {(difference > 0).sum()} of {len(table)} days",
        "if_reject": "Attack volume depends on the time of day, so staffing should follow it.",
        "if_keep": "We found no reliable day/night difference, so monitoring is needed 24 hours a day. "
                   "This does not prove that the two are equal.",
    }


def test_firewall():
    df = pd.read_parquet(PARQUET / "firewall_events")

    def analyse(data):
        port = data.dst_port.map({53: "53 DNS", 80: "80 HTTP", 443: "443 HTTPS", 445: "445 SMB"}).fillna("Other")
        table = pd.crosstab(port, np.where(data.action == "allow", "allowed", "blocked"))
        chi2, p, dof, expected = stats.chi2_contingency(table)
        cramers_v = np.sqrt(chi2 / (table.values.sum() * (min(table.shape) - 1)))
        return table, chi2, p, dof, expected, cramers_v

    table, chi2, p, dof, expected, v = analyse(df)
    v_unique = analyse(df.drop_duplicates())[-1]
    result = {
        "id": "T4", "title": "Does the firewall decision depend on the destination port?",
        "h0": "Destination port group and firewall decision are independent.",
        "h1": "They are related.",
        "test": f"Pearson chi-square test of independence, {dof} degrees of freedom",
        "why": f"Both variables are categories, each record is in exactly one cell, and the smallest expected count is "
               f"{expected.min():,.0f} (at least 5 is needed). Records from one host may be related, so we rely on the "
               f"effect size; after removing exact duplicates Cramér's V is still {v_unique:.2f}.",
        "statistic": chi2, "statistic_name": "χ²", "p": p,
        "effect": f"Cramér's V = {v:.2f} (0 = none, 1 = perfect)",
        "if_reject": "The decision depends strongly on the port: port 445 (SMB) is always blocked, while web and DNS "
                     "are almost always allowed. This describes firewall policy, not attacks.",
        "if_keep": "There is no evidence that the decision depends on the port.",
    }
    share = [{"port": name, "allowed": int(row.allowed), "blocked": int(row.blocked)} for name, row in table.iterrows()]
    return result, share


def draw_charts(failed, limit, fixed, share):
    plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False})
    fig, ax = plt.subplots(figsize=(10, 4))
    for part in (failed.index < OUTAGE[0], failed.index >= OUTAGE[1]):
        ax.plot(failed.index[part], failed[part] + 1, color="#2563eb", lw=1.2,
                label="Failed logins per hour" if part[0] else None)
        ax.plot(limit.index[part], limit[part] + 1, color="#c2410c", lw=1.4, ls="--",
                label="Rolling limit (72 h)" if part[0] else None)
    ax.axhline(fixed + 1, color="#374151", lw=1.2, ls=":", label="Fixed limit (99th percentile)")
    ax.axvspan(*OUTAGE, color="#e5e7eb", label="No logs recorded")
    ax.set(yscale="log", ylabel="Count + 1 (log scale)", title="OpenSSH failed logins per hour (real data)")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))  # the log states no year
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=4, fontsize=9, frameon=False)
    fig.tight_layout()
    fig.savefig(RESULTS / "chart_failed_logins.png", dpi=150)

    fig, ax = plt.subplots(figsize=(7, 3.6))
    names = [s["port"] for s in share]
    total = np.array([s["allowed"] + s["blocked"] for s in share])
    blocked = np.array([s["blocked"] for s in share]) / total * 100
    ax.barh(names, blocked, color="#c2410c")
    for i, value in enumerate(blocked):
        ax.text(value + 1, i, f"{value:.1f}% of {total[i]:,}", va="center", fontsize=9)
    ax.set(xlim=(0, 125), xticks=range(0, 101, 25), xlabel="Records blocked (%)",
           title="Firewall decisions by destination port (real UCI data)")
    fig.tight_layout()
    fig.savefig(RESULTS / "chart_firewall_ports.png", dpi=150)
    plt.close("all")


def main():
    RESULTS.mkdir(exist_ok=True)
    hourly = load_hourly()
    failed = hourly.failed
    baseline, later = failed[failed.index < OUTAGE[0]], failed[failed.index >= OUTAGE[1]]

    firewall_test, share = test_firewall()
    tests = [test_poisson(baseline), test_drift(failed), test_night(failed), firewall_test]
    reject, adjusted, _, _ = multipletests([t["p"] for t in tests], alpha=ALPHA, method="holm")
    for test, r, p in zip(tests, reject, adjusted):
        test.update(reject=bool(r), p_adjusted=float(p), p=float(test["p"]), statistic=float(test["statistic"]))
        test["conclusion"] = test.pop("if_reject") if r else test["if_keep"]
        test.pop("if_reject", None), test.pop("if_keep")

    limit = rolling_threshold(failed)
    # Two limits together: the fixed one catches long attacks, the rolling one sudden jumps.
    fixed = float(np.percentile(baseline, 99))
    over_fixed, over_rolling = failed > fixed, failed > limit
    shapiro = stats.shapiro(baseline)
    ljung = acorr_ljungbox(np.log1p(baseline), lags=[24])
    thresholds = compare_thresholds(baseline, later)
    result = {
        "alpha": ALPHA,
        "baseline": {"hours": len(baseline), "mean": baseline.mean(), "median": baseline.median(),
                     "sd": baseline.std(), "max": int(baseline.max())},
        "checks": [
            {"name": "Shapiro-Wilk test: are hourly counts normal?", "statistic": shapiro.statistic, "p": shapiro.pvalue,
             "meaning": "Not normal, so mean + 3 SD does not have its textbook meaning."
             if shapiro.pvalue < ALPHA else "Normality is plausible."},
            {"name": "Ljung-Box test, 24 lags: are neighbouring hours independent?",
             "statistic": ljung.lb_stat.iloc[0], "p": ljung.lb_pvalue.iloc[0],
             "meaning": "Neighbouring hours are related, so T2 and T3 compare whole days instead of hours."
             if ljung.lb_pvalue.iloc[0] < ALPHA else "No sign of dependence."},
        ],
        "thresholds": thresholds,
        "alarms": {"fixed_limit": fixed, "rolling_hours": ROLLING_HOURS, "hours": len(failed),
                   "fixed": int(over_fixed.sum()), "rolling": int(over_rolling.sum()),
                   "both": int((over_fixed & over_rolling).sum()), "either": int((over_fixed | over_rolling).sum())},
        "tests": tests,
        "firewall_ports": share,
        "outage": [str(OUTAGE[0]), str(OUTAGE[1])],
        "series": [{"t": t.strftime("%Y-%m-%dT%H:%M"), "failed": int(f), "limit": None if np.isnan(m) else round(m, 1),
                    "ips": int(i)} for t, f, m, i in zip(failed.index, failed, limit, hourly.source_ips)],
    }
    save_json("statistics", result)
    draw_charts(failed, limit, fixed, share)

    print("Baseline:", result["baseline"])
    print(pd.DataFrame(thresholds).to_string(index=False))
    print("Alarm hours:", result["alarms"])
    for c in result["checks"]:
        print(f"CHECK {c['name']} stat={c['statistic']:.3f} p={c['p']:.2g} -> {c['meaning']}")
    for t in tests:
        print(f"\n{t['id']} {t['title']}\n  {t['test']}\n  {t['why']}\n  {t['statistic_name']}={t['statistic']:.1f}  p={t['p']:.3g}  "
              f"adjusted p={t['p_adjusted']:.3g}  {'REJECT H0' if t['reject'] else 'do not reject H0'}"
              f"\n  {t['effect']}\n  {t['conclusion']}")
    print(share)


if __name__ == "__main__":
    main()
