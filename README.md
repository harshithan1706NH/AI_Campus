# AI-Powered Smart Campus Issue Reporting System

A full-stack web application that lets university students submit campus issues with photographs, descriptions, and locations, while administrators track, prioritize, filter, and resolve reports. An image-and-text machine learning service classifies issue category and severity to support triage, and a student-facing chatbot guides users through the reporting workflow.

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| Frontend | React 19, Vite, Tailwind CSS, React Router, Axios, Recharts |
| Backend | Node.js, Express 5, JWT authentication, bcryptjs |
| Database | PostgreSQL (Supabase) |
| Image Storage | Cloudinary |
| ML Service | Python 3.12, Gradio 6.33, PyTorch, Hugging Face Transformers (`openai/clip-vit-base-patch32`), scikit-learn 1.9 (`LogisticRegression`), hosted on Hugging Face Spaces (`Harshi17/Campus_ML`) |
| Chatbot & Title Generation | Groq API |

## Features

### Student
- Account registration and login with JWT-based session authentication.
- Issue submission with mandatory photograph (Cloudinary upload, JPG/PNG/WebP up to 10 MB), description, and location.
- Non-blocking background AI classification for category and severity.
- View personal issue reports (`/my-issues`), filter by status, and inspect report details (`/my-issues/:id`).
- Read-only profile page (`/profile`).
- Campus Assistant chatbot (floating widget on student pages and `/chat` route) backed by `/api/chat`.

### Administrator
- Dashboard (`/dashboard`) with summary counts (Total, Pending, In Progress, Solved, Unread) and status bar chart analytics.
- Search by title or location, filter by status and priority, and sort by newest or highest priority.
- Inspect full report details, attached photo, student information, and AI classification results.
- Atomically update report status (`Pending` → `In Progress` / `Solved`, `In Progress` → `Solved`) and priority (`Critical`, `High`, `Medium`, `Low`) with status history tracking.

### ML Classification
- **Categories (7):** `Cleanliness`, `Electrical`, `Furniture & Equipment`, `Infrastructure`, `Network`, `Safety & Security`, `Water & Plumbing`
- **Severities (3):** `Low`, `Medium`, `High`
- **Feature Pipeline:** Frozen `openai/clip-vit-base-patch32` extracts a 512-D image embedding and a 512-D text embedding, concatenated into a 1,024-D feature vector passed to two separate scikit-learn pipelines.

## Repository Structure

```text
AI_campus/
├── backend/                  # Express API, auth middleware, PostgreSQL & Cloudinary integration
│   ├── config/cloudinary.js
│   ├── middleware/auth.js
│   ├── routes/               # auth.js, issues.js, chat.js
│   ├── db.js
│   ├── server.js
│   └── .env.example
├── frontend/                 # React + Vite web client
│   ├── src/
│   │   ├── components/       # Navbar, ProtectedRoute, Logout
│   │   ├── config/api.js     # Shared VITE_API_URL configuration
│   │   └── pages/            # Home, Login, Register, ReportIssue, MyIssues, IssueDetails, AdminDashboard, Analytics, Chatbot, FloatingChatbot, Profile, Dashboard
│   └── .env.example
└── ml_service_v2/            # Deployed Hugging Face Space runtime + training workspace
    ├── app.py                # Gradio API server (/health, /gradio_api/call/predict)
    ├── requirements.txt
    ├── *.pkl                 # Deployed category/severity models & label encoders
    └── training/             # Curated dataset (209 verified photos), splits, rubric, metrics & scripts
```

## Setup Instructions

### Prerequisites
- Node.js and npm
- PostgreSQL database (e.g., Supabase)
- Cloudinary account (unsigned upload preset `ai_campus_uploads` for frontend uploads)
- Groq API key
- Python 3.12 (only needed for running the ML service locally or retraining)

### 1. Backend
```bash
cd backend
npm install
cp .env.example .env
```
Fill in the variables in `backend/.env`:
- `PORT` (optional, defaults to `5000`)
- `DATABASE_URL`
- `JWT_SECRET`
- `GROQ_API_KEY`
- `CLOUDINARY_CLOUD_NAME`
- `CLOUDINARY_API_KEY`
- `CLOUDINARY_API_SECRET`
- `HF_TOKEN` (optional — sent as a Bearer token to the Hugging Face Space to avoid anonymous ZeroGPU quota limits)

Start the server:
```bash
npm start
# or for development:
npm run dev
```
Health check: `GET http://localhost:5000/api/health`

### 2. Frontend
```bash
cd frontend
npm install
cp .env.example .env
```
Set `VITE_API_URL` in `frontend/.env` (defaults to `http://localhost:5000` if omitted; no trailing slash):
```env
VITE_API_URL=http://localhost:5000
```
Run the dev server or build for production:
```bash
npm run dev
npm run build
```

### 3. ML Service (`ml_service_v2/`)
The backend is configured to call the hosted Hugging Face Space at `https://harshi17-campus-ml.hf.space`.

To run the ML service locally:
```bash
cd ml_service_v2
pip install -r requirements.txt
python app.py
```

To run evaluation/training safely without overwriting deployed models in `ml_service_v2/`:
```bash
python ml_service_v2/training/evaluate_and_train.py
```
Candidate `.pkl` artifacts are written to `ml_service_v2/training/trained_models/`, and any existing deployed `.pkl` files in `ml_service_v2/` are backed up to a timestamped folder inside `ml_service_v2/training/old_models_backup/`.

## Dataset & ML Evaluation Results

Source: [`ml_service_v2/training/evaluation_report.md`](ml_service_v2/training/evaluation_report.md) and [`ml_service_v2/training/evaluation_metrics.json`](ml_service_v2/training/evaluation_metrics.json).

- **Dataset size:** 209 visually verified real photographs (52 retained/corrected from the initial 76 samples + 157 openly licensed Wikimedia Commons photographs).
- **Stratified splits (`dataset_splits.csv`):** 144 train / 32 val / 33 test.
- **Category distribution:** Cleanliness (33), Infrastructure (32), Safety & Security (32), Water & Plumbing (31), Network (28), Electrical (27), Furniture & Equipment (26).
- **Severity distribution:** Low (51), Medium (86), High (72).
- **Feature extractor:** Frozen `openai/clip-vit-base-patch32` (512-D image + 512-D text = 1,024-D).

| Classifier | Pipeline | Default Baseline 5-Fold CV | Selected 5-Fold CV (`n=209`) | Held-out Test (`n=33`) |
| :--- | :--- | :--- | :--- | :--- |
| **Category** (7 classes) | `StandardScaler -> LogisticRegression(C=0.1)` | Acc `0.852`, Macro F1 `0.853` | **Acc `0.895`, Macro F1 `0.896`**, Weighted F1 `0.895` | Acc `0.758`, Macro F1 `0.758`, Weighted F1 `0.756` |
| **Severity** (3 classes) | `Normalizer('l2') -> LogisticRegression(C=5.0)` | Acc `0.541`, Macro F1 `0.499` | **Acc `0.541`, Macro F1 `0.520`**, Weighted F1 `0.533` | Acc `0.455`, Macro F1 `0.448`, Weighted F1 `0.454` |

### Modality Ablation (5-Fold Stratified CV)

| Task | Image-only (512-D) | Text-only (512-D) | Image + Text (1,024-D) |
| :--- | ---: | ---: | ---: |
| **Category** (Accuracy / Macro F1) | `0.718` / `0.727` | `0.895` / `0.894` | `0.895` / `0.896` |
| **Severity** (Accuracy / Macro F1) | `0.435` / `0.396` | `0.512` / `0.507` | `0.541` / `0.520` |

### Known Limitations
- **Severity prediction** (`0.541` 5-fold CV accuracy, `0.455` held-out test) is limited by the small dataset and because operational urgency often depends on context not visible in a photograph; administrator priority override remains important.
- **Reopening solved issues** is currently disallowed in both the backend (`allowedTransitions.Solved = []` in `backend/routes/issues.js`) and `AdminDashboard.jsx`.
- **Legacy file:** `frontend/src/pages/Dashboard.jsx` is not routed in `App.jsx` and references an older unauthenticated endpoint shape (`/api/issues/student/:id`).
- **Evaluation note:** Hyperparameters and scaling were selected via 5-fold CV on the 209-sample dataset, so CV scores may be slightly optimistic until validated on fresh campus submissions.
