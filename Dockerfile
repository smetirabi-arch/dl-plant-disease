FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TF_CPP_MIN_LOG_LEVEL=2

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
RUN useradd -m -u 1000 appuser && chown -R appuser /app
USER appuser

# Web app by default. Most hosts set $PORT; locally it falls back to 8501.
# To run the REST API instead:  uvicorn api:app --host 0.0.0.0 --port ${PORT:-8000}
EXPOSE 8501
CMD ["sh", "-c", "streamlit run app.py --server.port=${PORT:-8501} --server.address=0.0.0.0 --server.headless=true"]
