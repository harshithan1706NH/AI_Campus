# Smart Campus Issue ML — Final Evaluation Report

Generated on: `2026-12-26T07:00:26.762285+00:00`
Feature extractor: `openai/clip-vit-base-patch32` (frozen, concatenated 512-D image + 512-D text = `1024-D`)
Dataset: `ml_service/dataset_splits.csv` (`209` visually verified real photos)

> **Deployment note:** Previous models are safely backed up in `ml_service/old_models_backup/`. Updated sklearn `Pipeline` models are saved in `ml_service/` and drop-in compatible with `ml_service_v2/app.py` (`model.predict(raw_1024_vector)`). **`ml_service_v2/` has NOT been overwritten yet.**
>
> **Methodological note:** Preprocessing and `C` were selected using 5-fold stratified CV on the `209`-sample dataset (since the `32`-sample validation split had high variance). Treat the 5-fold CV score as slightly optimistic by ~1–2% until evaluated on fresh campus submissions.

---

## Category Classifier

- **Selected Pipeline:** `StandardScaler -> LogisticRegression(C=0.1, class_weight=None)`
- **Default Baseline (raw `C=1.0, None`) 5-Fold CV:** accuracy `0.852`, macro F1 `0.853`
- **Selected Pipeline 5-Fold Stratified CV (`n=209`):** accuracy **`0.895`**, macro F1 **`0.896`**, weighted F1 `0.895`
- **Held-out Test Split (`n=33`):** accuracy **`0.758`**, macro F1 **`0.758`**, weighted F1 `0.756`

### Modality Ablation (5-Fold Stratified CV)
| Features | CV Accuracy | CV Macro F1 |
| :--- | ---: | ---: |
| Image-only (512-D) | 0.718 | 0.727 |
| Text-only (512-D) | 0.895 | 0.894 |
| **Image + Text (1024-D)** | **0.895** | **0.896** |

### 5-Fold Stratified CV — Per-Class Report (`n=209`)
| Class | Precision | Recall | F1-Score | Support |
| :--- | ---: | ---: | ---: | ---: |
| Cleanliness | 0.909 | 0.909 | 0.909 | 33 |
| Electrical | 0.926 | 0.926 | 0.926 | 27 |
| Furniture & Equipment | 0.875 | 0.808 | 0.840 | 26 |
| Infrastructure | 0.824 | 0.875 | 0.848 | 32 |
| Network | 1.000 | 0.964 | 0.982 | 28 |
| Safety & Security | 0.812 | 0.812 | 0.812 | 32 |
| Water & Plumbing | 0.938 | 0.968 | 0.952 | 31 |
| **Macro Avg** | **0.898** | **0.895** | **0.896** | **209** |
| **Weighted Avg** | **0.896** | **0.895** | **0.895** | **209** |

### 5-Fold Stratified CV — Confusion Matrix (`n=209`)
| Actual \\ Pred | Cleanliness | Electrical | Furniture & Equipment | Infrastructure | Network | Safety & Security | Water & Plumbing |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Cleanliness** | 30 | 0 | 1 | 0 | 0 | 1 | 1 |
| **Electrical** | 0 | 25 | 0 | 1 | 0 | 0 | 1 |
| **Furniture & Equipment** | 3 | 0 | 21 | 1 | 0 | 1 | 0 |
| **Infrastructure** | 0 | 0 | 0 | 28 | 0 | 4 | 0 |
| **Network** | 0 | 1 | 0 | 0 | 27 | 0 | 0 |
| **Safety & Security** | 0 | 1 | 2 | 3 | 0 | 26 | 0 |
| **Water & Plumbing** | 0 | 0 | 0 | 1 | 0 | 0 | 30 |

### Held-out Test Split — Per-Class Report (`n=33`)
| Class | Precision | Recall | F1-Score | Support |
| :--- | ---: | ---: | ---: | ---: |
| Cleanliness | 1.000 | 0.600 | 0.750 | 5 |
| Electrical | 0.750 | 0.750 | 0.750 | 4 |
| Furniture & Equipment | 0.714 | 1.000 | 0.833 | 5 |
| Infrastructure | 1.000 | 0.600 | 0.750 | 5 |
| Network | 1.000 | 0.750 | 0.857 | 4 |
| Safety & Security | 0.600 | 0.600 | 0.600 | 5 |
| Water & Plumbing | 0.625 | 1.000 | 0.769 | 5 |
| **Macro Avg** | **0.813** | **0.757** | **0.759** | **33** |
| **Weighted Avg** | **0.809** | **0.758** | **0.756** | **33** |

### Held-out Test Split — Confusion Matrix (`n=33`)
| Actual \\ Pred | Cleanliness | Electrical | Furniture & Equipment | Infrastructure | Network | Safety & Security | Water & Plumbing |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Cleanliness** | 3 | 0 | 1 | 0 | 0 | 0 | 1 |
| **Electrical** | 0 | 3 | 0 | 0 | 0 | 0 | 1 |
| **Furniture & Equipment** | 0 | 0 | 5 | 0 | 0 | 0 | 0 |
| **Infrastructure** | 0 | 0 | 0 | 3 | 0 | 2 | 0 |
| **Network** | 0 | 1 | 0 | 0 | 3 | 0 | 0 |
| **Safety & Security** | 0 | 0 | 1 | 0 | 0 | 3 | 1 |
| **Water & Plumbing** | 0 | 0 | 0 | 0 | 0 | 0 | 5 |


---

## Severity Classifier

- **Selected Pipeline:** `Normalizer('l2') -> LogisticRegression(C=5.0, class_weight=None)`
- **Default Baseline (raw `C=1.0, None`) 5-Fold CV:** accuracy `0.541`, macro F1 `0.499`
- **Selected Pipeline 5-Fold Stratified CV (`n=209`):** accuracy **`0.541`**, macro F1 **`0.520`**, weighted F1 `0.533`
- **Held-out Test Split (`n=33`):** accuracy **`0.455`**, macro F1 **`0.448`**, weighted F1 `0.454`

### Modality Ablation (5-Fold Stratified CV)
| Features | CV Accuracy | CV Macro F1 |
| :--- | ---: | ---: |
| Image-only (512-D) | 0.435 | 0.396 |
| Text-only (512-D) | 0.512 | 0.507 |
| **Image + Text (1024-D)** | **0.541** | **0.520** |

### 5-Fold Stratified CV — Per-Class Report (`n=209`)
| Class | Precision | Recall | F1-Score | Support |
| :--- | ---: | ---: | ---: | ---: |
| High | 0.610 | 0.653 | 0.631 | 72 |
| Low | 0.552 | 0.314 | 0.400 | 51 |
| Medium | 0.485 | 0.581 | 0.529 | 86 |
| **Macro Avg** | **0.549** | **0.516** | **0.520** | **209** |
| **Weighted Avg** | **0.545** | **0.541** | **0.533** | **209** |

### 5-Fold Stratified CV — Confusion Matrix (`n=209`)
| Actual \\ Pred | High | Low | Medium |
| :--- | :---: | :---: | :---: |
| **High** | 47 | 3 | 22 |
| **Low** | 4 | 16 | 31 |
| **Medium** | 26 | 10 | 50 |

### Held-out Test Split — Per-Class Report (`n=33`)
| Class | Precision | Recall | F1-Score | Support |
| :--- | ---: | ---: | ---: | ---: |
| High | 0.500 | 0.455 | 0.476 | 11 |
| Low | 0.429 | 0.375 | 0.400 | 8 |
| Medium | 0.438 | 0.500 | 0.467 | 14 |
| **Macro Avg** | **0.455** | **0.443** | **0.448** | **33** |
| **Weighted Avg** | **0.456** | **0.455** | **0.454** | **33** |

### Held-out Test Split — Confusion Matrix (`n=33`)
| Actual \\ Pred | High | Low | Medium |
| :--- | :---: | :---: | :---: |
| **High** | 5 | 2 | 4 |
| **Low** | 0 | 3 | 5 |
| **Medium** | 5 | 2 | 7 |

