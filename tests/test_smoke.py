"""Smoke tests: run with `pip install pytest httpx` then `pytest -q`."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SAMPLE = ROOT / "samples" / "sample_leaf.png"  # the leaf photo from the training notebook's output


def test_prediction_matches_notebook():
    import core
    _, _, batch = core.prepare_image(SAMPLE)
    r = core.predict(batch, top_k=3)
    assert r["label"] == "Corn_(maize)___Common_rust_"
    assert abs(r["confidence"] - 0.7714) < 0.005  # value printed by the notebook
    assert not r["low_confidence"] and len(r["top"]) == 3


def test_api():
    from fastapi.testclient import TestClient
    import api
    with TestClient(api.app) as c:
        h = c.get("/health").json()
        assert h["status"] == "ok" and h["classes"] == 38 and h["served_by"]
        r = c.post("/predict", files={"file": ("leaf.png", SAMPLE.read_bytes(), "image/png")})
        assert r.status_code == 200 and r.json()["crop"] == "Corn (maize)"
        assert c.post("/predict", files={"file": ("x.txt", b"nope", "text/plain")}).status_code == 400


def test_weather_risk():
    import weather
    assert weather.moisture_risk({"humidity": 90, "rain_3d_mm": 12, "temperature": 20}) == "high"
    assert weather.moisture_risk({"humidity": 40, "rain_3d_mm": 0, "temperature": 35}) == "low"


def test_streamlit_app_with_mocked_weather():
    from streamlit.testing.v1 import AppTest
    script = f'''
import sys, streamlit as st
sys.path.insert(0, r"{ROOT}")
import weather
weather.search_places = lambda n, language="fr", count=5: [
    {{"name": "Tunis", "admin1": "Tunis", "country": "Tunisia", "lat": 36.8, "lon": 10.18}}]
weather.get_conditions = lambda lat, lon: {{"temperature": 18.2, "humidity": 85, "rain_3d_mm": 7.5}}
st.file_uploader = lambda *a, **k: open(r"{SAMPLE}", "rb")
st.camera_input = lambda *a, **k: None
exec(open(r"{ROOT / 'app.py'}").read())
'''
    at = AppTest.from_string(script, default_timeout=300).run()
    assert not at.exception, [e.value for e in at.exception]
    at.sidebar.text_input[0].set_value("Tunis").run()
    assert not at.exception, [e.value for e in at.exception]
    assert any("Common rust" in e.value for e in at.error)            # diagnosis shown
    assert any("Open-Meteo" in m.value for m in at.sidebar.markdown)  # licence attribution shown
    assert len(at.info) >= 1                                          # weather advice shown
    at.checkbox[0].check().run()                                      # Grad-CAM
    assert not at.exception, [e.value for e in at.exception]


def test_gradcam_endpoint():
    from fastapi.testclient import TestClient
    import api
    with TestClient(api.app) as c:
        r = c.post("/gradcam", files={"file": ("leaf.png", SAMPLE.read_bytes(), "image/png")})
        assert r.status_code == 200 and r.content[:4] == b"\x89PNG"
        bad = c.post("/gradcam?label=Nope", files={"file": ("leaf.png", SAMPLE.read_bytes(), "image/png")})
        assert bad.status_code == 422
