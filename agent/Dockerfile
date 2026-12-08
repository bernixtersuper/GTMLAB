FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.12.5 /uv /bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev
# checkpoint config ships in the image (build with --build-context config=../config); compose mounts over it
COPY --from=config checkpoints.yaml /config/checkpoints.yaml
# spec 004: verticals and achievements trees (cwd /app, so the ../config defaults resolve here)
COPY --from=config verticals.yaml achievements.yaml /config/
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 GTMLAB_CHECKPOINTS_PATH=/config/checkpoints.yaml
EXPOSE 8000
CMD ["python", "-m", "gtmlab_agent"]
