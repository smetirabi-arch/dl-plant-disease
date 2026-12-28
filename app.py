"""Streamlit app: upload a leaf photo -> probable diagnosis.

Run:  streamlit run app.py
"""
import os

import numpy as np
import streamlit as st

import backend
import core
import second_opinion
import weather

try:  # optional: Streamlit secrets -> environment variables
    if "KINDWISE_API_KEY" in st.secrets:
        os.environ.setdefault("KINDWISE_API_KEY", st.secrets["KINDWISE_API_KEY"])
except Exception:
    pass

TEXT = {
    "fr": {
        "title": "🌿 Détection des maladies des plantes",
        "intro": "Importez une photo nette d'une feuille, sur un fond simple, pour obtenir un diagnostic probable.",
        "loading": "Chargement du modèle…",
        "upload_tab": "Importer une photo",
        "camera_tab": "Prendre une photo",
        "upload": "Photo de la feuille (JPG / PNG)",
        "camera": "Prendre la feuille en photo",
        "waiting": "En attente d'une photo…",
        "your_photo": "Votre photo",
        "healthy": "Feuille probablement saine",
        "disease": "Maladie probable",
        "crop": "Culture",
        "confidence": "Confiance",
        "uncertain": "Le modèle n'est pas sûr de son résultat. Reprenez une photo plus nette, "
                     "ou consultez un spécialiste. Il ne connaît que {n} cultures (voir la barre latérale).",
        "top3": "Les 3 diagnostics les plus probables",
        "cam": "Afficher les zones qui ont guidé la décision (Grad-CAM)",
        "cam_caption": "Zones les plus importantes pour la prédiction",
        "disclaimer": "⚠️ Diagnostic probable fourni par un modèle d'IA : à confirmer par un spécialiste "
                      "avant tout traitement.",
        "covered": "Cultures connues du modèle",
        "field": "Conditions du champ",
        "city": "Ville ou village",
        "place": "Lieu",
        "no_place": "Lieu introuvable.",
        "weather_down": "Météo indisponible pour le moment.",
        "temp": "Température",
        "humidity": "Humidité",
        "rain": "Pluie sur 3 jours",
        "risk": "Humidité favorable aux maladies fongiques",
        "risk_low": "faible",
        "risk_moderate": "moyenne",
        "risk_high": "élevée",
        "risk_note": "Indicateur simple, pas un modèle de prévision validé.",
        "weather_note": "ℹ️ La météo actuelle (humide / pluvieuse) favorise la propagation de nombreuses "
                        "maladies fongiques : surveillez les plantes voisines.",
        "second": "Deuxième avis (crop.health)",
        "second_note": "Envoie la photo à Kindwise (service tiers) pour un second diagnostic.",
        "second_btn": "Demander un deuxième avis",
        "second_none": "Aucune suggestion renvoyée.",
        "second_fail": "Deuxième avis indisponible (clé, quota ou réseau).",
        "lang": "Langue",
        "api_down": "Le service de diagnostic est indisponible. Réessayez dans un instant.",
        "served_by": "Réponse du serveur",
    },
    "en": {
        "title": "🌿 Plant disease detection",
        "intro": "Upload a clear photo of a single leaf on a simple background to get a probable diagnosis.",
        "loading": "Loading the model…",
        "upload_tab": "Upload a photo",
        "camera_tab": "Take a photo",
        "upload": "Leaf photo (JPG / PNG)",
        "camera": "Take a photo of the leaf",
        "waiting": "Waiting for a photo…",
        "your_photo": "Your photo",
        "healthy": "Leaf probably healthy",
        "disease": "Probable disease",
        "crop": "Crop",
        "confidence": "Confidence",
        "uncertain": "The model is not sure about this result. Retake a sharper photo or consult a "
                     "specialist. It only knows {n} crops (see the sidebar).",
        "top3": "Top 3 most likely diagnoses",
        "cam": "Show the regions that drove the decision (Grad-CAM)",
        "cam_caption": "Regions most important for the prediction",
        "disclaimer": "⚠️ Probable diagnosis produced by an AI model: to be confirmed by a specialist "
                      "before any treatment.",
        "covered": "Crops known to the model",
        "field": "Field conditions",
        "city": "City or village",
        "place": "Place",
        "no_place": "Place not found.",
        "weather_down": "Weather is unavailable right now.",
        "temp": "Temperature",
        "humidity": "Humidity",
        "rain": "Rain over 3 days",
        "risk": "Moisture favourable to fungal diseases",
        "risk_low": "low",
        "risk_moderate": "moderate",
        "risk_high": "high",
        "risk_note": "A simple indicator, not a validated forecasting model.",
        "weather_note": "ℹ️ Current weather (humid / rainy) favours the spread of many fungal diseases: "
                        "keep an eye on neighbouring plants.",
        "second": "Second opinion (crop.health)",
        "second_note": "Sends the photo to Kindwise (a third-party service) for another diagnosis.",
        "second_btn": "Ask for a second opinion",
        "second_none": "No suggestion returned.",
        "second_fail": "Second opinion unavailable (key, quota or network).",
        "lang": "Language",
        "api_down": "The diagnosis service is unavailable. Please try again in a moment.",
        "served_by": "Answered by server",
    },
}


@st.cache_resource(show_spinner=False)
def warm_up():
    backend.warm_up()
    return True


@st.cache_data(ttl=600, show_spinner=False)
def cached_crops():
    return backend.covered_crops()


@st.cache_data(ttl=3600, show_spinner=False)
def cached_places(name, language):
    return weather.search_places(name, language)


@st.cache_data(ttl=1800, show_spinner=False)
def cached_conditions(lat, lon):
    return weather.get_conditions(lat, lon)


def sidebar_conditions(t, lang):
    """Weather panel in the sidebar. Returns (conditions, risk) or (None, None)."""
    st.sidebar.subheader(t["field"])
    city = st.sidebar.text_input(t["city"], placeholder="Tunis")
    if not city.strip():
        return None, None
    try:
        places = cached_places(city.strip(), lang)
        if not places:
            st.sidebar.info(t["no_place"])
            return None, None
        labels = [", ".join(x for x in (p["name"], p["admin1"], p["country"]) if x) for p in places]
        i = st.sidebar.selectbox(t["place"], range(len(places)), format_func=lambda k: labels[k])
        cond = cached_conditions(places[i]["lat"], places[i]["lon"])
    except Exception:
        st.sidebar.warning(t["weather_down"])
        return None, None

    fmt = lambda v, unit: "–" if v is None else f"{v} {unit}"
    st.sidebar.metric(t["temp"], fmt(cond["temperature"], "°C"))
    st.sidebar.metric(t["humidity"], fmt(cond["humidity"], "%"))
    st.sidebar.metric(t["rain"], fmt(cond["rain_3d_mm"], "mm"))
    risk = weather.moisture_risk(cond)
    st.sidebar.write(f"**{t['risk']} :** {t['risk_' + risk]}")
    st.sidebar.caption(t["risk_note"])
    st.sidebar.markdown("[Weather data by Open-Meteo.com](https://open-meteo.com/)")
    return cond, risk


def main():
    st.set_page_config(page_title="Plant disease detection", page_icon="🌿")
    lang = st.sidebar.selectbox(
        "Langue / Language", ["fr", "en"],
        format_func=lambda c: {"fr": "Français", "en": "English"}[c],
    )
    t = TEXT[lang]
    st.title(t["title"])
    st.write(t["intro"])

    try:
        with st.spinner(t["loading"]):
            warm_up()
        crops = cached_crops()
    except Exception:
        st.error(t["api_down"])
        return
    _, risk = sidebar_conditions(t, lang)
    with st.sidebar.expander(t["covered"]):
        st.write(", ".join(crops))

    tab_up, tab_cam = st.tabs([t["upload_tab"], t["camera_tab"]])
    with tab_up:
        uploaded = st.file_uploader(t["upload"], type=["jpg", "jpeg", "png"])
    with tab_cam:
        captured = st.camera_input(t["camera"])
    source = uploaded or captured
    if source is None:
        st.info(t["waiting"])
        return

    original, resized, batch = core.prepare_image(source)
    try:
        result = backend.predict(resized, batch, top_k=3)
    except Exception:
        st.error(t["api_down"])
        return
    if backend.is_remote():
        st.sidebar.caption(f"{t['served_by']} : {result.get('served_by', '?')}")

    left, right = st.columns(2)
    with left:
        st.image(original, caption=t["your_photo"], width=320)
    with right:
        if result["low_confidence"]:
            st.warning(t["uncertain"].format(n=len(crops)))
        elif result["is_healthy"]:
            st.success(f"✅ {t['healthy']}")
        else:
            st.error(f"🦠 {t['disease']} : **{result['disease']}**")
        st.write(f"**{t['crop']} :** {result['crop']}")
        st.metric(t["confidence"], f"{result['confidence']:.0%}")

    st.subheader(t["top3"])
    for item in result["top"]:
        label = f"{item['crop']} - {item['disease']} ({item['probability']:.0%})"
        st.progress(item["probability"], text=label)

    if risk == "high" and not result["is_healthy"] and not result["low_confidence"]:
        st.info(t["weather_note"])

    if st.checkbox(t["cam"]):
        try:
            st.image(backend.gradcam_overlay(resized, batch, result), caption=t["cam_caption"], width=320)
        except Exception:
            st.warning(t["api_down"])

    if second_opinion.is_enabled():
        st.subheader(t["second"])
        st.caption(t["second_note"])
        if st.button(t["second_btn"]):
            try:
                suggestions = second_opinion.diagnose(original)
                if suggestions:
                    for s in suggestions:
                        p = s["probability"]
                        st.write(f"- {s['name']}" + (f" ({p:.0%})" if isinstance(p, (int, float)) else ""))
                else:
                    st.info(t["second_none"])
            except Exception:
                st.warning(t["second_fail"])

    st.caption(t["disclaimer"])


main()
