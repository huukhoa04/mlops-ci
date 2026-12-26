# Two images from one build:
#   docker build .                  -> API only; the model is mounted or fetched from R2 at startup
#   docker build --target lambda .  -> API with the model from artifacts/ baked in, for AWS Lambda

FROM python:3.12-slim AS base
COPY --from=astral/uv:0.11 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app

# Dependencies first: this layer is reused until the lockfile changes.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --no-cache

COPY README.md ./
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable --no-cache

RUN useradd --create-home app && mkdir artifacts && chown app artifacts
USER app
ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
CMD ["uvicorn", "mlops_ci.serve:app", "--host", "0.0.0.0", "--port", "8000"]

FROM base AS lambda
# Translates Lambda events to HTTP, so the API runs unchanged. Inactive outside Lambda.
COPY --from=public.ecr.aws/awsguru/aws-lambda-adapter:1.1.0 /lambda-adapter /opt/extensions/lambda-adapter
ENV AWS_LWA_PORT=8000 AWS_LWA_READINESS_CHECK_PATH=/health
# Lambda runs as an arbitrary user, so the files must be readable by everyone.
COPY --chmod=644 artifacts/model.joblib artifacts/manifest.json ./artifacts/

# Last, so it is the default target.
FROM base AS api
