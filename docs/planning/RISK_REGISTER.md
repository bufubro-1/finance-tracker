# Finance Tracker — Risk Register

Status: All risks Open; mitigations are planned, not proven by this register. Owner/developer reviews at M-009, compatibility assessment and every later milestone; Operator owns physical recovery/deployment actions. Earlier IDs are retained with revised scope; original register is at baseline `5052b5b`.

## Assessment

Probability and impact each use Low=1, Medium=2, High=3. Product score 1–2 Low, 3–4 Medium, 6–9 High. These are qualitative inherent ratings; no residual reduction is claimed without implemented evidence. Disclosure, data-loss or financial-integrity defects block affected release acceptance. All intermediate work stays synthetic; real users/sensitive data require M-007 and applicable authorization.

| ID | Risk | Probability | Impact | Level | Planned mitigation | Contingency |
|---|---|---|---|---|---|---|
| RISK-001 | Pi disk/power failure loses financial records | 2 | 3 | High — 6 | Operator backup, protected persistent volumes, off-device copy and rehearsal; FR-029/030, TASK-007A/020. | Stop writers, preserve damaged data, restore validated backup and disclose recovery point. |
| RISK-002 | Wrong rounding, double counting or movement sign misstates wealth | 2 | 3 | High — 6 | Exact rules, observation/annotation separation and invariants; TASK-002/028/008A, TC-035/060/061. | Suspend affected figures/writes, preserve revisions and correct only with reviewed evidence. |
| RISK-003 | Later Gemini invents numbers or personalized security advice | 3 | 3 | High — 9 | Later consent/explanation-only boundary and no financial tools; TASK-014/015, TC-049. | Disable AI; keep deterministic core; review before re-enabling. |
| RISK-004 | SMTP, Gemini or tunnel outage interrupts external functions | 3 | 2 | High — 6 | Reports independent of SMTP/Gemini; remote-access dependency disclosed; NFR-010, TC-045/064. | Use local synthetic/authorized operation as applicable; record missed/uncertain work without backlog burst. |
| RISK-005 | Public ingress or proxy/Compose error exposes application or database | 2 | 3 | High — 6 | Private origin/database, authenticated HTTPS route, correct proxy/cookie/CSRF and cache settings; TASK-020, TC-065. | Disable ingress; inspect access and repair verified configuration before reopening. |
| RISK-006 | Secrets, private data or tokens leak via Git/logs/volumes | 2 | 3 | High — 6 | Ignore rules, redaction, private mounts, no Docker socket in app and no sensitive CI data; TC-038. | Restrict access, rotate credentials and assess disclosure; history cleanup requires separate authorization. |
| RISK-007 | Detailed accounting or analytics re-enters MVP scope | 3 | 2 | High — 6 | Approved savings/wealth scope and deferred original IDs; Charter, DEC-020, TASK-019 review. | Defer additions and obtain new approved scope/estimates rather than hiding prerequisites. |
| RISK-008 | Concurrent edits or partial batch writes duplicate or lose data | 2 | 3 | High — 6 | PostgreSQL versions, atomic batches/replay and actual concurrency tests; TASK-003/028, TC-040/067. | Stop affected writes, validate observations and restore/reconcile only reviewed changes. |
| RISK-009 | Stale/missing observations imply a complete current valuation | 3 | 2 | High — 6 | Independent dates, warnings and unknown attribution; FR-011/050, TC-061/072. | Keep qualified subtotal and request manual review; never fabricate a price or historical balance. |
| RISK-010 | Host downtime misses scheduled reminders/reports | 3 | 2 | High — 6 | One due-occurrence command, tested catch-up and sanitized status; TASK-032, TC-063. | Generate according to approved catch-up policy, label period and never claim a missed reminder was sent. |
| RISK-011 | Ambiguous email/restore state causes duplicates | 2 | 2 | Medium — 4 | Unique occurrences, bounded definite retry, ambiguous-state review and restore-time pause; TASK-033/007B, TC-064/046. | Pause sending; reconcile acknowledgement and explicitly approve any resend. |
| RISK-012 | Overbroad external payload or wrong address discloses private information | 2 | 3 | High — 6 | Generic reminder content, verified address and later exact Gemini consent; TC-064/036. | Disable sends, assess disclosure and correct/reapprove recipient/context. |
| RISK-013 | Invalid restore overwrites healthy records or reactivates old credentials | 2 | 3 | High — 6 | Candidate validation, safety backup, stopped writers, session/token invalidation and paused jobs; FR-030, TC-034/046. | Abort or roll back to safety backup before resumed access. |
| RISK-014 | Solo capacity or optimistic estimates delay delivery | 2 | 2 | Medium — 4 | 298 remaining h at 8 h/week, range 224–336, prototype included once; milestone evidence and leaf accounting. | Re-estimate with owner; retain mandatory safeguards and report delays honestly. |
| RISK-015 | CSV text executes spreadsheet formulas | 1 | 2 | Low — 2 | Owned export and documented formula neutralization; TASK-007B, TC-031. | Regenerate safe export; database remains recovery source. |
| RISK-016 | Proposed thresholds/technical policies are treated as approved | 2 | 3 | High — 6 | OQ gates, explicit approval/status and traceability; TASK-002/003/019. | Stop affected implementation and resolve policy before persistence/acceptance. |
| RISK-017 | Cross-user access or Admin privilege leaks financial records | 2 | 3 | High — 6 | Server owner context, same-owner relationships, scoped caches/jobs/downloads and deny-by-default policy; FR-035/036, TC-057/058. | Disable affected paths, assess disclosure and require regression evidence before reopening. |
| RISK-018 | Invitation/reset/MFA recovery enables account takeover | 2 | 3 | High — 6 | Hashed expiring single-use tokens, safe verified-address lifecycle, revocation/throttling, Admin MFA and no impersonation; TC-054/055/056. | Suspend affected identities, revoke sessions/tokens and follow reviewed recovery. |
| RISK-019 | Prototype is mistaken for a real-data release | 2 | 3 | High — 6 | Loopback synthetic banner and M-007 admission gate; P1-01–P1-06, TC-053. | Stop access, remove any sensitive-data use through an explicitly approved process and review gate violation. |
| RISK-020 | ARM64/CasaOS/Compose/runtime or storage assumptions fail | 2 | 2 | Medium — 4 | TASK-024 compatibility evidence before TASK-020; images/OS/volumes not claimed working in docs. Open evidence: [TASK-024 review](../testing/TASK-024_REVIEW.md). | Report unsupported combination and obtain approved adjustment; no silent runtime downgrade. |
| RISK-021 | Sparse movements or changed scope creates fictional performance | 3 | 3 | High — 9 | Version-bound completeness assertion and unknown residual rule; FR-039, TC-061/069. | Suppress unsupported attribution; keep recorded values and explain missing context. |
| RISK-022 | Revision changes historical reports silently | 2 | 3 | High — 6 | Immutable source manifests/snapshots and explicit report revisions; FR-044, TC-069. | Preserve originals and rebuild only as labeled revisions. |
| RISK-023 | Shared account-goal links overstate goal funding | 2 | 2 | Medium — 4 | One active goal link per account; no reserved or extra wealth; FR-048, TC-071. | Reject duplicate link and recalculate progress from actual linked values. |

## Review and monitoring

Monitor sanitized service/job failures, last successful backup/restore rehearsal, ownership/security events, rejected update conflicts, report generation status and effort against baseline. Admin can inspect operational health without financial values, private filenames or report content. Cloudflare transits application traffic and SMTP receives addressing/generic content; self-hosting does not remove provider trust. Pi storage, cooling/power and recovery-point assumptions require verification at their task gates.

Record review date/evidence/residual rating after implementation. Do not close risks because a document, passing prototype or deployment plan exists; no change to mandatory release gates is implied by the 16-hour prototype.

## Risk review records

Keep the existing RISK ID, description, probability, impact, mitigation and contingency. At the next applicable review, record the category, confirmed owner or Unassigned, current status and any additional review trigger. Distinguish inherent and evidenced residual ratings. Identify unverified assumptions and proposed mitigations explicitly.

| ID | Category | Ownership | Status | Additional review trigger |
|---|---|---|---|---|
| RISK-016 | Governance | Unassigned for this entry | Open | A proposed decision is cited as approved or a task reaches its recorded decision gate. |
| RISK-019 | Data handling and release | Unassigned for this entry | Open | Setup, ingress, launch or real-data admission guidance changes. |

Use [Audit](../testing/AUDIT.md) to record a confirmed discrepancy. Link mitigation evidence from the relevant test or review record. Review at the existing milestone and compatibility checkpoints and when a trigger or material exposure changes.
