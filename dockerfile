FROM python:3.11-slim

WORKDIR /app

# Install system deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements
COPY poetry.lock pyproject.toml ./

# Install Python deps
RUN pip install poetry && \
    poetry config virtualenvs.create false && \
    poetry install --only=main

# Copy app
COPY src/ ./src/
COPY scripts/ ./scripts/

# Create non-root user
RUN useradd --create-home --shell /bin/bash app
USER app

EXPOSE 8000 8080

CMD ["uvicorn", "src.web.main:app", "--host", "0.0.0.0", "--port", "8000"]