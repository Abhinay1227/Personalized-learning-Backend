#!/usr/bin/env python3
"""
PLEP corrected evaluation on OULAD
==================================

Fixes the methodological problems in the original train_model.py:

  1. Unit of analysis is the ENROLLMENT (module, presentation, student), not the
     student id pooled across all courses.
  2. Exams (and banked results) are excluded. Exam scores are the end-of-course
     outcome, so using them as input leaks the label.
  3. The label is final_result only (Fail/Withdrawn = at risk). The old 3-tier
     label used the mean score, which was also an input feature.
  4. Features are computed only from what was known up to a cutoff day, and
     students who had already unregistered by that day are removed (their
     outcome is already known, so predicting it is meaningless).
  5. Cross-validation is grouped by student id (a student retaking a course or
     taking several modules never appears in both train and test).
  6. Repeated CV with mean/std, a corrected resampled t-test between models,
     and a temporal split (train on earlier years, test on later years).
  7. The 3-tier Low/Medium/High display is derived from the predicted
     probability and checked for calibration, instead of being the label.

Usage
-----
  python plep_experiments.py --data /path/to/oulad_csvs --out results

Needs in --data: studentAssessment.csv, assessments.csv, studentInfo.csv
and (strongly recommended) studentRegistration.csv.
Optional packages: lightgbm, xgboost (used if installed).
"""
import argparse
import json
import os
import platform
import sys
import time
import warnings

import joblib
import numpy as np
import pandas as pd
from scipy import stats
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import (GradientBoostingClassifier,
                              HistGradientBoostingClassifier,
                              RandomForestClassifier)
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, average_precision_score,
                             balanced_accuracy_score, brier_score_loss,
                             f1_score, roc_auc_score)
from sklearn.model_selection import StratifiedGroupKFold, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore")

KEY = ["code_module", "code_presentation", "id_student"]
PRES = ["code_module", "code_presentation"]
CORE = ["avg_score", "total_quizzes", "latest_score"]
EXTENDED = CORE + ["submit_rate", "mean_lateness", "n_due"]
FEATURE_SETS = {"core3": CORE, "extended": EXTENDED}


# ----------------------------------------------------------------------------
# Loading and feature construction
# ----------------------------------------------------------------------------
def load_oulad(data_dir):
    def path(name):
        return os.path.join(data_dir, name)

    for name in ["studentAssessment.csv", "assessments.csv", "studentInfo.csv"]:
        if not os.path.exists(path(name)):
            sys.exit(f"Missing {name} in {data_dir}")
    sa = pd.read_csv(path("studentAssessment.csv"))
    asm = pd.read_csv(path("assessments.csv"))
    si = pd.read_csv(path("studentInfo.csv"))
    reg = None
    if os.path.exists(path("studentRegistration.csv")):
        reg = pd.read_csv(path("studentRegistration.csv"))
    else:
        print("WARNING: studentRegistration.csv not found. Students who already "
              "withdrew before the cutoff will NOT be removed, which inflates "
              "early-prediction results.")
    sa["score"] = pd.to_numeric(sa["score"], errors="coerce")
    sa["date_submitted"] = pd.to_numeric(sa["date_submitted"], errors="coerce")
    asm["date"] = pd.to_numeric(asm["date"], errors="coerce")
    return sa, asm, si, reg


def build_enrollments(si, reg):
    enroll = si[KEY + ["final_result"]].drop_duplicates(KEY).copy()
    enroll["y"] = enroll["final_result"].isin(["Fail", "Withdrawn"]).astype(int)
    if reg is not None:
        r = reg[KEY + ["date_registration", "date_unregistration"]].copy()
        r["date_registration"] = pd.to_numeric(r["date_registration"], errors="coerce")
        r["date_unregistration"] = pd.to_numeric(r["date_unregistration"], errors="coerce")
        enroll = enroll.merge(r.drop_duplicates(KEY), on=KEY, how="left")
    return enroll


def build_submissions(sa, asm):
    """Non-exam, non-banked assessment submissions with deadline info."""
    a = asm[PRES + ["id_assessment", "assessment_type", "date", "weight"]]
    s = sa.merge(a, on="id_assessment", how="inner")
    s = s[s["assessment_type"].isin(["TMA", "CMA"])]
    if "is_banked" in s.columns:
        s = s[s["is_banked"] == 0]
    s = s.dropna(subset=["score", "date_submitted"])
    s = s.sort_values(["date_submitted", "id_assessment"]).copy()
    s["lateness"] = s["date_submitted"] - s["date"]
    asm_ne = asm[asm["assessment_type"].isin(["TMA", "CMA"])]
    return s, asm_ne


def snapshot(enroll, subs, asm_ne, day, use_registration=True):
    """Features for every enrollment using only information up to `day`."""
    e = enroll
    if use_registration and "date_unregistration" in e.columns:
        reg_ok = e["date_registration"].fillna(-1e9) <= day
        still_in = e["date_unregistration"].isna() | (e["date_unregistration"] > day)
        e = e[reg_ok & still_in]
    s = subs[subs["date_submitted"] <= day]
    agg = (s.groupby(KEY, sort=False)
             .agg(avg_score=("score", "mean"),
                  total_quizzes=("score", "count"),
                  latest_score=("score", "last"),
                  mean_lateness=("lateness", "mean"))
             .reset_index())
    due = (asm_ne[asm_ne["date"] <= day].groupby(PRES).size()
           .rename("n_due").reset_index())
    out = e.merge(agg, on=KEY, how="left").merge(due, on=PRES, how="left")
    for c in ["avg_score", "total_quizzes", "latest_score", "mean_lateness", "n_due"]:
        out[c] = out[c].fillna(0.0)
    out["submit_rate"] = np.where(out["n_due"] > 0,
                                  out["total_quizzes"] / out["n_due"].where(out["n_due"] > 0, 1),
                                  0.0).clip(0, 1)
    out["cutoff"] = day
    return out


# ----------------------------------------------------------------------------
# Models and metrics
# ----------------------------------------------------------------------------
def model_zoo():
    zoo = {
        "Majority (no skill)": lambda: DummyClassifier(strategy="prior"),
        "Logistic Regression": lambda: Pipeline([
            ("sc", StandardScaler()),
            ("clf", LogisticRegression(max_iter=1000))]),
        "Random Forest": lambda: RandomForestClassifier(
            n_estimators=150, max_depth=10, random_state=0, n_jobs=-1),
        "Gradient Boosting": lambda: GradientBoostingClassifier(
            n_estimators=120, learning_rate=0.1, random_state=0),
        "HistGradientBoosting": lambda: HistGradientBoostingClassifier(random_state=0),
    }
    try:
        import lightgbm as lgb
        zoo["LightGBM"] = lambda: lgb.LGBMClassifier(
            n_estimators=200, learning_rate=0.05, verbose=-1, random_state=0)
    except Exception:
        pass
    try:
        import xgboost as xgb
        zoo["XGBoost"] = lambda: xgb.XGBClassifier(
            n_estimators=200, learning_rate=0.05, max_depth=4,
            eval_metric="logloss", random_state=0, n_jobs=-1)
    except Exception:
        pass
    return zoo


def metrics(y, p, thr=0.5):
    pred = (p >= thr).astype(int)
    return dict(
        auc=roc_auc_score(y, p) if len(np.unique(y)) > 1 else np.nan,
        pr_auc=average_precision_score(y, p),
        f1=f1_score(y, pred, zero_division=0),
        bal_acc=balanced_accuracy_score(y, pred),
        acc=accuracy_score(y, pred),
    )


def grouped_cv(df, feats, make_model, n_repeats, n_splits=5, seed0=0):
    X, y, g = df[feats].values, df["y"].values, df["id_student"].values
    rows, oofs = [], []
    for r in range(n_repeats):
        skf = StratifiedGroupKFold(n_splits=n_splits, shuffle=True,
                                   random_state=seed0 + r)
        oof = np.zeros(len(df))
        for f, (tr, te) in enumerate(skf.split(X, y, g)):
            m = make_model()
            m.fit(X[tr], y[tr])
            p = m.predict_proba(X[te])[:, 1]
            oof[te] = p
            rows.append(dict(repeat=r, fold=f, n_train=len(tr), n_test=len(te),
                             **metrics(y[te], p)))
        oofs.append(oof)
    return pd.DataFrame(rows), oofs


def nadeau_bengio(a, b, n_train, n_test):
    """Corrected resampled t-test on paired per-fold scores."""
    d = np.asarray(a) - np.asarray(b)
    j = len(d)
    var = d.var(ddof=1)
    if var == 0:
        return float(d.mean()), 1.0
    t = d.mean() / np.sqrt((1.0 / j + n_test / n_train) * var)
    return float(d.mean()), float(2 * stats.t.sf(abs(t), j - 1))


def boot_auc_ci(y, p, n_boot=200, seed=0):
    rng = np.random.default_rng(seed)
    n = len(y)
    vals = []
    for _ in range(n_boot):
        idx = rng.integers(0, n, n)
        if len(np.unique(y[idx])) > 1:
            vals.append(roc_auc_score(y[idx], p[idx]))
    return float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))


def ece(y, p, bins=10):
    edges = np.linspace(0, 1, bins + 1)
    idx = np.clip(np.digitize(p, edges) - 1, 0, bins - 1)
    total = 0.0
    for b in range(bins):
        m = idx == b
        if m.any():
            total += m.mean() * abs(y[m].mean() - p[m].mean())
    return float(total)


# ----------------------------------------------------------------------------
# Experiments
# ----------------------------------------------------------------------------
def audit(sa, asm, si, enroll, subs, asm_ne, has_reg, out):
    """Reproduce the original pipeline, then remove each flaw one at a time."""
    rows = []
    rf = lambda: RandomForestClassifier(n_estimators=150, max_depth=10, random_state=42)

    # A: the original train_model.py protocol (3-class label from mean score)
    s = sa.dropna(subset=["score"]).sort_values(["id_student", "date_submitted"])
    agg = s.groupby("id_student").agg(
        avg_score=("score", "mean"), total_quizzes=("score", "count"),
        latest_score=("score", "last")).reset_index()
    info = si[["id_student", "final_result"]].drop_duplicates("id_student")
    df = agg.merge(info, on="id_student")
    lab3 = np.where(df["final_result"].isin(["Fail", "Withdrawn"]), 2,
                    np.where(df["avg_score"] > 75, 0, 1))
    Xa = df[CORE].values
    Xtr, Xte, ytr, yte = train_test_split(Xa, lab3, test_size=0.2,
                                          random_state=42, stratify=lab3)
    m = rf().fit(Xtr, ytr)
    pr = m.predict(Xte)
    rows.append(dict(setting="A. Original protocol (3-tier label from mean score, exams included, pooled per student, random split)",
                     n=len(df), accuracy=accuracy_score(yte, pr),
                     f1=f1_score(yte, pr, average="macro"), auc=np.nan))

    # A2: same, but label = final_result only (binary at risk)
    yb = df["final_result"].isin(["Fail", "Withdrawn"]).astype(int).values
    Xtr, Xte, ytr, yte = train_test_split(Xa, yb, test_size=0.2,
                                          random_state=42, stratify=yb)
    m = rf().fit(Xtr, ytr)
    p = m.predict_proba(Xte)[:, 1]
    rows.append(dict(setting="A2. + label no longer depends on an input feature",
                     n=len(df), accuracy=accuracy_score(yte, p >= .5),
                     f1=f1_score(yte, p >= .5), auc=roc_auc_score(yte, p)))

    # A3: also drop exams and banked results (still pooled per student, random split)
    s3 = subs.sort_values(["id_student", "date_submitted", "id_assessment"])
    agg3 = s3.groupby("id_student").agg(
        avg_score=("score", "mean"), total_quizzes=("score", "count"),
        latest_score=("score", "last")).reset_index()
    df3 = agg3.merge(info, on="id_student")
    y3 = df3["final_result"].isin(["Fail", "Withdrawn"]).astype(int).values
    Xtr, Xte, ytr, yte = train_test_split(df3[CORE].values, y3, test_size=0.2,
                                          random_state=42, stratify=y3)
    m = rf().fit(Xtr, ytr)
    p = m.predict_proba(Xte)[:, 1]
    rows.append(dict(setting="A3. + exams and banked results removed from features",
                     n=len(df3), accuracy=accuracy_score(yte, p >= .5),
                     f1=f1_score(yte, p >= .5), auc=roc_auc_score(yte, p)))

    # A4: per-enrollment units, grouped CV, whole course visible
    snap = snapshot(enroll, subs, asm_ne, 10 ** 6, use_registration=False)
    res, _ = grouped_cv(snap, CORE, rf, n_repeats=1)
    rows.append(dict(setting="A4. + one row per enrollment, grouped-by-student CV (whole course visible)",
                     n=len(snap), accuracy=res["acc"].mean(), f1=res["f1"].mean(),
                     auc=res["auc"].mean()))

    # A5: honest early prediction at day 90, already-withdrawn students removed
    if has_reg:
        snap = snapshot(enroll, subs, asm_ne, 90, use_registration=True)
        res, _ = grouped_cv(snap, CORE, rf, n_repeats=1)
        rows.append(dict(setting="A5. + early prediction at day 90, students already withdrawn removed",
                         n=len(snap), accuracy=res["acc"].mean(), f1=res["f1"].mean(),
                         auc=res["auc"].mean()))
    table = pd.DataFrame(rows)
    table.to_csv(os.path.join(out, "audit_leakage_ablation.csv"), index=False)
    return table


def run_cv_suite(enroll, subs, asm_ne, cutoffs, has_reg, repeats, out):
    zoo = model_zoo()
    summary, per_fold, tests = [], [], []
    for day in cutoffs:
        snap = snapshot(enroll, subs, asm_ne, day, use_registration=has_reg)
        base = snap["y"].mean()
        print(f"\n=== cutoff day {day}: {len(snap)} enrollments, at-risk rate {base:.3f}")
        for fs_name, feats in FEATURE_SETS.items():
            fold_auc = {}
            for name, mk in zoo.items():
                res, _ = grouped_cv(snap, feats, mk, repeats)
                res.insert(0, "cutoff", day)
                res.insert(1, "feature_set", fs_name)
                res.insert(2, "model", name)
                per_fold.append(res)
                fold_auc[name] = (res["auc"].values, res["n_train"].mean(), res["n_test"].mean())
                summary.append(dict(cutoff=day, feature_set=fs_name, model=name,
                                    n=len(snap), at_risk_rate=base,
                                    **{f"{k}_mean": res[k].mean() for k in ["auc", "pr_auc", "f1", "bal_acc", "acc"]},
                                    **{f"{k}_std": res[k].std() for k in ["auc", "pr_auc", "f1", "bal_acc", "acc"]}))
                print(f"  [{fs_name:8s}] {name:22s} AUC {res['auc'].mean():.4f} +/- {res['auc'].std():.4f} "
                      f"F1 {res['f1'].mean():.3f}")
            ref = "Random Forest"
            for name, (a, ntr, nte) in fold_auc.items():
                if name == ref:
                    continue
                diff, p = nadeau_bengio(fold_auc[ref][0], a, ntr, nte)
                tests.append(dict(cutoff=day, feature_set=fs_name, a=ref, b=name,
                                  auc_diff=diff, p_corrected_t=p))
    summary = pd.DataFrame(summary)
    summary.to_csv(os.path.join(out, "cv_summary.csv"), index=False)
    pd.concat(per_fold).to_csv(os.path.join(out, "cv_per_fold.csv"), index=False)
    pd.DataFrame(tests).to_csv(os.path.join(out, "model_comparison_tests.csv"), index=False)
    return summary, pd.DataFrame(tests)


def run_temporal(enroll, subs, asm_ne, cutoffs, has_reg, train_years, out):
    zoo = {k: v for k, v in model_zoo().items() if k != "Majority (no skill)"}
    rows = []
    for day in cutoffs:
        snap = snapshot(enroll, subs, asm_ne, day, use_registration=has_reg)
        year = snap["code_presentation"].str[:4]
        tr = snap[year.isin(train_years)]
        te = snap[~year.isin(train_years)]
        te = te[~te["id_student"].isin(set(tr["id_student"]))]
        if len(tr) == 0 or len(te) == 0:
            continue
        for fs_name, feats in FEATURE_SETS.items():
            for name, mk in zoo.items():
                m = mk().fit(tr[feats].values, tr["y"].values)
                p = m.predict_proba(te[feats].values)[:, 1]
                lo, hi = boot_auc_ci(te["y"].values, p)
                rows.append(dict(cutoff=day, feature_set=fs_name, model=name,
                                 n_train=len(tr), n_test=len(te),
                                 auc_ci_low=lo, auc_ci_high=hi,
                                 **metrics(te["y"].values, p)))
    t = pd.DataFrame(rows)
    t.to_csv(os.path.join(out, "temporal_split.csv"), index=False)
    return t


def run_pooled_and_export(enroll, subs, asm_ne, cutoffs, has_reg, repeats,
                          tier_low, tier_high, out):
    """One model usable at any day of the course (the deployment setting)."""
    long = pd.concat([snapshot(enroll, subs, asm_ne, d, use_registration=has_reg)
                      for d in cutoffs], ignore_index=True)
    long["day"] = long["cutoff"]
    feats = CORE + ["day"]
    mk = model_zoo()["Random Forest"]
    res_rows, tier_rows, cal_rows = [], [], []
    X, y, g = long[feats].values, long["y"].values, long["id_student"].values
    for r in range(repeats):
        skf = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=r)
        oof = np.zeros(len(long))
        for tr, te in skf.split(X, y, g):
            oof[te] = mk().fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
        for d in cutoffs:
            m = (long["cutoff"] == d).values
            res_rows.append(dict(repeat=r, cutoff=d, **metrics(y[m], oof[m])))
        if r == 0:
            tier = np.where(oof < tier_low, "Low", np.where(oof < tier_high, "Medium", "High"))
            for t in ["Low", "Medium", "High"]:
                m = tier == t
                tier_rows.append(dict(tier=t, n=int(m.sum()), share=float(m.mean()),
                                      observed_at_risk_rate=float(y[m].mean()) if m.any() else np.nan))
            cal_rows.append(dict(brier=brier_score_loss(y, oof), ece=ece(y, oof)))
    pooled = pd.DataFrame(res_rows).groupby("cutoff").agg(["mean", "std"])
    pooled.columns = ["_".join(c) for c in pooled.columns]
    pooled.drop(columns=[c for c in pooled.columns if c.startswith("repeat")]).to_csv(
        os.path.join(out, "pooled_model_cv.csv"))
    pd.DataFrame(tier_rows).to_csv(os.path.join(out, "tier_validity.csv"), index=False)
    pd.DataFrame(cal_rows).to_csv(os.path.join(out, "calibration.csv"), index=False)

    final = mk().fit(X, y)
    # n_jobs=-1 helps training but makes single-row prediction ~10x slower
    # (thread start-up cost), so serve the model single-threaded.
    final.set_params(n_jobs=1)
    bundle = dict(model=final, features=feats, task="P(at-risk = Fail or Withdrawn)",
                  tier_thresholds=dict(low_below=tier_low, high_from=tier_high),
                  note="day = days since course start, as used in training")
    path = os.path.join(out, "risk_model_v2.pkl")
    joblib.dump(bundle, path)
    return path, pd.DataFrame(tier_rows), pd.DataFrame(cal_rows)


def benchmark_latency(bundle_path, out, n=1000):
    b = joblib.load(bundle_path)
    model = b["model"]
    x = np.array([[62.0, 5.0, 58.0, 90.0]])
    for _ in range(50):
        model.predict_proba(x)
    t = []
    for _ in range(n):
        s = time.perf_counter()
        model.predict_proba(x)
        t.append((time.perf_counter() - s) * 1000)
    info = dict(mean_ms=float(np.mean(t)), p95_ms=float(np.percentile(t, 95)),
                n_calls=n, machine=platform.platform(),
                processor=platform.processor() or platform.machine(),
                model_file_mb=os.path.getsize(bundle_path) / 1e6)
    json.dump(info, open(os.path.join(out, "latency.json"), "w"), indent=2)
    return info


def make_figure(summary, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4), sharey=True)
    show = ["Logistic Regression", "Random Forest", "Gradient Boosting"]
    for ax, fs in zip(axes, FEATURE_SETS):
        for name in show:
            d = summary[(summary.feature_set == fs) & (summary.model == name)].sort_values("cutoff")
            if d.empty:
                continue
            ax.errorbar(d["cutoff"], d["auc_mean"], yerr=d["auc_std"], marker="o",
                        ms=3, capsize=2, label=name)
        ax.set_title(f"Feature set: {fs}")
        ax.set_xlabel("Cutoff day (days since course start)")
        ax.grid(alpha=.3)
    axes[0].set_ylabel("ROC AUC (at-risk), grouped CV")
    axes[0].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "fig_auc_vs_cutoff.png"), dpi=200)
    plt.close(fig)


def latex_table(summary, out, fs="core3", days=None):
    models = ["Logistic Regression", "Random Forest", "Gradient Boosting"]
    d = summary[summary.feature_set == fs]
    days = days or sorted(d["cutoff"].unique())
    lines = [r"\begin{table}[htbp]",
             rf"\caption{{ROC AUC for at-risk prediction by cutoff day ({fs} features), mean $\pm$ std over grouped 5-fold CV}}",
             rf"\label{{tab:cv_{fs}}}", r"\centering\scriptsize",
             r"\begin{tabular}{@{}l" + "c" * len(models) + r"@{}}", r"\toprule",
             r"\textbf{Day} & " + " & ".join(rf"\textbf{{{m}}}" for m in models) + r" \\",
             r"\midrule"]
    for day in days:
        cells = []
        for m in models:
            r = d[(d.cutoff == day) & (d.model == m)]
            cells.append(f"{r['auc_mean'].iloc[0]:.3f} $\\pm$ {r['auc_std'].iloc[0]:.3f}" if len(r) else "--")
        lines.append(f"{int(day)} & " + " & ".join(cells) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    open(os.path.join(out, f"table_cv_{fs}.tex"), "w").write("\n".join(lines))


# ----------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", default="results")
    ap.add_argument("--cutoffs", default="30,60,90,120,180,240")
    ap.add_argument("--repeats", type=int, default=2)
    ap.add_argument("--train-years", default="2013")
    ap.add_argument("--tier-low", type=float, default=0.33)
    ap.add_argument("--tier-high", type=float, default=0.66)
    ap.add_argument("--skip-audit", action="store_true")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    cutoffs = [int(c) for c in args.cutoffs.split(",")]
    train_years = args.train_years.split(",")

    sa, asm, si, reg = load_oulad(args.data)
    has_reg = reg is not None
    enroll = build_enrollments(si, reg)
    subs, asm_ne = build_submissions(sa, asm)
    print(f"{len(enroll)} enrollments, {enroll['id_student'].nunique()} distinct students, "
          f"{len(subs)} TMA/CMA submissions (exams and banked results excluded)")

    if not args.skip_audit:
        print("\n--- Leakage ablation (what each fix does to the headline number) ---")
        a = audit(sa, asm, si, enroll, subs, asm_ne, has_reg, args.out)
        print(a.to_string(index=False, float_format=lambda v: f"{v:.4f}"))

    summary, tests = run_cv_suite(enroll, subs, asm_ne, cutoffs, has_reg,
                                  args.repeats, args.out)
    print("\n--- Temporal split (train on", train_years, ", test on later years) ---")
    temporal = run_temporal(enroll, subs, asm_ne, cutoffs, has_reg, train_years, args.out)
    if len(temporal):
        print(temporal[temporal.model == "Random Forest"][
            ["cutoff", "feature_set", "n_test", "auc", "auc_ci_low", "auc_ci_high", "f1"]
        ].to_string(index=False, float_format=lambda v: f"{v:.4f}"))

    path, tiers, cal = run_pooled_and_export(enroll, subs, asm_ne, cutoffs, has_reg,
                                             args.repeats, args.tier_low, args.tier_high,
                                             args.out)
    print("\n--- Tier validity (observed at-risk rate inside each predicted tier) ---")
    print(tiers.to_string(index=False))
    print(cal.to_string(index=False))
    lat = benchmark_latency(path, args.out)
    print("\nLatency:", lat)

    make_figure(summary, args.out)
    latex_table(summary, args.out, "core3")
    latex_table(summary, args.out, "extended")
    print(f"\nAll outputs written to {args.out}/")


if __name__ == "__main__":
    main()