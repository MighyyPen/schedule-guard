# Read-only Streamlit prototype for hosting (ADR 0008). Runs the frozen app unchanged; the
# pipeline, dataset and training never run in this image.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv

# The exact locked dependency set, as `make setup` installs it.
COPY requirements.lock .
RUN pip install -r requirements.lock

COPY pyproject.toml README.md ./
COPY src ./src
COPY app ./app
COPY .streamlit ./.streamlit
RUN pip install --no-deps . && useradd --create-home sg
USER sg

# MONGO_APP_URI and MONGO_DB_NAME come from the host's environment variables, never the image.
EXPOSE 8501
CMD ["sh", "-c", "streamlit run app/main.py --server.port=${PORT:-8501} --server.address=0.0.0.0 --server.headless=true"]
