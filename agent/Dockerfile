FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.12.5 /uv /bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev
# all event config ships in the image (build with --build-context config=../config); compose mounts
# over it. cwd is /app, so the ../config/*.yaml defaults in settings.py resolve here. Spec 003 adds
# market, rubric, social and consigna; schedule and cases were missing before.
COPY --from=config . /config/
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 GTMLAB_CHECKPOINTS_PATH=/config/checkpoints.yaml
EXPOSE 8000
CMD ["python", "-m", "gtmlab_agent"]
