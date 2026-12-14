# syntax=docker/dockerfile:1

# --- build stage: produce wheels for the app and its dependencies -------------
FROM python:3.12-slim AS build
WORKDIR /src
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip wheel --no-cache-dir --wheel-dir /wheels .

# --- runtime stage: no compilers, no source tree, non-root user --------------
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
RUN useradd --create-home --uid 10001 app
COPY --from=build /wheels /wheels
RUN pip install --no-cache-dir --no-index --find-links /wheels fx-rates-pipeline \
    && rm -rf /wheels
WORKDIR /app
RUN chown app:app /app
USER app
# Mount ./data and ./docs to persist history and reports, e.g.
#   docker run --rm -v "$PWD/data:/app/data" -v "$PWD/docs:/app/docs" fx-rates-pipeline
ENTRYPOINT ["fx-pipeline"]
CMD ["run"]
