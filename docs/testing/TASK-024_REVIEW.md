# TASK-024 — Pi and deployment compatibility assessment

Status: **In progress. Independent (Red) review and the Human Review Gate are pending.** No OS, image or package version is selected, nothing was deployed, and no compatibility acceptance is claimed.

## Authorization and baseline

- Task: TASK-024 — Pi and deployment compatibility assessment; executable Must leaf; WBS 1.6; M-001; 6 h planned, not measured.
- On 2026-12-07 the owner authorized the task, branch, worktree, task-branch commit and push in the orchestrating session's chat. A separate session wrote this record. Integration into `main` is not authorized.
- Baseline: `origin/main` at `f7e19bc`. Branch `feat/TASK-024-pi-compatibility`, in a transient task worktree.
- Predecessor TASK-022B is accepted and integrated. OQ-004 and OQ-008 are acceptance gates and remain open.
- Scope: documentation only. No Dockerfile or Compose file (TASK-020), no dependency or lock change, no image pull or run, no emulation.

The two evidence sections below are separate. The [Test Plan](TEST_PLAN.md#strategy-environments-and-fixtures) states: "Do not extrapolate x86 evidence to the Pi."

## Off-host desk evidence (x86_64, not Pi evidence)

Collected on 2026-12-07 by the orchestrating session on a local x86_64 Linux machine. The author of this record did not rerun the registry or index queries. PASSED means that an artifact is published, not that it runs.

| Check | Method | Status | Outcome and limit |
|---|---|---|---|
| ARM64 wheels for the lock | `pip download --only-binary=:all: --no-deps`, CPython 3.14, `manylinux` aarch64 platform tags (`2_28`, `2_17`, `2014`) | PASSED | All 41 pins other than pip and setuptools resolved. Wheel availability is not runtime verification. |
| Platform-specific wheels | Same | PASSED | charset-normalizer 3.5.2, MarkupSafe 3.0.4, numpy 2.5.4, pandas 3.1.1, pillow 13.0.0, protobuf 7.36.2 (abi3, `manylinux2014`), pyarrow 26.0.1 (`manylinux_2_28`), rpds-py 2026.9.1, watchdog 6.0.0, websockets 17.4. The rest are pure Python. A selected image therefore needs glibc 2.28 or later. |
| ARM64 image manifests | `docker manifest inspect` | PASSED | `python:3.14-slim`, `postgres:18-trixie` and `cloudflare/cloudflared:latest` published `linux/arm64` (v8) on this date. **Available, not selected.** These tags can move; this is not a pin. |
| PostgreSQL driver candidate | Package index | PASSED | Not in the lock. A `cp314` `manylinux_2_28_aarch64` wheel exists for psycopg-binary 3.3.9. Candidate only. |
| Django application server candidate | Package index | PASSED | None is declared or selected. gunicorn 27.0.1 is pure Python. Candidate only. |
| Django dependency closure | Installed package metadata in the local x86_64 environment (checked by this record's author) | PASSED | Django 5.2.19 needs asgiref and sqlparse on Linux; all three are `py3-none-any`. |

No qemu or binfmt emulation was used. Emulation would not be Pi evidence.

## Intended-host evidence (owner-run, read-only, 2026-12-07)

The owner ran read-only commands on the owner's Pi 5 and supplied the output. Agents did not access the host.

| Item | Observed |
|---|---|
| Hardware | Raspberry Pi 5 Model B Rev 1.1; 7.9 GiB RAM |
| OS and kernel | Debian GNU/Linux 13 (trixie); Linux 6.12.47+rpt-rpi-2712, aarch64 |
| Kernel page size | `getconf PAGESIZE` = 16384 (16K). Containers share this kernel. |
| Host glibc | 2.41. A host fact only; it says nothing about the glibc inside an image. |
| CasaOS | v0.4.15; systemd service active |
| Docker Compose | v2.40.1 |
| Docker daemon | **Not verified.** The login user got "permission denied" on `/var/run/docker.sock` (not in the `docker` group). This limits that user's host access. It does not verify container, mount or network isolation. |
| Storage | One 59.5 GiB microSD card: 512 MiB boot partition and 59 GiB ext4 root with 31 GiB free (45% used). No SSD or USB disk. |
| Swap | 2 GiB loop device and 2 GiB zram |

## Unsupported and unverified combinations

No combination was shown to be unsupported. None was run on the host, so these are unverified:

- **pyarrow 26.0.1 on the 16K-page kernel.** A wheel that bundles an allocator built for 4K pages may fail on a 16K kernel. Static desk evidence (x86_64, reproduced by the Red reviewer and the orchestrator): the aarch64 wheel's `libarrow.so.2600` contains the string "jemalloc support is not built" and references mimalloc; no wheel among the 41 pins contains a jemalloc file. The jemalloc concern therefore does not apply, but mimalloc on a 16K kernel has not been executed. No import was run on the host, so this stays unverified. pyarrow comes from Streamlit, not Django. Options for the owner, none chosen:
  1. Build the release image with the Django dependencies only, without Streamlit. Streamlit is a main dependency in `pyproject.toml`, so this needs a packaging and dependency change.
  2. Test the import on the host under TASK-020.
  3. Switch the host to the 4K-page kernel (`kernel=kernel8.img`).
- Every other ARM64 wheel and candidate image on this host: published, never executed.
- CPython 3.14.8, the development target in DEC-017, inside an ARM64 image.
- PostgreSQL on this kernel and storage.

## Gaps

- No PostgreSQL driver is in the lock.
- No application server is selected for Django. uvicorn 0.54.0 is in the lock only as a Streamlit dependency, which is not a selection for Django.
- The lock was resolved on x86_64 and has no separate Django-only set.
- Driver and server selection are major-dependency decisions for the owner (TASK-003, TASK-020).

## Open items

- Docker daemon version: needs an owner-run check with elevated rights.
- Not collected: Cloudflare Tunnel state, Docker socket, network and volume isolation, scheduled command operation, rollback and performance. Host Python was not collected because the intended runtime is containerized.
- Performance is not measured; the OQ-003 thresholds are unapproved.
- **Storage risk (OQ-008, RISK-020):** PostgreSQL writes on a microSD card raise wear and corruption risk. The persistent-volume location and backup device are undecided (see also OQ-006). Recommendation only: use an SSD for the database volume and keep backups off the device. The owner decides.

## Verification

| Check | Environment | Status | Outcome |
|---|---|---|---|
| `git diff --check`, including the new file | Task worktree | PASSED | No whitespace errors |
| Relative links and anchors in changed files | Task worktree | PASSED | 50 relative links resolved, 0 broken |
| `python -m pytest -q` (docs-only sanity run) | x86_64, existing environment of the main checkout, which supplies the installed package | PASSED | 221 passed; not task-relevant evidence for this docs-only change |
| Full diff and new file: scope and sensitive data | Task worktree, manual review and pattern search | PASSED | Documentation only; no IP addresses, hostnames or usernames |
| TC-044, TC-042 | Intended host | NOT RUN | Only host facts were recorded; both cases remain Planned — Not Executed. |

## Review

- Independent (Red) review: a separate read-only Claude Code session reviewed `f7e19bc` plus the uncommitted diff on 2026-12-07 under [AI Review](../agents/AI_REVIEW.md). No blocking findings. It reproduced the wheel check (41/41) and narrowed the pyarrow allocator item, which was applied. Its other notes were applied except as stated below.
- Acceptance criteria are not fully covered: Cloudflare Tunnel state, Docker daemon version and socket, network and volume isolation were not collected. Before any move to Completed, the owner decides each criterion: met, deferred to TASK-020, or open.
- Owner's Human Review Gate and acceptance: pending.
