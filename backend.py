"""Where the predictions come from.

* Local mode (default): the model runs inside the app process (needs TensorFlow).
  Used by `streamlit run app.py` and on Streamlit Community Cloud.
* API mode (environment variable API_URL is set): the app calls the REST API.
  The web container then needs no TensorFlow, and the API can be scaled on its own
  (Docker Compose replicas or Kubernetes pods).

In API mode the 224x224 image is sent as a lossless PNG, so the API receives exactly the
pixels the local pipeline would have used.
"""
import io
import os

import numpy as np
import requests
from PIL import Image

import core

API_URL = os.getenv("API_URL", "").rstrip("/")
TIMEOUT = 60


def is_remote():
    return bool(API_URL)


def _png(img):
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def warm_up():
    if not API_URL:
        core.load_model()


def covered_crops():
    if not API_URL:
        return core.covered_crops()
    r = requests.get(f"{API_URL}/classes", timeout=TIMEOUT)
    r.raise_for_status()
    return sorted({c["crop"] for c in r.json()["classes"]})


def predict(resized, batch, top_k=3):
    if not API_URL:
        return core.predict(batch, top_k=top_k)
    r = requests.post(
        f"{API_URL}/predict",
        params={"top_k": top_k},
        files={"file": ("leaf.png", _png(resized), "image/png")},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return r.json()


def gradcam_overlay(resized, batch, result):
    """RGB uint8 array: the leaf with the Grad-CAM heatmap."""
    if not API_URL:
        cam = core.gradcam_heatmap(batch, result["index"])
        return core.overlay_heatmap(np.asarray(resized), cam)
    r = requests.post(
        f"{API_URL}/gradcam",
        params={"label": result["label"]},
        files={"file": ("leaf.png", _png(resized), "image/png")},
        timeout=TIMEOUT,
    )
    r.raise_for_status()
    return np.asarray(Image.open(io.BytesIO(r.content)).convert("RGB"))
