FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY requirements-lock.txt ./requirements-lock.txt
RUN pip install --no-cache-dir -r requirements-lock.txt

COPY app.py triage.py model_service.py evidence_service.py span_evidence_service.py scope_gate.py public_controls.py turnstile_widget.py ./
COPY examples ./examples
COPY deploy/turnstile ./deploy/turnstile
COPY .streamlit/config.toml ./.streamlit/config.toml

RUN useradd --system --uid 10001 --create-home appuser \
    && mkdir -p /var/lib/complaint-triage \
    && chown -R appuser:appuser /app /var/lib/complaint-triage
USER 10001

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=3)" || exit 1
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
