"""REST API around the plant-disease model (the scalable back end).

Run:   uvicorn api:app --host 0.0.0.0 --port 8000
Docs:  http://localhost:8000/docs   (behind the gateway: http://localhost:8080/api/docs)
Test:  curl -F "file=@samples/sample_leaf.png" http://localhost:8000/predict
"""
import io
import os
import socket
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, HTTPException, Query, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from PIL import Image, UnidentifiedImageError

import core

MAX_BYTES = 10 * 1024 * 1024  # 10 MB
HOSTNAME = socket.gethostname()  # container / pod name: shows which replica answered


@asynccontextmanager
async def lifespan(app):
    core.load_model()  # warm up: the port only opens once the model is loaded
    yield


app = FastAPI(
    title="Plant Disease Detection API",
    version="2.0.0",
    description="Upload a leaf photo, get the probable disease. A probable diagnosis only: "
                "to be confirmed by an agricultural specialist.",
    root_path=os.getenv("API_ROOT_PATH", ""),  # "/api" when served behind the gateway
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("ALLOWED_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


def _read_image(file: UploadFile):
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Image too large (max 10 MB).")
    try:
        return core.prepare_image(io.BytesIO(data))
    except (UnidentifiedImageError, OSError):
        raise HTTPException(400, "The file is not a valid image (use JPG or PNG).")


@app.get("/health")
def health():
    _, names = core.load_model()
    return {"status": "ok", "classes": len(names), "served_by": HOSTNAME}


@app.get("/classes")
def classes():
    _, names = core.load_model()
    out = []
    for n in names:
        crop, disease = core.pretty_label(n)
        out.append({"label": n, "crop": crop, "disease": disease})
    return {"count": len(out), "classes": out}


@app.post("/predict")
def predict(file: UploadFile = File(...), top_k: int = Query(3, ge=1, le=10)):
    _, _, batch = _read_image(file)
    result = core.predict(batch, top_k=top_k)
    result.pop("index", None)
    for item in result["top"]:
        item.pop("index", None)
    result["served_by"] = HOSTNAME
    result["disclaimer"] = "Probable diagnosis from an AI model: confirm with a specialist."
    return result


@app.post("/gradcam", responses={200: {"content": {"image/png": {}}}})
def gradcam(
    file: UploadFile = File(...),
    label: str | None = Query(None, description="Class to explain; default = the top prediction"),
):
    """Returns a PNG: the 224x224 leaf with the Grad-CAM heatmap on top."""
    import numpy as np

    _, resized, batch = _read_image(file)
    _, names = core.load_model()
    if label is None:
        index = core.predict(batch, top_k=1)["index"]
    elif label in names:
        index = names.index(label)
    else:
        raise HTTPException(422, f"Unknown class label: {label}")
    cam = core.gradcam_heatmap(batch, index)
    overlay = core.overlay_heatmap(np.asarray(resized), cam)
    buf = io.BytesIO()
    Image.fromarray(overlay).save(buf, "PNG")
    return Response(buf.getvalue(), media_type="image/png", headers={"X-Served-By": HOSTNAME})
