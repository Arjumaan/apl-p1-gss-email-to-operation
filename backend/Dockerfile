FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY pyproject.toml .
COPY alembic.ini .
COPY alembic alembic
RUN find alembic -type f -exec chmod 0644 {} +
COPY --chmod=u=rwX,go=rX app app
RUN find app -type f -exec chmod 0644 {} +
RUN pip install --no-cache-dir .
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
