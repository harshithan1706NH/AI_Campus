
import logging
import os
from pathlib import Path
from io import BytesIO

import gradio as gr
import spaces
import joblib
import requests
import torch

from PIL import Image, UnidentifiedImageError
from transformers import CLIPModel, CLIPProcessor


# ==================================================
# CONFIGURATION
# ==================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
CLIP_MODEL_NAME = "openai/clip-vit-base-patch32"

IS_HF_SPACE = bool(os.getenv("SPACE_ID"))

if not IS_HF_SPACE:
    torch.set_num_threads(2)


# ==================================================
# MODEL INITIALIZATION
# ==================================================

logger.info("Starting AI Campus ML Server")
logger.info("Loading CLIP model on CPU")

clip_model = CLIPModel.from_pretrained(
    CLIP_MODEL_NAME
)

clip_model.eval()

logger.info("Loading CLIP processor")

processor = CLIPProcessor.from_pretrained(
    CLIP_MODEL_NAME
)

logger.info("Loading category classifier")

category_model = joblib.load(
    BASE_DIR / "category_model.pkl"
)

logger.info("Loading severity classifier")

severity_model = joblib.load(
    BASE_DIR / "severity_model.pkl"
)

logger.info("Loading category encoder")

category_encoder = joblib.load(
    BASE_DIR / "category_encoder.pkl"
)

logger.info("Loading severity encoder")

severity_encoder = joblib.load(
    BASE_DIR / "severity_encoder.pkl"
)

models_ready = True

logger.info("All models loaded successfully")


# ==================================================
# GRADIO SERVER
# ==================================================

app = gr.Server()
demo = app


# ==================================================
# HEALTH ENDPOINT
# ==================================================

@app.get("/health")
def health():

    return {
        "status": "healthy" if models_ready else "loading",
        "models_ready": models_ready,
        "models_loading": False,
        "loading_error": None
    }


# ==================================================
# ROOT ENDPOINT
# ==================================================

@app.get("/")
def home():

    return {
        "message": "AI Campus ML Service Running",
        "models_ready": models_ready
    }


# ==================================================
# GPU INFERENCE FUNCTION
# ==================================================

@spaces.GPU(duration=60)
def predict_with_gpu(
    image_url: str,
    description: str
) -> dict[str, str]:

    # Download image
    try:

        response = requests.get(
            image_url,
            timeout=30
        )

        response.raise_for_status()

        image = Image.open(
            BytesIO(response.content)
        ).convert("RGB")

    except UnidentifiedImageError:

        raise ValueError(
            "Invalid image URL or image format"
        )

    except requests.RequestException as error:

        raise ValueError(
            f"Image download failed: {str(error)}"
        )

    device = "cuda" if IS_HF_SPACE else "cpu"

    try:

        # Move CLIP model to allocated device.
        clip_model.to(device)

        inputs = processor(
            text=[description],
            images=image,
            return_tensors="pt",
            padding=True
        )

        inputs = {
            key: value.to(device)
            for key, value in inputs.items()
        }

        with torch.inference_mode():

            outputs = clip_model(**inputs)

        image_embedding = outputs.image_embeds
        text_embedding = outputs.text_embeds

        # 512D image + 512D text = 1024D
        combined_embedding = torch.cat(
            (image_embedding, text_embedding),
            dim=1
        )

        feature_vector = combined_embedding.cpu().numpy()

        # Category prediction
        category_prediction = category_model.predict(
            feature_vector
        )

        # Severity prediction
        severity_prediction = severity_model.predict(
            feature_vector
        )

        category = category_encoder.inverse_transform(
            category_prediction
        )[0]

        severity = severity_encoder.inverse_transform(
            severity_prediction
        )[0]

        result = {
            "category": str(category),
            "severity": str(severity)
        }

        logger.info(
            "Prediction completed: category=%s severity=%s",
            category,
            severity
        )

        return result

    finally:

        # Release allocated ZeroGPU device.
        if IS_HF_SPACE:

            clip_model.to("cpu")

            if torch.cuda.is_available():
                torch.cuda.empty_cache()


# ==================================================
# REGISTERED GRADIO API
# ==================================================

@app.api(
    name="predict",
    concurrency_limit=1,
    time_limit=90
)
def predict_api(
    imageUrl: str,
    description: str
) -> dict[str, str]:

    return predict_with_gpu(
        imageUrl,
        description
    )


# ==================================================
# APPLICATION START
# ==================================================

if __name__ == "__main__":

    app.launch(
        server_name="0.0.0.0",
        server_port=7860
    )
