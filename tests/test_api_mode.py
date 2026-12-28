"""End-to-end: the Streamlit web app talks to a real API server (API_URL mode, as in Compose / Kubernetes)."""
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "samples" / "sample_leaf.png"
sys.path.insert(0, str(ROOT))


def _free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def api_server():
    port = _free_port()
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "api:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(150):
            try:
                if requests.get(url + "/health", timeout=2).status_code == 200:
                    break
            except requests.RequestException:
                pass
            time.sleep(1)
        else:
            raise RuntimeError("the API did not start")
        yield url
    finally:
        proc.terminate()
        proc.wait(timeout=20)


def _run_app():
    from streamlit.testing.v1 import AppTest
    script = f'''
import sys, streamlit as st
sys.path.insert(0, r"{ROOT}")
st.file_uploader = lambda *a, **k: open(r"{SAMPLE}", "rb")
st.camera_input = lambda *a, **k: None
exec(open(r"{ROOT / 'app.py'}").read())
'''
    return AppTest.from_string(script, default_timeout=120).run()


def test_web_app_uses_the_api(api_server, monkeypatch):
    import streamlit as st
    import backend
    st.cache_data.clear()
    monkeypatch.setattr(backend, "API_URL", api_server)
    at = _run_app()
    assert not at.exception, [e.value for e in at.exception]
    assert any("Common rust" in e.value for e in at.error)               # diagnosis came back via the API
    assert any("Réponse du serveur" in c.value for c in at.sidebar.caption)  # replica name is shown
    at.checkbox[0].check().run()                                         # Grad-CAM through /gradcam
    assert not at.exception, [e.value for e in at.exception]
    assert not any("indisponible" in e.value for e in at.error)


def test_web_app_when_api_is_down(monkeypatch):
    import streamlit as st
    import backend
    st.cache_data.clear()
    monkeypatch.setattr(backend, "API_URL", f"http://127.0.0.1:{_free_port()}")  # nothing listens here
    at = _run_app()
    assert not at.exception, [e.value for e in at.exception]
    assert any("indisponible" in e.value for e in at.error)              # friendly message, no crash
