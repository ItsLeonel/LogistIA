FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /opt/logistia
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home --uid 10001 logistia
COPY --chown=logistia:logistia app ./app
COPY --chown=logistia:logistia app.py seed_db.py ./
COPY --chown=logistia:logistia assets ./assets
RUN mkdir -p data && chown logistia:logistia data
USER logistia
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
