# TASK-035 — ARM64 container test job review

Status: **Implemented; independent review and fix-round re-check found no blockers; every finding is closed. On 2026-12-08 the owner accepted the task and approved integration into `main` as `v0.6.0`.**

## Authorization and baseline

- Task: TASK-035 — ARM64 container test job; executable Should leaf; 3 h, outside the DEC-025 baseline.
- On 2026-12-08 the owner asked for Docker-based testing for the ARM64 images and a second CI workflow, and authorized the task, its records ([DEC-035](../DECISION_LOG.md#dec-035-arm64-container-test-job)), implementation and feature commit and push. Merge was not authorized.
- Baseline: `0a37757`. Branch `feat/TASK-035-arm64-container-ci`, worktree `/tmp/finance-tracker-task-035`. The orchestrator session implemented it, because the implementer session was busy with TASK-027.

## Changes

- `docker/test.Dockerfile`: `python:3.14.8-slim-trixie` pinned by its multi-arch index digest `sha256:fbecd461…eed4a`, the image the owner ran on the Pi under TASK-024. The source tree stays root-owned, so it is read-only for the test user. It installs `requirements.lock` with `--only-binary=:all:`, so a missing ARM64 wheel fails the build. Then it does the editable dev install and `pip check`, and runs as an unprivileged user.
- `docker/run-checks.sh`: the CI test job steps, which are pytest, `django check` and `makemigrations --check --dry-run`, with a temporary SQLite path and a per-run synthetic key. It also prints the machine architecture.
- `.dockerignore`: an allowlist containing `pyproject.toml`, `requirements.lock`, `src/`, `tests/` and the run script. Secrets, local databases, `.git` and agent folders never enter the build context.
- `.github/workflows/arm64.yml`: runs on the native `ubuntu-24.04-arm` runner. It has read-only `contents` permission and SHA-pinned checkout with `persist-credentials: false`. It builds the image and runs it with `--network none`. No secrets, registry push or deployment.
- Records: DEC-035, BACKLOG, SETUP container checks, TESTING, TC-070.

## Verification

| Check | Environment | Status | Outcome |
|---|---|---|---|
| Image build | Local Linux x86_64, Docker 29.10.1 legacy builder | PASSED | Binary-only locked install and `pip check` succeeded |
| Container checks, no network | Same, linux/amd64 | PASSED | 254 passed; Django check clean; no migration changes |
| Hosted ARM64 workflow | GitHub `ubuntu-24.04-arm`, run 48084381041 at `e345828` | PASSED | `aarch64`, CPython 3.14.8; 254 passed; Django check clean; no migration changes |
| Hosted x86 CI | GitHub `ubuntu-24.04`, run 48084381006 at `e345828` | PASSED | Existing workflow unchanged |
| Fix round, hosted | ARM64 run 48086173891 and CI run 48086173894 at `5fd38c4` | PASSED | `aarch64`, pagesize 4096, 254 passed |

## Limitations

- The hosted runner uses 4K pages and a newer CPU than the Pi 5. It shows aarch64 wheel, install and test compatibility, not Pi 5 runtime compatibility (16K pages, Cortex-A76), which stays with TASK-024/TASK-020 on-device evidence.
- Local ARM64 emulation was not run: QEMU binfmt is not registered on this host, and registering it is a privileged owner step.
- The test image is not the release image. Release packaging, Compose, PostgreSQL and deployment stay with TASK-020.
- The base image digest is a pin. Updating it is a reviewed change.
