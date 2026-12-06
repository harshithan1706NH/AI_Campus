
import logging
import threading
from pathlib import Path
from io import BytesIO

import requests
import torch
import joblib

from PIL import Image, UnidentifiedImageError
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from transformers import CLIPProcessor, CLIPModel


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

logging.basicConfig(level=logging.INFO)

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent

CLIP_MODEL_NAME = "openai/clip-vit-base-patch32"

# Force CPU execution
DEVICE = torch.device("cpu")
torch.set_num_threads(2)


# --------------------------------------------------
# GLOBAL MODEL VARIABLES
# --------------------------------------------------

clip_model = None
processor = None

category_model = None
severity_model = None

category_encoder = None
severity_encoder = None

models_ready = False
model_loading_error = None

model_lock = threading.Lock()


# --------------------------------------------------
# MODEL LOADING
# --------------------------------------------------

def load_models():

    global clip_model
    global processor

    global category_model
    global severity_model

    global category_encoder
    global severity_encoder

    global models_ready
    global model_loading_error

    with model_lock:

        if models_ready:
            return

        try:

            logger.info("Starting ML model initialization...")

            logger.info("Loading CLIP model...")

            clip_model = CLIPModel.from_pretrained(
                CLIP_MODEL_NAME
            ).to(DEVICE)

            clip_model.eval()

            logger.info("Loading CLIP processor...")

            processor = CLIPProcessor.from_pretrained(
                CLIP_MODEL_NAME
            )

            logger.info("Loading category model...")

            category_model = joblib.load(
                BASE_DIR / "category_model.pkl"
            )

            logger.info("Loading severity model...")

            severity_model = joblib.load(
                BASE_DIR / "severity_model.pkl"
            )

            logger.info("Loading category encoder...")

            category_encoder = joblib.load(
                BASE_DIR / "category_encoder.pkl"
            )

            logger.info("Loading severity encoder...")

            severity_encoder = joblib.load(
                BASE_DIR / "severity_encoder.pkl"
            )

            models_ready = True
            model_loading_error = None

            logger.info("All ML models loaded successfully!")

        except Exception as e:

            model_loading_error = str(e)

            logger.exception(
                "ML model initialization failed"
            )

            raise


# --------------------------------------------------
# FASTAPI APPLICATION
# --------------------------------------------------

app = FastAPI(
    title="AI Campus ML Classification Service",
    version="1.0"
)


# --------------------------------------------------
# STARTUP
# --------------------------------------------------

@app.on_event("startup")
def startup_event():

    logger.info("FastAPI application started.")

    # Load models in the background.
    # This allows the server to start without
    # waiting for CLIP initialization.

    thread = threading.Thread(
        target=load_models,
        daemon=True
    )

    thread.start()


# --------------------------------------------------
# REQUEST MODEL
# --------------------------------------------------

class IssueRequest(BaseModel):

    imageUrl: str
    description: str


# --------------------------------------------------
# HEALTH CHECK
# --------------------------------------------------

@app.get("/")
def home():

    return {
        "message": "ML Service Running",
        "models_ready": models_ready
    }


@app.get("/health")
def health():

    return {
        "status": "healthy",
        "models_ready": models_ready,
        "loading_error": model_loading_error
    }


# --------------------------------------------------
# PREDICTION ENDPOINT
# --------------------------------------------------

@app.post("/predict")
def predict(data: IssueRequest):

    # Ensure models are loaded before prediction.
    # If background loading is still running,
    # this waits for it to finish.

    try:

        if not models_ready:
            load_models()

    except Exception as e:

        raise HTTPException(
            status_code=503,
            detail=f"ML models unavailable: {str(e)}"
        )

    # ----------------------------------------------
    # DOWNLOAD IMAGE
    # ----------------------------------------------

    try:

        response = requests.get(
            data.imageUrl,
            timeout=30
        )

        response.raise_for_status()

        image = Image.open(
            BytesIO(response.content)
        ).convert("RGB")

    except UnidentifiedImageError:

        raise HTTPException(
            status_code=400,
            detail="URL does not point to a valid image"
        )

    except requests.RequestException as e:

        raise HTTPException(
            status_code=400,
            detail=f"Image download failed: {str(e)}"
        )

    except Exception as e:

        raise HTTPException(
            status_code=400,
            detail=f"Image processing failed: {str(e)}"
        )

    # ----------------------------------------------
    # GENERATE CLIP EMBEDDINGS
    # ----------------------------------------------

    try:

        inputs = processor(
            text=[data.description],
            images=image,
            return_tensors="pt",
            padding=True
        )

        inputs = {
            key: value.to(DEVICE)
            for key, value in inputs.items()
        }

        with torch.inference_mode():

            outputs = clip_model(**inputs)

        image_emb = outputs.image_embeds
        text_emb = outputs.text_embeds

        # 512 image dimensions + 512 text dimensions
        # Total feature vector = 1024 dimensions

        vector = torch.cat(
            (image_emb, text_emb),
            dim=1
        )

        vector = vector.cpu().numpy()

        # ------------------------------------------
        # LOGISTIC REGRESSION PREDICTIONS
        # ------------------------------------------

        cat_pred = category_model.predict(vector)

        sev_pred = severity_model.predict(vector)

        category = category_encoder.inverse_transform(
            cat_pred
        )[0]

        severity = severity_encoder.inverse_transform(
            sev_pred
        )[0]

        logger.info(
            "Prediction successful: category=%s, severity=%s",
            category,
            severity
        )

        return {
            "category": str(category),
            "severity": str(severity)
        }

    except Exception as e:

        logger.exception("Prediction failed")

        raise HTTPException(
            status_code=500,
            detail=f"Classification failed: {str(e)}"
        )
