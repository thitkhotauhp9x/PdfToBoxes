FROM python:3.13-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    POETRY_VIRTUALENVS_CREATE=false \
    POETRY_NO_INTERACTION=1

RUN apt-get update \
    && apt-get install --yes --no-install-recommends \
        fontforge-nox \
        mupdf-tools \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

RUN python -m pip install --no-cache-dir poetry==2.2.1

COPY pyproject.toml poetry.lock README.md ./
RUN poetry install --only main --no-root --no-interaction --no-ansi

COPY src ./src
RUN poetry install --only main --no-interaction --no-ansi

ENTRYPOINT ["pdf-to-boxes"]
CMD ["--help"]
