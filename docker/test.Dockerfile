# Finance Tracker test image (TASK-035, DEC-035): synthetic checks only.
# Not the release image; that belongs to TASK-020 under DEC-030.
# Keep the Python version in sync with .python-version.
# Multi-arch index digest of python:3.14.8-slim-trixie (linux/amd64 and linux/arm64).
FROM python:3.14.8-slim-trixie@sha256:fbecd461fc72d21b2143c6eaba25143738079154a6d0ea3da3aec724f50eed4a

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN useradd --create-home --uid 10001 tester
WORKDIR /app

COPY requirements.lock ./
# Binary wheels only, so a missing ARM64 wheel fails the build instead of compiling.
RUN python -m pip install --only-binary=:all: -r requirements.lock

COPY --chown=tester:tester . .
RUN python -m pip install --no-build-isolation --no-deps -e '.[dev]' \
    && python -m pip check

USER tester
CMD ["sh", "docker/run-checks.sh"]
