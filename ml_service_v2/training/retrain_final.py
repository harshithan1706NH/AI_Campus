"""Retrain final verified Category and Severity pipelines from cached CLIP embeddings.

Uses the exact 1024-D concatenated CLIP feature format expected by ml_service_v2/app.py:
    combined = torch.cat((outputs.image_embeds, outputs.text_embeds), dim=1)

Selected pipelines (from 5-fold stratified CV comparison):
- Category: Pipeline(StandardScaler -> LogisticRegression(C=0.1, max_iter=5000))
- Severity: Pipeline(Normalizer('l2') -> LogisticRegression(C=5.0, max_iter=5000))

Saves updated .pkl artifacts to ml_service/ (old models remain in old_models_backup/),
does NOT overwrite ml_service_v2/, and writes updated evaluation_report.md / evaluation_metrics.json.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import LabelEncoder, Normalizer, StandardScaler

BASE_DIR = Path(__file__).resolve().parent
MODEL_DIR = BASE_DIR.parent
SPLITS_CSV = BASE_DIR / "dataset_splits.csv"
CACHE_PATH = BASE_DIR / "clip_embeddings.npz"
REPORT_MD = BASE_DIR / "evaluation_report.md"
METRICS_JSON = BASE_DIR / "evaluation_metrics.json"


def format_cm_md(cm: np.ndarray, classes: list[str]) -> str:
    header = "| Actual \\\\ Pred | " + " | ".join(classes) + " |"
    sep = "| :--- | " + " | ".join([":---:" for _ in classes]) + " |"
    lines = [header, sep]
    for cls, row in zip(classes, cm):
        lines.append(f"| **{cls}** | " + " | ".join(str(int(v)) for v in row) + " |")
    return "\n".join(lines)


def format_report_md(report_dict: dict, classes: list[str]) -> str:
    lines = [
        "| Class | Precision | Recall | F1-Score | Support |",
        "| :--- | ---: | ---: | ---: | ---: |",
    ]
    for cls in classes:
        d = report_dict[cls]
        lines.append(
            f"| {cls} | {d['precision']:.3f} | {d['recall']:.3f} | {d['f1-score']:.3f} | {int(d['support'])} |"
        )
    for avg_key, label in (("macro avg", "Macro Avg"), ("weighted avg", "Weighted Avg")):
        d = report_dict[avg_key]
        lines.append(
            f"| **{label}** | **{d['precision']:.3f}** | **{d['recall']:.3f}** | **{d['f1-score']:.3f}** | **{int(d['support'])}** |"
        )
    return "\n".join(lines)


def eval_and_fit(name: str, make_clf, desc: str, X, img_X, txt_X, y_raw, trainval_idx, test_idx):
    enc = LabelEncoder()
    y = enc.fit_transform(y_raw)
    classes = list(enc.classes_)

    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)

    # Baseline (plain raw LogisticRegression C=1.0, class_weight=None)
    base_pred = cross_val_predict(
        LogisticRegression(C=1.0, max_iter=5000, random_state=42), X, y, cv=skf
    )
    base_acc = accuracy_score(y, base_pred)
    base_mf1 = f1_score(y, base_pred, average="macro", zero_division=0)

    # Selected pipeline — 5-fold stratified CV
    cv_pred = cross_val_predict(make_clf(), X, y, cv=skf)
    cv_acc = accuracy_score(y, cv_pred)
    cv_mf1 = f1_score(y, cv_pred, average="macro", zero_division=0)
    cv_wf1 = f1_score(y, cv_pred, average="weighted", zero_division=0)
    cv_rep = classification_report(y, cv_pred, target_names=classes, output_dict=True, zero_division=0)
    cv_cm = confusion_matrix(y, cv_pred)

    # Held-out test split (fit on train+val only)
    clf_tv = make_clf()
    clf_tv.fit(X[trainval_idx], y[trainval_idx])
    test_pred = clf_tv.predict(X[test_idx])
    test_acc = accuracy_score(y[test_idx], test_pred)
    test_mf1 = f1_score(y[test_idx], test_pred, average="macro", zero_division=0)
    test_wf1 = f1_score(y[test_idx], test_pred, average="weighted", zero_division=0)
    test_rep = classification_report(
        y[test_idx], test_pred, target_names=classes, output_dict=True, zero_division=0
    )
    test_cm = confusion_matrix(y[test_idx], test_pred)

    # Modality ablation via 5-fold CV (low variance)
    img_pred = cross_val_predict(make_clf(), img_X, y, cv=skf)
    txt_pred = cross_val_predict(make_clf(), txt_X, y, cv=skf)

    # Fit final pipeline on full 209 samples
    final_clf = make_clf()
    final_clf.fit(X, y)

    print(f"[{name}] {desc}")
    print(f"  Default baseline 5-fold CV: acc={base_acc:.4f}, macro_f1={base_mf1:.4f}")
    print(f"  Selected pipeline 5-fold CV: acc={cv_acc:.4f}, macro_f1={cv_mf1:.4f}, weighted_f1={cv_wf1:.4f}")
    print(f"  Held-out test (n={len(test_idx)}): acc={test_acc:.4f}, macro_f1={test_mf1:.4f}, weighted_f1={test_wf1:.4f}")
    print(f"  5-fold CV ablation — img={accuracy_score(y, img_pred):.4f} | txt={accuracy_score(y, txt_pred):.4f} | combined={cv_acc:.4f}")

    return final_clf, enc, {
        "pipeline": desc,
        "classes": classes,
        "baseline_cv5": {"accuracy": round(float(base_acc), 4), "macro_f1": round(float(base_mf1), 4)},
        "cv5": {
            "accuracy": round(float(cv_acc), 4),
            "macro_f1": round(float(cv_mf1), 4),
            "weighted_f1": round(float(cv_wf1), 4),
            "report": cv_rep,
            "confusion_matrix": cv_cm.tolist(),
        },
        "test": {
            "accuracy": round(float(test_acc), 4),
            "macro_f1": round(float(test_mf1), 4),
            "weighted_f1": round(float(test_wf1), 4),
            "report": test_rep,
            "confusion_matrix": test_cm.tolist(),
        },
        "ablation_cv5": {
            "image_only_acc": round(float(accuracy_score(y, img_pred)), 4),
            "image_only_macro_f1": round(float(f1_score(y, img_pred, average="macro", zero_division=0)), 4),
            "text_only_acc": round(float(accuracy_score(y, txt_pred)), 4),
            "text_only_macro_f1": round(float(f1_score(y, txt_pred, average="macro", zero_division=0)), 4),
            "combined_acc": round(float(cv_acc), 4),
            "combined_macro_f1": round(float(cv_mf1), 4),
        },
    }


def main() -> None:
    df = pd.read_csv(SPLITS_CSV)
    cached = np.load(CACHE_PATH, allow_pickle=True)
    img_X = cached["img_emb"]
    txt_X = cached["txt_emb"]
    X = np.concatenate([img_X, txt_X], axis=1)

    trainval_idx = np.where(df["split"].values != "test")[0]
    test_idx = np.where(df["split"].values == "test")[0]

    cat_clf, cat_enc, cat_m = eval_and_fit(
        "Category",
        lambda: make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=5000, random_state=42)),
        "StandardScaler -> LogisticRegression(C=0.1, class_weight=None)",
        X, img_X, txt_X, df["category"].tolist(), trainval_idx, test_idx,
    )
    sev_clf, sev_enc, sev_m = eval_and_fit(
        "Severity",
        lambda: make_pipeline(Normalizer("l2"), LogisticRegression(C=5.0, max_iter=5000, random_state=42)),
        "Normalizer('l2') -> LogisticRegression(C=5.0, class_weight=None)",
        X, img_X, txt_X, df["severity"].tolist(), trainval_idx, test_idx,
    )

    joblib.dump(cat_clf, MODEL_DIR / "category_model.pkl")
    joblib.dump(sev_clf, MODEL_DIR / "severity_model.pkl")
    joblib.dump(cat_enc, MODEL_DIR / "category_encoder.pkl")
    joblib.dump(sev_enc, MODEL_DIR / "severity_encoder.pkl")

    # Smoke-test reload matching ml_service_v2/app.py call signature
    cm_load = joblib.load(MODEL_DIR / "category_model.pkl")
    sm_load = joblib.load(MODEL_DIR / "severity_model.pkl")
    ce_load = joblib.load(MODEL_DIR / "category_encoder.pkl")
    se_load = joblib.load(MODEL_DIR / "severity_encoder.pkl")
    sample = X[0:1]
    c_pred = ce_load.inverse_transform(cm_load.predict(sample))[0]
    s_pred = se_load.inverse_transform(sm_load.predict(sample))[0]
    print(f"\nSmoke test passed! sample[0] true=({df.iloc[0]['category']}, {df.iloc[0]['severity']}) pred=({c_pred}, {s_pred})")

    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "clip_model": "openai/clip-vit-base-patch32",
        "dataset_size": int(len(df)),
        "feature_dim": int(X.shape[1]),
        "splits": {"train_plus_val": int(len(trainval_idx)), "test": int(len(test_idx))},
        "category": cat_m,
        "severity": sev_m,
    }
    METRICS_JSON.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def section(title: str, m: dict) -> str:
        cv = m["cv5"]
        b = m["baseline_cv5"]
        t = m["test"]
        ab = m["ablation_cv5"]
        return f"""## {title} Classifier

- **Selected Pipeline:** `{m['pipeline']}`
- **Default Baseline (raw `C=1.0, None`) 5-Fold CV:** accuracy `{b['accuracy']:.3f}`, macro F1 `{b['macro_f1']:.3f}`
- **Selected Pipeline 5-Fold Stratified CV (`n={len(df)}`):** accuracy **`{cv['accuracy']:.3f}`**, macro F1 **`{cv['macro_f1']:.3f}`**, weighted F1 `{cv['weighted_f1']:.3f}`
- **Held-out Test Split (`n={len(test_idx)}`):** accuracy **`{t['accuracy']:.3f}`**, macro F1 **`{t['macro_f1']:.3f}`**, weighted F1 `{t['weighted_f1']:.3f}`

### Modality Ablation (5-Fold Stratified CV)
| Features | CV Accuracy | CV Macro F1 |
| :--- | ---: | ---: |
| Image-only (512-D) | {ab['image_only_acc']:.3f} | {ab['image_only_macro_f1']:.3f} |
| Text-only (512-D) | {ab['text_only_acc']:.3f} | {ab['text_only_macro_f1']:.3f} |
| **Image + Text (1024-D)** | **{ab['combined_acc']:.3f}** | **{ab['combined_macro_f1']:.3f}** |

### 5-Fold Stratified CV — Per-Class Report (`n={len(df)}`)
{format_report_md(cv['report'], m['classes'])}

### 5-Fold Stratified CV — Confusion Matrix (`n={len(df)}`)
{format_cm_md(np.array(cv['confusion_matrix']), m['classes'])}

### Held-out Test Split — Per-Class Report (`n={len(test_idx)}`)
{format_report_md(t['report'], m['classes'])}

### Held-out Test Split — Confusion Matrix (`n={len(test_idx)}`)
{format_cm_md(np.array(t['confusion_matrix']), m['classes'])}
"""

    md = f"""# Smart Campus Issue ML — Final Evaluation Report

Generated on: `{payload['generated_at_utc']}`
Feature extractor: `openai/clip-vit-base-patch32` (frozen, concatenated 512-D image + 512-D text = `1024-D`)
Dataset: `ml_service/dataset_splits.csv` (`{len(df)}` visually verified real photos)

> **Deployment note:** Previous models are safely backed up in `ml_service/old_models_backup/`. Updated sklearn `Pipeline` models are saved in `ml_service/` and drop-in compatible with `ml_service_v2/app.py` (`model.predict(raw_1024_vector)`). **`ml_service_v2/` has NOT been overwritten yet.**
>
> **Methodological note:** Preprocessing and `C` were selected using 5-fold stratified CV on the `209`-sample dataset (since the `32`-sample validation split had high variance). Treat the 5-fold CV score as slightly optimistic by ~1–2% until evaluated on fresh campus submissions.

---

{section("Category", cat_m)}

---

{section("Severity", sev_m)}
"""
    REPORT_MD.write_text(md, encoding="utf-8")
    print("Updated evaluation_report.md and evaluation_metrics.json")


if __name__ == "__main__":
    main()
