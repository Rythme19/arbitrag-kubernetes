# Image du tier 2 (API). Se construit depuis la racine du projet :
#   docker build -f api/Dockerfile -t arbitrag-api .
FROM python:3.12-slim
WORKDIR /app
COPY api/requirements.txt api/requirements.txt
RUN pip install --no-cache-dir -r api/requirements.txt
COPY src/ src/
COPY api/ api/
# Seul le texte déjà extrait part dans l'image (pas les PDF des livrets).
COPY data/processed/pages.parquet data/processed/pages.parquet
EXPOSE 8000
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
