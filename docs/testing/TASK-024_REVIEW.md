# TASK-024 — Pi and deployment compatibility assessment

Status: **Accepted and integrated.** On 2026-12-07 the owner reviewed and accepted `3150fdc` and `c1ee2ec`, approved the dispositions below and approved integration into `main` at `88d72d5`. Hosted CI passed on the branch (runs 47805980519, 47814715525) and on `main` (run 47815345961). No OS, image or package version is selected and nothing was deployed. OQ-004 and OQ-008 stay open for TASK-020. The review-time sections below are historical.

## Authorization and baseline

- Task: TASK-024 — Pi and deployment compatibility assessment; executable Must leaf; WBS 1.6; M-001; 6 h planned, not measured.
- On 2026-12-07 the owner authorized the task, branch, worktree, task-branch commit and push in the orchestrating session's chat. A separate session wrote this record. Integration into `main` is not authorized.
- Baseline: `origin/main` at `f7e19bc`. Branch `feat/TASK-024-pi-compatibility`, in a transient task worktree.
- Predecessor TASK-022B is accepted and integrated. OQ-004 and OQ-008 are acceptance gates and remain open.
- Scope: documentation only. No Dockerfile or Compose file (TASK-020), no dependency or lock change, no emulation. Agents pulled and ran no image; the owner ran one synthetic test container on the host.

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

## Intended-host evidence (owner-run, 2026-12-07)

The owner ran read-only commands and one disposable container test on the owner's Pi 5 and supplied the output. Agents did not access the host and did not reproduce these results.

| Item | Observed |
|---|---|
| Hardware | Raspberry Pi 5 Model B Rev 1.1; 7.9 GiB RAM |
| OS and kernel | Debian GNU/Linux 13 (trixie); Linux 6.12.47+rpt-rpi-2712, aarch64 |
| Kernel page size | `getconf PAGESIZE` = 16384 (16K). Containers share this kernel. |
| Host glibc | 2.41. A host fact only; it says nothing about the glibc inside an image. |
| CasaOS | v0.4.15; systemd service active |
| Docker Compose | v2.40.1 |
| Docker daemon | Client and server 28.5.1, API 1.51, linux/arm64; overlay2; systemd cgroup v2; built-in seccomp profile and cgroup namespaces; live restore off; no `daemon.json`; data root on the microSD root filesystem (30 GiB free, 47% used, later reading) |
| Docker socket | Owner root, group `docker`, mode 0660; the group has no members; no daemon TCP listener |
| Existing containers | Seven unrelated containers; none privileged, none mounts the Docker socket, all restart `unless-stopped`; one anonymous local volume |
| Cloudflare Tunnel | A tunnel connector container is running. Ingress routes, HTTPS and proxy headers and caching rules were not collected. |
| Storage | One 59.5 GiB microSD card: 512 MiB boot partition and 59 GiB ext4 root with 31 GiB free (45% used, earlier reading). No SSD or USB disk. |
| Swap | 2 GiB loop device and 2 GiB zram |

### Container runtime smoke test

`docker run --rm` of `python:3.14.8-slim-trixie` (linux/arm64, digest `sha256:fbecd461fc72d21b2143c6eaba25143738079154a6d0ea3da3aec724f50eed4a`), binary-only install of pyarrow 26.0.1, then synthetic arrays (four sums over 5 million int64 values and 20,000 small string arrays).

- CPython 3.14.8, aarch64, page size 16384.
- Default memory pool: mimalloc. The mimalloc and system pools both completed (peak 170169024 bytes each).
- jemalloc: `ArrowNotImplementedError`, "This Arrow build does not enable jemalloc".

This is an import and runtime smoke test, not a Streamlit application run or a performance measurement. The image is not selected.

### Host isolation and tunnel

The host is shared with unrelated services. Isolation suitable for real financial data is **not established** at host level. Network findings are recorded privately for the owner under [SECURITY.md](../../SECURITY.md); the owner decides on any host change.

Owner-reported, not agent-verified (2026-12-07): services reached through the tunnel are protected by Cloudflare Access for users the owner allows. The Access policies were not inspected. Access covers only traffic through the tunnel hostnames, not direct network access to the host; direct reachability from the internet was not tested.

Recommendations for TASK-020, not decisions:

- Give Finance Tracker its own Compose network and database container, with no published database port and no shared database or database tool.
- Run the official `cloudflare/cloudflared` image, pinned by digest, inside that network and route only to the application service. Make the application reachable only through the tunnel with Access.
- Keep the CasaOS management UI and Docker socket outside every application route.

## Unsupported and unverified combinations

No combination was shown to be unsupported.

Executed on the host (smoke test only):

- CPython 3.14.8 in the `slim-trixie` ARM64 image. The pyarrow `manylinux_2_28` wheel installed and ran, so this image meets that glibc floor.
- pyarrow 26.0.1 on the 16K-page kernel with the mimalloc and system pools. This matches the earlier static desk check (jemalloc not built; no jemalloc file in any of the 41 wheels). Valid for this version only; test again on a pyarrow upgrade.

Unverified:

- Every other ARM64 wheel and candidate image on this host: published, never executed.
- PostgreSQL on this kernel and storage.

pyarrow comes from Streamlit, not Django. Options for the owner, **decision pending, none chosen**:

1. Build the release image with the Django dependencies only and move Streamlit to an optional extra. The orchestrating session recommends this before TASK-020, as a separately approved dependency and packaging change.
2. Test on the host: done for 26.0.1, passed.
3. Switch the host to the 4K-page kernel (`kernel=kernel8.img`): not recommended by the orchestrating session.

## Gaps

- No PostgreSQL driver is in the lock.
- No application server is selected for Django. uvicorn 0.54.0 is in the lock only as a Streamlit dependency, which is not a selection for Django.
- The lock was resolved on x86_64 and has no separate Django-only set.
- Driver and server selection are major-dependency decisions for the owner (TASK-003, TASK-020).

## Open items

- Not collected: tunnel ingress routes, HTTPS and proxy headers, caching rules, isolation of a Finance Tracker stack (none exists), scheduled command operation, rollback and performance. Host Python was not collected because the intended runtime is containerized.
- Performance is not measured; the OQ-003 thresholds are unapproved.
- **Storage risk (OQ-008, RISK-020):** PostgreSQL writes on a microSD card raise wear and corruption risk. The persistent-volume location and backup device are undecided (see also OQ-006). Recommendation only: use an SSD for the database volume and keep backups off the device. The owner decides.

## Acceptance-criteria disposition (proposed, owner decides)

Proposed by the orchestrating session. "Met" means the element was checked and recorded; it is not compatibility acceptance or an owner decision.

| Criterion element | Proposed disposition | Owner decision |
|---|---|---|
| Pi 5 8 GB host | Met | Accepted |
| CasaOS | Met: version and service state | Accepted |
| Docker Compose | Met: Compose v2.40.1, daemon 28.5.1 | Accepted |
| Cloudflare environment | Partly met: connector running; routes and HTTPS unverified. Defer them to TASK-020. | Accepted; routes and HTTPS deferred to TASK-020 |
| ARM64 Python, dependency and image compatibility | Partly executed: wheels published for all 41 pins; only pyarrow 26.0.1 on CPython 3.14.8 ran on the host | Accepted as partial; remaining runtime checks in TASK-020 |
| PostgreSQL driver and application server | Gap, not selected; TASK-003 and TASK-020 | Accepted as gap; deferred to TASK-003 and TASK-020 |
| Storage assumptions | Recorded; microSD risk open (OQ-006, OQ-008) | Accepted as open risk; storage decision before TASK-020 |
| Unsupported combinations recorded | Met: none found among those checked | Accepted |
| No silent selection or deployment | Met | Accepted |

## Verification

| Check | Environment | Status | Outcome |
|---|---|---|---|
| `git diff --check`, including the new file | Task worktree | PASSED | No whitespace errors |
| Relative links and anchors in changed files | Task worktree | PASSED | All relative links resolved, 0 broken (rechecked after round 2) |
| `python -m pytest -q` (docs-only sanity run) | x86_64, existing environment of the main checkout, which supplies the installed package | PASSED | 221 passed; not task-relevant evidence for this docs-only change |
| Full diff and new file: scope and sensitive data | Task worktree, manual review and pattern search | PASSED | Documentation only; no IP addresses, hostnames or usernames |
| Docker daemon, socket and container settings | Intended host, owner-run | NOT APPLICABLE | Fact collection with no pass criterion; host isolation not established |
| pyarrow 26.0.1 runtime smoke test | Intended host, owner-run container | PASSED | pyarrow 26.0.1 import/runtime smoke test: mimalloc and system pools completed |
| TC-044, TC-042 | Intended host | NOT RUN | Host facts and one smoke test only; both cases remain Planned — Not Executed. |

## Review

- Independent (Red) review: a separate read-only Claude Code session reviewed `f7e19bc` plus the uncommitted diff on 2026-12-07 under [AI Review](../agents/AI_REVIEW.md). No blocking findings. It reproduced the wheel check (41/41) and narrowed the pyarrow allocator item, which was applied. Its other notes were applied.
- The same session reviewed the later host evidence (`3150fdc` plus the uncommitted diff) on 2026-12-07: no blocking findings; its wording, status and attribution notes were applied.
- Acceptance criteria are not fully covered. Before any move to Completed, the owner decides each row of the disposition table: met, deferred to TASK-020, or open.
- Owner's Human Review Gate and acceptance: pending.
