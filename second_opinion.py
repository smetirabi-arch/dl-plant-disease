"""Optional second opinion from the Kindwise crop.health API (needs your own API key).

Off by default: it is only used when the KINDWISE_API_KEY environment variable (or Streamlit secret)
is set. The photo is sent to a third party, so the app asks for the user's click first.

NOTE: written from the public docs (POST /identification with an `Api-Key` header and base64 images);
the response parsing is defensive. Test it with your key before relying on it.
"""
import base64
import io
import os

import requests

URL = "https://crop.kindwise.com/api/v1/identification"


def is_enabled():
    return bool(os.getenv("KINDWISE_API_KEY"))


def diagnose(pil_image, timeout=25):
    """Returns up to 3 suggestions: [{'name': str, 'probability': float | None}]."""
    buf = io.BytesIO()
    pil_image.convert("RGB").save(buf, "JPEG", quality=90)
    r = requests.post(
        URL,
        headers={"Api-Key": os.environ["KINDWISE_API_KEY"], "Content-Type": "application/json"},
        json={"images": [base64.b64encode(buf.getvalue()).decode("ascii")]},
        timeout=timeout,
    )
    r.raise_for_status()
    result = r.json().get("result") or {}
    suggestions = (result.get("disease") or {}).get("suggestions") or []
    return [
        {"name": s.get("name") or str(s.get("id", "?")), "probability": s.get("probability")}
        for s in suggestions[:3]
    ]
