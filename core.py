"""Model loading, preprocessing, prediction and Grad-CAM.

Shared by the Streamlit app (app.py) and the REST API (api.py).
The model expects an RGB image of 224 x 224 pixels with raw values 0-255:
the rescaling to [-1, 1] is done inside the model, so never normalise the pixels yourself.
"""
import json
import re
import threading
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

MODEL_DIR = Path(__file__).parent / "model"
IMG_SIZE = (224, 224)
LOW_CONFIDENCE = 0.70  # below this, the app asks for a sharper photo / a specialist

_model = None
_class_names = None
_lock = threading.RLock()


def load_model():
    """Load the model once and keep it in memory. Returns (model, class_names)."""
    global _model, _class_names
    if _model is not None:  # fast path: no lock, so health probes never wait for a prediction
        return _model, _class_names
    with _lock:
        if _model is None:
            import tensorflow as tf

            _model = tf.keras.models.load_model(MODEL_DIR / "plant_model.keras", compile=False)
            _class_names = json.loads((MODEL_DIR / "class_names.json").read_text())
    return _model, _class_names


def pretty_label(name):
    """'Tomato___Late_blight' -> ('Tomato', 'Late blight')."""
    crop, _, disease = name.partition("___")
    clean = lambda s: re.sub(r"\s+", " ", s.replace("_", " ")).strip()
    return clean(crop), clean(disease)


def covered_crops():
    _, names = load_model()
    return sorted({pretty_label(n)[0] for n in names})


def prepare_image(source):
    """Open an image (path or file-like). Returns (original, 224x224 RGB, batch array)."""
    original = ImageOps.exif_transpose(Image.open(source)).convert("RGB")
    resized = original.resize(IMG_SIZE)
    return original, resized, np.asarray(resized, dtype="float32")[None]


def predict(batch, top_k=3):
    """Run the classifier on a (1, 224, 224, 3) float array with values in [0, 255]."""
    model, names = load_model()
    with _lock:  # keep inference thread-safe when the API serves parallel requests
        probs = model.predict(batch, verbose=0)[0]
    order = np.argsort(probs)[::-1][: max(1, top_k)]

    def item(i):
        crop, disease = pretty_label(names[int(i)])
        return {
            "index": int(i),
            "label": names[int(i)],
            "crop": crop,
            "disease": disease,
            "is_healthy": "healthy" in disease.lower(),
            "probability": float(probs[int(i)]),
        }

    best = item(order[0])
    return {
        **best,
        "confidence": best["probability"],
        "low_confidence": best["probability"] < LOW_CONFIDENCE,
        "top": [item(i) for i in order],
    }


# ---------------------------------------------------------------- Grad-CAM
def gradcam_heatmap(batch, class_index):
    """Heatmap in [0, 1] (7 x 7) showing the regions that drove `class_index`."""
    import tensorflow as tf

    model, _ = load_model()
    backbone = model.get_layer("backbone")
    rescale = model.get_layer("rescale")
    gap = model.get_layer("gap")
    head = model.get_layer("predictions")

    x = rescale(tf.convert_to_tensor(batch, dtype=tf.float32))
    with _lock:  # one model, one computation at a time per process
        with tf.GradientTape() as tape:
            features = backbone(x, training=False)
            tape.watch(features)
            score = head(gap(features))[:, int(class_index)]
        grads = tape.gradient(score, features)
    weights = tf.reduce_mean(grads, axis=(1, 2))
    cam = tf.nn.relu(tf.reduce_sum(features * weights[:, None, None, :], axis=-1)[0])
    cam = cam / (tf.reduce_max(cam) + 1e-8)
    return cam.numpy()


def _jet(x):
    """Classic 'jet' colour map without needing matplotlib. x in [0, 1]."""
    r = np.clip(1.5 - np.abs(4 * x - 3), 0, 1)
    g = np.clip(1.5 - np.abs(4 * x - 2), 0, 1)
    b = np.clip(1.5 - np.abs(4 * x - 1), 0, 1)
    return np.stack([r, g, b], axis=-1)


def overlay_heatmap(image_uint8, cam, alpha=0.4):
    h, w = image_uint8.shape[:2]
    cam_img = Image.fromarray(np.uint8(255 * cam)).resize((w, h), Image.BILINEAR)
    colors = _jet(np.asarray(cam_img) / 255.0)
    blended = (1 - alpha) * image_uint8.astype("float32") + alpha * 255 * colors
    return np.clip(blended, 0, 255).astype("uint8")
