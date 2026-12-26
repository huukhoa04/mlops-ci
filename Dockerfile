FROM python:3.12-slim
COPY --from=astral/uv:0.11 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app

# Dependencies first: this layer is reused until the lockfile changes.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --no-cache

COPY README.md ./
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable --no-cache

# The model is not baked in: mount /app/artifacts or pass the R2_* variables.
RUN useradd --create-home app && mkdir artifacts && chown app artifacts
USER app
ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
CMD ["uvicorn", "mlops_ci.serve:app", "--host", "0.0.0.0", "--port", "8000"]
