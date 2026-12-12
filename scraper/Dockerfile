# Imagen oficial de Playwright: ya trae Chromium y sus dependencias del sistema.
# La versión debe coincidir con la de playwright en requirements.txt.
FROM mcr.microsoft.com/playwright/python:v1.49.1-jammy

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HEADLESS=true
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY scraper ./scraper
COPY tests ./tests

CMD ["python", "-m", "scraper.main", "--headless"]
