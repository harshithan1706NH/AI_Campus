"""Reproducible evaluation, ablation, and retraining for the Smart Campus ML classifiers.

Uses the exact CLIP feature pipeline expected by ml_service_v2/app.py:
    combined = torch.cat((outputs.image_embeds, outputs.text_embeds), dim=1)  # 1024-D

Steps:
1. Extract & cache CLIP embeddings for all rows in dataset_splits.csv (cached to clip_embeddings.npz).
2. Tune LogisticRegression hyperparameters (C, class_weight) on the validation split only.
3. Evaluate the selected models on the held-out test split (accuracy, macro/weighted F1,
   per-class precision/recall/F1, confusion matrices).
4. Run 5-fold stratified cross-validation across all 209 samples for a low-variance estimate.
5. Run image-only vs text-only vs image+text ablation on the held-out test split.
6. Back up existing deployed .pkl artifacts from ml_service_v2/ into a timestamped folder
   under ml_service_v2/training/old_models_backup/, retrain the final models on the full
   dataset, and save candidate .pkl files to ml_service_v2/training/trained_models/ so
   existing deployed models in ml_service_v2/ are never accidentally overwritten.
7. Save human-readable evaluation_report.md and machine-readable evaluation_metrics.json.
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import torch
from PIL import Image
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.preprocessing import LabelEncoder
from transformers import CLIPModel, CLIPProcessor

BASE_DIR = Path(__file__).resolve().parent
MODEL_DIR = BASE_DIR.parent
IMG_DIR = BASE_DIR / "images"
SPLITS_CSV = BASE_DIR / "dataset_splits.csv"
CACHE_PATH = BASE_DIR / "clip_embeddings.npz"
BACKUP_DIR = BASE_DIR / "old_models_backup"
OUTPUT_DIR = BASE_DIR / "trained_models"
REPORT_MD = BASE_DIR / "evaluation_report.md"
METRICS_JSON = BASE_DIR / "evaluation_metrics.json"
MODEL_NAME = "openai/clip-vit-base-patch32"
MODEL_FILES = (
    "category_model.pkl",
    "severity_model.pkl",
    "category_encoder.pkl",
    "severity_encoder.pkl",
)


def extract_or_load_embeddings(df: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    images = df["image"].tolist()
    texts = df["text"].tolist()

    if CACHE_PATH.exists():
        cached = np.load(CACHE_PATH, allow_pickle=True)
        cached_imgs = cached["images"].tolist()
        cached_txts = cached["texts"].tolist()
        if cached_imgs == images and cached_txts == texts:
            print(f"Loaded cached CLIP embeddings from {CACHE_PATH.name} ({cached['img_emb'].shape[0]} samples)")
            return cached["img_emb"], cached["txt_emb"]
        print("Cache mismatch with dataset_splits.csv — recomputing embeddings...")

    print(f"Loading CLIP model: {MODEL_NAME} ...")
    model = CLIPModel.from_pretrained(MODEL_NAME)
    processor = CLIPProcessor.from_pretrained(MODEL_NAME)
    model.eval()

    img_embs = []
    txt_embs = []

    for i, (img_name, txt) in enumerate(zip(images, texts), start=1):
        img = Image.open(IMG_DIR / img_name).convert("RGB")
        inputs = processor(text=[txt], images=img, return_tensors="pt", padding=True, truncation=True)
        with torch.inference_mode():
            outputs = model(**inputs)
        img_embs.append(outputs.image_embeds.squeeze(0).cpu().numpy())
        txt_embs.append(outputs.text_embeds.squeeze(0).cpu().numpy())
        if i % 25 == 0 or i == len(images):
            print(f"  Encoded {i}/{len(images)}")

    img_emb = np.vstack(img_embs).astype(np.float32)
    txt_emb = np.vstack(txt_embs).astype(np.float32)
    np.savez_compressed(
        CACHE_PATH,
        images=np.array(images, dtype=object),
        texts=np.array(texts, dtype=object),
        img_emb=img_emb,
        txt_emb=txt_emb,
    )
    print(f"Saved embedding cache to {CACHE_PATH.name}")
    return img_emb, txt_emb


def tune_logreg(X_train, y_train, X_val, y_val, label_name: str):
    best_score = -1.0
    best_params = None
    grid_results = []
    for C in (0.1, 0.5, 1.0, 2.0, 5.0, 10.0):
        for cw in (None, "balanced"):
            clf = LogisticRegression(C=C, class_weight=cw, max_iter=5000, random_state=42)
            clf.fit(X_train, y_train)
            pred = clf.predict(X_val)
            acc = accuracy_score(y_val, pred)
            mf1 = f1_score(y_val, pred, average="macro", zero_division=0)
            grid_results.append({"C": C, "class_weight": str(cw), "val_acc": round(float(acc), 4), "val_macro_f1": round(float(mf1), 4)})
            # Prefer macro F1 (tie-break by accuracy, then simpler C=1.0)
            if mf1 > best_score or (abs(mf1 - best_score) < 1e-9 and acc > best_params["val_acc"]):
                best_score = mf1
                best_params = {"C": C, "class_weight": cw, "val_acc": float(acc), "val_macro_f1": float(mf1)}
    print(f"[{label_name}] Best val params: C={best_params['C']}, class_weight={best_params['class_weight']} "
          f"(val_acc={best_params['val_acc']:.4f}, val_macro_f1={best_params['val_macro_f1']:.4f})")
    return best_params, grid_results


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
        lines.append(f"| {cls} | {d['precision']:.3f} | {d['recall']:.3f} | {d['f1-score']:.3f} | {int(d['support'])} |")
    for avg_key, label in (("macro avg", "Macro Avg"), ("weighted avg", "Weighted Avg")):
        d = report_dict[avg_key]
        lines.append(f"| **{label}** | **{d['precision']:.3f}** | **{d['recall']:.3f}** | **{d['f1-score']:.3f}** | **{int(d['support'])}** |")
    return "\n".join(lines)


def evaluate_task(
    task_name: str,
    X_all: np.ndarray,
    img_all: np.ndarray,
    txt_all: np.ndarray,
    y_raw: list[str],
    train_idx: np.ndarray,
    val_idx: np.ndarray,
    test_idx: np.ndarray,
):
    enc = LabelEncoder()
    y = enc.fit_transform(y_raw)
    classes = list(enc.classes_)

    X_train, y_train = X_all[train_idx], y[train_idx]
    X_val, y_val = X_all[val_idx], y[val_idx]
    X_test, y_test = X_all[test_idx], y[test_idx]

    best_params, grid = tune_logreg(X_train, y_train, X_val, y_val, task_name)

    # Also evaluate default baseline (C=1.0, class_weight=None) on val+test for comparison
    X_tv = np.vstack([X_train, X_val])
    y_tv = np.concatenate([y_train, y_val])

    def eval_config(C, cw, X_fit, y_fit, X_eval, y_eval):
        clf = LogisticRegression(C=C, class_weight=cw, max_iter=5000, random_state=42)
        clf.fit(X_fit, y_fit)
        pred = clf.predict(X_eval)
        return pred, clf

    # Held-out test evaluation (trained on train+val, NEVER touching test!)
    pred_test, _ = eval_config(best_params["C"], best_params["class_weight"], X_tv, y_tv, X_test, y_test)
    test_acc = accuracy_score(y_test, pred_test)
    test_mf1 = f1_score(y_test, pred_test, average="macro", zero_division=0)
    test_wf1 = f1_score(y_test, pred_test, average="weighted", zero_division=0)
    test_rep = classification_report(y_test, pred_test, target_names=classes, output_dict=True, zero_division=0)
    test_cm = confusion_matrix(y_test, pred_test)

    # Modality ablation on held-out test set using same hyperparameters
    pred_img, _ = eval_config(
        best_params["C"], best_params["class_weight"],
        np.vstack([img_all[train_idx], img_all[val_idx]]), y_tv, img_all[test_idx], y_test,
    )
    pred_txt, _ = eval_config(
        best_params["C"], best_params["class_weight"],
        np.vstack([txt_all[train_idx], txt_all[val_idx]]), y_tv, txt_all[test_idx], y_test,
    )

    # 5-fold stratified CV on full 209 dataset
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    cv_clf = LogisticRegression(
        C=best_params["C"], class_weight=best_params["class_weight"], max_iter=5000, random_state=42
    )
    cv_pred = cross_val_predict(cv_clf, X_all, y, cv=skf)
    cv_acc = accuracy_score(y, cv_pred)
    cv_mf1 = f1_score(y, cv_pred, average="macro", zero_division=0)
    cv_wf1 = f1_score(y, cv_pred, average="weighted", zero_division=0)
    cv_rep = classification_report(y, cv_pred, target_names=classes, output_dict=True, zero_division=0)
    cv_cm = confusion_matrix(y, cv_pred)

    # Default baseline comparison (C=1.0, class_weight=None) on 5-fold CV
    base_pred = cross_val_predict(LogisticRegression(C=1.0, max_iter=5000, random_state=42), X_all, y, cv=skf)
    base_cv_acc = accuracy_score(y, base_pred)
    base_cv_mf1 = f1_score(y, base_pred, average="macro", zero_division=0)

    # Fit final model on ALL samples as a candidate artifact (saved outside MODEL_DIR)
    final_clf = LogisticRegression(
        C=best_params["C"], class_weight=best_params["class_weight"], max_iter=5000, random_state=42
    )
    final_clf.fit(X_all, y)

    print(f"[{task_name}] Held-out test: acc={test_acc:.4f}, macro_f1={test_mf1:.4f}, weighted_f1={test_wf1:.4f}")
    print(f"[{task_name}] 5-fold CV (tuned): acc={cv_acc:.4f}, macro_f1={cv_mf1:.4f}, weighted_f1={cv_wf1:.4f}")
    print(f"[{task_name}] 5-fold CV (default C=1, None): acc={base_cv_acc:.4f}, macro_f1={base_cv_mf1:.4f}")
    print(f"[{task_name}] Test ablation — img_only acc={accuracy_score(y_test, pred_img):.4f} "
          f"| txt_only acc={accuracy_score(y_test, pred_txt):.4f} | combined acc={test_acc:.4f}")

    return final_clf, enc, {
        "classes": classes,
        "best_params": best_params,
        "grid_results": grid,
        "test": {
            "accuracy": round(float(test_acc), 4),
            "macro_f1": round(float(test_mf1), 4),
            "weighted_f1": round(float(test_wf1), 4),
            "report": test_rep,
            "confusion_matrix": test_cm.tolist(),
        },
        "ablation_test": {
            "image_only_accuracy": round(float(accuracy_score(y_test, pred_img)), 4),
            "image_only_macro_f1": round(float(f1_score(y_test, pred_img, average="macro", zero_division=0)), 4),
            "text_only_accuracy": round(float(accuracy_score(y_test, pred_txt)), 4),
            "text_only_macro_f1": round(float(f1_score(y_test, pred_txt, average="macro", zero_division=0)), 4),
            "combined_accuracy": round(float(test_acc), 4),
            "combined_macro_f1": round(float(test_mf1), 4),
        },
        "cv5_tuned": {
            "accuracy": round(float(cv_acc), 4),
            "macro_f1": round(float(cv_mf1), 4),
            "weighted_f1": round(float(cv_wf1), 4),
            "report": cv_rep,
            "confusion_matrix": cv_cm.tolist(),
        },
        "cv5_default": {
            "accuracy": round(float(base_cv_acc), 4),
            "macro_f1": round(float(base_cv_mf1), 4),
        },
    }


def main() -> None:
    df = pd.read_csv(SPLITS_CSV)
    img_emb, txt_emb = extract_or_load_embeddings(df)
    X_all = np.concatenate([img_emb, txt_emb], axis=1)
    print(f"Combined feature matrix shape: {X_all.shape}")

    train_idx = np.where(df["split"].values == "train")[0]
    val_idx = np.where(df["split"].values == "val")[0]
    test_idx = np.where(df["split"].values == "test")[0]
    print(f"Split sizes — train={len(train_idx)}, val={len(val_idx)}, test={len(test_idx)}")

    cat_clf, cat_enc, cat_metrics = evaluate_task(
        "Category", X_all, img_emb, txt_emb, df["category"].tolist(), train_idx, val_idx, test_idx
    )
    sev_clf, sev_enc, sev_metrics = evaluate_task(
        "Severity", X_all, img_emb, txt_emb, df["severity"].tolist(), train_idx, val_idx, test_idx
    )

    # Back up existing deployed .pkl files from ml_service_v2/ into a timestamped folder
    run_timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_backup_dir = BACKUP_DIR / run_timestamp
    for fname in MODEL_FILES:
        src = MODEL_DIR / fname
        if src.exists():
            run_backup_dir.mkdir(parents=True, exist_ok=True)
            dst = run_backup_dir / fname
            shutil.copy2(src, dst)
            print(f"Backed up deployed {fname} -> {run_backup_dir.relative_to(BASE_DIR)}/{fname}")

    # Save newly trained candidate artifacts separately so deployed models are never overwritten
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    if OUTPUT_DIR.resolve() == MODEL_DIR.resolve():
        raise RuntimeError("Refusing to write training outputs directly into deployed MODEL_DIR.")

    joblib.dump(cat_clf, OUTPUT_DIR / "category_model.pkl")
    joblib.dump(sev_clf, OUTPUT_DIR / "severity_model.pkl")
    joblib.dump(cat_enc, OUTPUT_DIR / "category_encoder.pkl")
    joblib.dump(sev_enc, OUTPUT_DIR / "severity_encoder.pkl")
    print(
        f"Saved candidate models and encoders to {OUTPUT_DIR} "
        "(deployed models in ml_service_v2/ were NOT overwritten)."
    )

    # Write JSON metrics
    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "clip_model": MODEL_NAME,
        "dataset_size": int(len(df)),
        "feature_dim": int(X_all.shape[1]),
        "splits": {"train": int(len(train_idx)), "val": int(len(val_idx)), "test": int(len(test_idx))},
        "category": cat_metrics,
        "severity": sev_metrics,
    }
    METRICS_JSON.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    # Write Markdown report
    def section_md(title: str, m: dict) -> str:
        bp = m["best_params"]
        t = m["test"]
        cv = m["cv5_tuned"]
        cvd = m["cv5_default"]
        ab = m["ablation_test"]
        return f"""## {title} Classifier

- **Selected Hyperparameters (tuned on validation split):** `C={bp['C']}`, `class_weight={bp['class_weight']}` (val acc `{bp['val_acc']:.3f}`, val macro F1 `{bp['val_macro_f1']:.3f}`)
- **5-Fold Stratified CV (default `C=1.0, class_weight=None`):** accuracy `{cvd['accuracy']:.3f}`, macro F1 `{cvd['macro_f1']:.3f}`
- **5-Fold Stratified CV (tuned):** accuracy **`{cv['accuracy']:.3f}`**, macro F1 **`{cv['macro_f1']:.3f}`**, weighted F1 `{cv['weighted_f1']:.3f}`
- **Held-out Test Set (`n={len(test_idx)}`):** accuracy **`{t['accuracy']:.3f}`**, macro F1 **`{t['macro_f1']:.3f}`**, weighted F1 `{t['weighted_f1']:.3f}`

### Modality Ablation (Held-out Test Set)
| Features | Test Accuracy | Test Macro F1 |
| :--- | ---: | ---: |
| Image-only (512-D) | {ab['image_only_accuracy']:.3f} | {ab['image_only_macro_f1']:.3f} |
| Text-only (512-D) | {ab['text_only_accuracy']:.3f} | {ab['text_only_macro_f1']:.3f} |
| **Image + Text (1024-D)** | **{ab['combined_accuracy']:.3f}** | **{ab['combined_macro_f1']:.3f}** |

### Held-out Test Set — Per-Class Report
{format_report_md(t['report'], m['classes'])}

### Held-out Test Set — Confusion Matrix
{format_cm_md(np.array(t['confusion_matrix']), m['classes'])}

### 5-Fold Stratified CV — Per-Class Report (`n={len(df)}`)
{format_report_md(cv['report'], m['classes'])}

### 5-Fold Stratified CV — Confusion Matrix (`n={len(df)}`)
{format_cm_md(np.array(cv['confusion_matrix']), m['classes'])}
"""

    md = f"""# Smart Campus Issue ML — Evaluation Report

Generated on: `{payload['generated_at_utc']}`
Feature extractor: `{MODEL_NAME}` (frozen, concatenated 512-D image + 512-D text = `1024-D`)
Dataset: `ml_service_v2/training/dataset_splits.csv` (`{len(df)}` verified real photos; `{len(train_idx)}` train / `{len(val_idx)}` val / `{len(test_idx)}` test)

> **Deployment note:** Existing deployed `.pkl` models in `ml_service_v2/` were backed up to `ml_service_v2/training/old_models_backup/{run_timestamp}/` (when present). Candidate models were saved to `ml_service_v2/training/trained_models/`. **Deployed models in `ml_service_v2/` have NOT been overwritten.**

---

{section_md("Category", cat_metrics)}

---

{section_md("Severity", sev_metrics)}
"""
    REPORT_MD.write_text(md, encoding="utf-8")
    print(f"Wrote {REPORT_MD.name} and {METRICS_JSON.name}")


if __name__ == "__main__":
    main()
