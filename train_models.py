"""
Step 3 - Train, compare and explain 3 prediction models.

  1. no_show          : will this patient miss the appointment?
  2. readmission      : will this patient come back within 30 days of discharge?
  3. claim_rejection  : will the insurer reject this claim?

For each model:
  - time-based split: train on Jan 2024 - Jun 2025, test on Jul - Dec 2025
    (the model is judged on months it has never seen, like real life)
  - 2 models compared: Logistic Regression (simple baseline) vs LightGBM
  - metrics: ROC AUC, PR AUC, and the business one -> "top 20% capture"
    (if staff act on the 20% highest-risk cases, what share of the real
     problems do they catch?)
  - SHAP: which features push the risk up or down
  - the best model is saved to models/<name>.joblib for the AI agent and app

Run:  python train_models.py
"""
import json
import os
import sys
import warnings

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap
from lightgbm import LGBMClassifier
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ml.features import feature_columns, load  # noqa: E402

warnings.filterwarnings("ignore")
SPLIT_DATE = pd.Timestamp("2025-07-01")
MODELS_DIR, OUT_DIR = "models", "outputs/ml"
os.makedirs(MODELS_DIR, exist_ok=True)
os.makedirs(OUT_DIR, exist_ok=True)

NICE = {"no_show": "No-show", "readmission": "30-day readmission", "claim_rejection": "Claim rejection"}
ACTION = {
    "no_show": "front desk calls the 20% riskiest appointments the day before",
    "readmission": "care team gives the 20% riskiest discharges a follow-up call/visit",
    "claim_rejection": "billing team double-checks the 20% riskiest claims before sending",
}


def top_k_capture(y_true, score, k=0.20):
    """Share of all positives found in the top k% of scores."""
    n = int(len(score) * k)
    idx = np.argsort(-score)[:n]
    return y_true[idx].sum() / y_true.sum()


def make_logreg(cats, nums):
    pre = ColumnTransformer([
        ("cat", OneHotEncoder(handle_unknown="ignore"), cats),
        ("num", StandardScaler(), nums),
    ])
    return Pipeline([("pre", pre), ("clf", LogisticRegression(max_iter=2000, C=1.0))])


def make_lgbm():
    return LGBMClassifier(n_estimators=400, learning_rate=0.05, num_leaves=31,
                          min_child_samples=50, subsample=0.8, subsample_freq=1,
                          colsample_bytree=0.8, random_state=42, verbose=-1)


def to_lgbm_frame(df, cats, nums, categories=None):
    X = df[cats + nums].copy()
    for c in cats:
        X[c] = pd.Categorical(X[c], categories=None if categories is None else categories[c])
    return X


def evaluate(y, p):
    return {
        "roc_auc": round(roc_auc_score(y, p), 4),
        "pr_auc": round(average_precision_score(y, p), 4),
        "brier": round(brier_score_loss(y, p), 4),
        "top20_capture": round(float(top_k_capture(y, p)), 4),
    }


def run(name):
    df = load(name)
    cats, nums = feature_columns(df, name)
    train, test = df[df.event_date < SPLIT_DATE], df[df.event_date >= SPLIT_DATE]
    y_tr, y_te = train.target.to_numpy(), test.target.to_numpy()
    print(f"\n=== {NICE[name]} === train {len(train):,} rows | test {len(test):,} rows | "
          f"base rate {y_te.mean():.1%}")

    # ---- model A: logistic regression (baseline)
    lr = make_logreg(cats, nums).fit(train[cats + nums], y_tr)
    p_lr = lr.predict_proba(test[cats + nums])[:, 1]

    # ---- model B: LightGBM (gradient-boosted trees)
    X_tr = to_lgbm_frame(train, cats, nums)
    categories = {c: X_tr[c].cat.categories for c in cats}
    X_te = to_lgbm_frame(test, cats, nums, categories)
    gbm = make_lgbm().fit(X_tr, y_tr)
    p_gbm = gbm.predict_proba(X_te)[:, 1]

    m_lr, m_gbm = evaluate(y_te, p_lr), evaluate(y_te, p_gbm)
    print(f"  Logistic Regression : {m_lr}")
    print(f"  LightGBM            : {m_gbm}")
    best = "lightgbm" if m_gbm["pr_auc"] >= m_lr["pr_auc"] else "logistic_regression"
    print(f"  -> best: {best}")

    # ---- SHAP explanation (always on LightGBM: tree SHAP is exact and fast)
    sample = X_te.sample(min(5000, len(X_te)), random_state=42)
    explainer = shap.TreeExplainer(gbm)
    sv = explainer.shap_values(sample)
    sv = sv[1] if isinstance(sv, list) else sv
    importance = (pd.Series(np.abs(sv).mean(0), index=sample.columns)
                  .sort_values(ascending=False))
    plt.figure()
    shap.summary_plot(sv, sample, max_display=12, show=False, plot_size=(8, 5.5))
    plt.title(f"{NICE[name]}: what drives the risk (SHAP)", fontsize=11)
    plt.tight_layout()
    plt.savefig(f"{OUT_DIR}/shap_{name}.png", dpi=130)
    plt.close("all")

    # ---- risk-group table: how much more likely are the top 20%?
    p_best = p_gbm if best == "lightgbm" else p_lr
    q = pd.qcut(pd.Series(p_best).rank(method="first"), 5, labels=["Lowest 20%", "2", "3", "4", "Highest 20%"])
    deciles = (pd.DataFrame({"group": q, "y": y_te}).groupby("group", observed=True)["y"]
               .agg(["count", "mean"]).rename(columns={"mean": "actual_rate"}))

    # ---- save the bundle the AI agent / app will load later
    bundle = {
        "name": name, "model": gbm if best == "lightgbm" else lr, "kind": best,
        "lightgbm": gbm, "categorical": cats, "numeric": nums, "categories": categories,
        "split_date": str(SPLIT_DATE.date()), "metrics": {"logistic_regression": m_lr, "lightgbm": m_gbm},
    }
    joblib.dump(bundle, f"{MODELS_DIR}/{name}.joblib", compress=3)

    return {
        "name": name, "train_rows": len(train), "test_rows": len(test),
        "base_rate": round(float(y_te.mean()), 4), "best": best,
        "best_metrics": m_gbm if best == "lightgbm" else m_lr,
        "logistic_regression": m_lr, "lightgbm": m_gbm,
        "top_features": importance.head(6).round(4).to_dict(),
        "risk_groups": deciles.round(4).reset_index().to_dict("records"),
    }


def write_report(results):
    lines = ["# Step 3 - Machine learning results", "",
             f"Train: Jan 2024 - Jun 2025 | Test: Jul - Dec 2025 (months the model never saw).", "",
             "| Model | Test rows | Base rate | LogReg PR AUC | LightGBM PR AUC | Winner | Winner ROC AUC | Top-20% capture |",
             "|---|---|---|---|---|---|---|---|"]
    for r in results:
        g = r["best_metrics"]
        win = "LightGBM" if r["best"] == "lightgbm" else "Logistic Regression"
        lines.append(f"| {NICE[r['name']]} | {r['test_rows']:,} | {r['base_rate']:.1%} | "
                     f"{r['logistic_regression']['pr_auc']:.3f} | {r['lightgbm']['pr_auc']:.3f} | {win} | "
                     f"{g['roc_auc']:.3f} | {g['top20_capture']:.0%} |")
    lines += ["", "**PR AUC** = how well the model ranks risky cases above safe ones when the problem is rare "
              "(a random guess scores the base rate). **Top-20% capture** = share of all real cases found if "
              "staff act only on the 20% highest-risk ones (random = 20%).", ""]
    for r in results:
        g = r["best_metrics"]
        top, low = r["risk_groups"][-1]["actual_rate"], r["risk_groups"][0]["actual_rate"]
        feats = ", ".join(f"`{k}`" for k in list(r["top_features"])[:5])
        lines += [f"## {NICE[r['name']]}",
                  f"- If the {ACTION[r['name']]}, they reach **{g['top20_capture']:.0%}** of all "
                  f"{NICE[r['name']].lower()}s (vs 20% by picking at random).",
                  f"- Highest-risk group: **{top:.1%}** actual rate vs **{low:.1%}** in the lowest group "
                  f"({top / max(low, 1e-9):.1f}x).",
                  f"- Winner: **{'LightGBM' if r['best'] == 'lightgbm' else 'Logistic Regression'}**"
                  + (" (the simple model was as good or better - fewer rows, mostly straight-line effects)."
                     if r["best"] != "lightgbm" else "."),
                  f"- Biggest drivers (SHAP, from LightGBM): {feats}.",
                  f"- Chart: `outputs/ml/shap_{r['name']}.png`", ""]
    open(f"{OUT_DIR}/model_report.md", "w", encoding="utf-8").write("\n".join(lines))


if __name__ == "__main__":
    results = [run(n) for n in ["no_show", "readmission", "claim_rejection"]]
    pd.DataFrame([{"model": r["name"], "algorithm": a, **r[a]} for r in results
                  for a in ["logistic_regression", "lightgbm"]]).to_csv(f"{OUT_DIR}/metrics.csv", index=False)
    json.dump(results, open(f"{OUT_DIR}/results.json", "w"), indent=2, default=str)
    write_report(results)
    print("\nSaved: models/*.joblib, outputs/ml/metrics.csv, outputs/ml/model_report.md, outputs/ml/shap_*.png")
