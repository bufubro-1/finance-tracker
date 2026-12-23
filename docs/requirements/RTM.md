# Finance Tracker — Requirements Traceability Matrix

Status: M-009 has accepted scoped implementation evidence; see the [closure record](../testing/M-009_CLOSURE.md). P1-01–P1-06 and TC-053 are accepted for the synthetic prototype; TC-039 has the prototype usability evidence and the owner's acceptance of the main screen in [TASK-045](../testing/TASK-045_REVIEW.md); the release-wide walkthrough is open. Broad FR/NFR mappings and unimplemented release scenarios remain planned/partial. TASK-001 retains its separate historical acceptance; retired identifiers retain their history. TC-056 (FR-051) has [TASK-027](../testing/TASK-027_REVIEW.md) evidence, accepted by the owner on 2026-12-08; physical keys and the release origin are open. [TASK-019](../testing/TASK-019_REVIEW.md) lists the evidence of every MVP case.

## Functional coverage

| Requirement | Release | Story | Use case | Component | Planned tests | Executable leaves |
|---|---|---|---|---|---|---|
| FR-001 | MVP | US-001 | UC-001 | CMP-002 | TC-001, TC-038, TC-053 | TASK-022A, TASK-022B, TASK-020 |
| FR-002 | MVP | US-001 | UC-001 | CMP-002, CMP-006 | TC-002, TC-047 | TASK-002, TASK-003 |
| FR-003 | MVP | US-002 | UC-002 | CMP-001, CMP-006 | TC-003, TC-039, TC-053, TC-078 | TASK-004A1, TASK-004A2, TASK-004B, TASK-044 |
| FR-004 | MVP | US-003 | UC-002 | CMP-001, CMP-006 | TC-004, TC-043, TC-078 | TASK-004A2, TASK-004B, TASK-044 |
| FR-005 | MVP | US-008 | UC-007 | CMP-004, CMP-006 | TC-005, TC-047 | TASK-008A, TASK-008B |
| FR-011 | MVP | US-009 | UC-008 | CMP-004 | TC-011, TC-072 | TASK-008A, TASK-008B, TASK-010 |
| FR-012 | MVP | US-009 | UC-008 | CMP-004 | TC-012, TC-035, TC-068 | TASK-002, TASK-008A, TASK-008B |
| FR-014 | MVP | US-009 | UC-008 | CMP-001, CMP-004 | TC-014 | TASK-008B |
| FR-015 | MVP | US-011 | UC-008 | CMP-004, CMP-006 | TC-015, TC-069 | TASK-010 |
| FR-016 | MVP | US-012 | UC-009 | CMP-005 | TC-016 | TASK-011 |
| FR-018 | MVP | US-021 | UC-018 | CMP-005, CMP-006 | TC-018, TC-071 | TASK-029 |
| FR-019 | MVP | US-014 | UC-011 | CMP-005 | TC-019, TC-047 | TASK-002, TASK-013 |
| FR-020 | Later Gemini | US-015 | UC-012 | CMP-007 | TC-020, TC-049 | TASK-015 |
| FR-021 | Later Gemini | US-016 | UC-012 | CMP-007 | TC-021, TC-049 | TASK-015 |
| FR-022 | Later Gemini | US-015 | UC-012 | CMP-007 | TC-022, TC-049 | TASK-015 |
| FR-023 | Later Gemini | US-017 | UC-012 | CMP-007 | TC-023, TC-049 | TASK-015 |
| FR-024 | Later Gemini | US-015, US-016, US-017 | UC-012, UC-017 | CMP-001, CMP-007 | TC-024, TC-036, TC-049 | TASK-014 |
| FR-029 | MVP | US-020 | UC-015 | CMP-010 | TC-029, TC-046, TC-068 | TASK-007A, TASK-007B, TASK-020 |
| FR-030 | MVP | US-020 | UC-015 | CMP-010 | TC-030, TC-034, TC-046, TC-068 | TASK-007A, TASK-007B, TASK-020 |
| FR-031 | MVP | US-020 | UC-016 | CMP-010 | TC-031, TC-058 | TASK-007B |
| FR-032 | MVP | US-001 | UC-001 | CMP-002, CMP-006 | TC-032, TC-040 | TASK-022A, TASK-003, TASK-004A2, TASK-020 |
| FR-033 | MVP | US-022 | UC-019 | CMP-011 | TC-054 | TASK-025B |
| FR-034 | MVP | US-023 | UC-020 | CMP-011 | TC-055, TC-053 | TASK-025A, TASK-025B |
| FR-035 | MVP | US-024 | UC-021 | CMP-011 | TC-057 | TASK-026 |
| FR-036 | MVP | US-025 | UC-022 | CMP-006, CMP-011 | TC-057, TC-058 | TASK-003, TASK-026, TASK-019 |
| FR-037 | MVP | US-026 | UC-023 | CMP-001, CMP-006 | TC-059, TC-053, TC-068, TC-078 | TASK-004A1, TASK-004A2, TASK-044 |
| FR-038 | MVP | US-027 | UC-024 | CMP-012 | TC-060, TC-067 | TASK-028 |
| FR-039 | MVP | US-028 | UC-025 | CMP-004, CMP-012 | TC-061 | TASK-028, TASK-010 |
| FR-040 | MVP | US-029 | UC-026 | CMP-013 | TC-062 | TASK-030 |
| FR-041 | MVP | US-030 | UC-027 | CMP-009 | TC-063 | TASK-032 |
| FR-042 | MVP | US-030 | UC-027 | CMP-014 | TC-064, TC-045 | TASK-033 |
| FR-043 | MVP | US-031 | UC-028 | CMP-004, CMP-009 | TC-066, TC-063 | TASK-031, TASK-032 |
| FR-044 | MVP | US-011, US-031 | UC-008, UC-028 | CMP-004, CMP-006 | TC-069 | TASK-010, TASK-031 |
| FR-045 | MVP | US-024 | UC-021 | CMP-011 | TC-073 | TASK-026, TASK-020 |
| FR-046 | MVP | US-032 | UC-029 | CMP-002 | TC-070 | TASK-023 |
| FR-047 | MVP | US-032 | UC-029 | CMP-002, CMP-010 | TC-044, TC-065 | TASK-024, TASK-020, TASK-021 |
| FR-048 | MVP | US-021 | UC-018 | CMP-005, CMP-006 | TC-071 | TASK-029 |
| FR-049 | MVP | US-026 | UC-023 | CMP-006 | TC-059, TC-067 | TASK-004A2, TASK-004B, TASK-008B |
| FR-050 | MVP | US-009, US-029, US-031 | UC-008, UC-026, UC-028 | CMP-004, CMP-013 | TC-072, TC-062 | TASK-008A, TASK-010, TASK-030, TASK-031 |
| FR-051 | MVP | US-024 | UC-021 | CMP-011 | TC-056 | TASK-027 |
| FR-052 | MVP | US-033 | UC-030 | CMP-001, CMP-006, CMP-012 | TC-075 | TASK-041 |
| FR-053 | MVP | US-034 | UC-031 | CMP-001, CMP-006, CMP-012 | TC-076 | TASK-042 |
| FR-054 | MVP | US-035 | UC-032 | CMP-001, CMP-006 | TC-077 | TASK-043 |
| FR-055 | MVP | US-008 | UC-007 | CMP-004, CMP-006 | TC-079 | TASK-010 |

## Deferred requirements and original traceability

These are the exact original relationships at `5052b5b`, retained as history. They are not current dependencies or implementation claims; surviving task IDs now carry explicitly revised scope in the backlog.

| Requirement | Original story | Original use case | Original component | Original tests | Original WBS / tasks | Current status |
|---|---|---|---|---|---|---|
| FR-006 | US-004 | UC-003 | CMP-003, CMP-006 | TC-006, TC-040, TC-043, TC-047, TC-051, TC-052 | 1.3, 2.2.1, 2.2.2; TASK-003, TASK-005A, TASK-005B | Deferred / superseded for MVP; no completion claim. |
| FR-007 | US-005 | UC-004 | CMP-003, CMP-006 | TC-007, TC-039, TC-047 | 2.2.2; TASK-005B | Deferred / superseded for MVP; no completion claim. |
| FR-008 | US-005 | UC-004 | CMP-003, CMP-005, CMP-006 | TC-008, TC-033, TC-047 | 2.2.2; TASK-005B | Deferred / superseded for MVP; no completion claim. |
| FR-009 | US-006 | UC-005 | CMP-003, CMP-005, CMP-006 | TC-009, TC-033, TC-040, TC-043, TC-050 | 1.3, 2.3; TASK-003, TASK-006 | Deferred / superseded for MVP; no completion claim. |
| FR-010 | US-007 | UC-006 | CMP-003, CMP-005, CMP-006 | TC-010, TC-033, TC-039 | 2.3; TASK-006 | Deferred / superseded for MVP; no completion claim. |
| FR-013 | US-010 | UC-008 | CMP-004 | TC-013, TC-041, TC-042 | 1.2, 3.2; TASK-002, TASK-009 | Deferred / superseded for MVP; no completion claim. |
| FR-017 | US-013 | UC-010 | CMP-003, CMP-005, CMP-006 | TC-017, TC-033, TC-039, TC-040, TC-042, TC-043 | 1.3, 4.2; TASK-003, TASK-012 | Deferred / superseded for MVP; no completion claim. |
| FR-025 | US-018 | UC-013 | CMP-008 | TC-025, TC-045, TC-048 | 6.1; TASK-016 | Deferred / superseded for MVP; no completion claim. |
| FR-026 | US-019 | UC-014 | CMP-008, CMP-009 | TC-026, TC-045, TC-048, TC-050 | 6.2; TASK-017 | Deferred / superseded for MVP; no completion claim. |
| FR-027 | US-019 | UC-014 | CMP-005, CMP-008, CMP-009 | TC-027, TC-045, TC-048, TC-050 | 6.3; TASK-018 | Deferred / superseded for MVP; no completion claim. |
| FR-028 | US-018 | UC-013 | CMP-001, CMP-008, CMP-006 | TC-028, TC-048 | 6.1; TASK-016 | Deferred / superseded for MVP; no completion claim. |

## Non-functional coverage

| Requirement | Components | Planned tests | Responsible executable leaves |
|---|---|---|---|
| NFR-001 | CMP-002, CMP-011 | TC-053, TC-065 | TASK-022A, TASK-026, TASK-020 |
| NFR-002 | CMP-002, CMP-006, CMP-010 | TC-038 | TASK-022B, TASK-003, TASK-020 |
| NFR-003 | CMP-007, CMP-014 | TC-036, TC-049, TC-064 | TASK-033, TASK-014, TASK-015 |
| NFR-004 | CMP-001 | TC-039, TC-053, TC-074 | TASK-022A, TASK-004A1, TASK-034, TASK-019 |
| NFR-005 | CMP-006, CMP-012 | TC-040, TC-067 | TASK-003, TASK-004A2, TASK-028 |
| NFR-006 | CMP-002, CMP-004, CMP-005, CMP-007 | TC-041 | TASK-002, TASK-022B, TASK-014 |
| NFR-007 | CMP-002, CMP-004, CMP-006 | TC-042 | TASK-024, TASK-019, TASK-020 |
| NFR-008 | CMP-005, CMP-006, CMP-012 | TC-043, TC-058, TC-067, TC-071 | TASK-003, TASK-029, TASK-028 |
| NFR-009 | CMP-002, CMP-010 | TC-044 | TASK-024, TASK-020, TASK-021 |
| NFR-010 | CMP-007, CMP-014 | TC-045, TC-064 | TASK-033, TASK-014 |
| NFR-011 | CMP-006, CMP-010 | TC-034, TC-046 | TASK-007A, TASK-007B, TASK-020 |
| NFR-012 | CMP-004, CMP-006, CMP-012 | TC-035, TC-047 | TASK-002, TASK-003, TASK-008A |
| NFR-013 | CMP-006, CMP-011 | TC-054, TC-055, TC-056, TC-057, TC-058 | TASK-025B, TASK-026, TASK-027, TASK-019 |

## Prototype and first-dashboard scope

| Check | Requirement subset | Leaves | Evidence planned |
|---|---|---|---|
| P1-01 | FR-001, FR-032; NFR-001 | TASK-022A | TC-053 |
| P1-02 | FR-034; NFR-013 scoped foundations only | TASK-025A | TC-053 |
| P1-03 | FR-003, FR-037; NFR-004 | TASK-022A, TASK-004A1 | TC-053; TC-039 usability subset |
| P1-04 | FR-003, FR-037; NFR-004, NFR-012 scoped input checks | TASK-004A1 | TC-053; TC-039 usability subset |
| P1-05 | FR-032, FR-037; NFR-005 scoped persistence | TASK-004A1 | TC-053 |
| P1-06 | NFR-004; TC-039, TC-053 | TASK-022A, TASK-025A, TASK-004A1 | TC-053; TC-039 usability subset |

W1-01–W1-04 at M-001A map to TC-068, with TC-034/040/043/046/059/067/072 as applicable. The original M1A-01–M1A-08 profile and TC-051/052 are historical/superseded, not marked passed. A 16-hour prototype proves only its listed synthetic behaviors; full authentication/authorization/Admin MFA/privacy/recovery and deployment remain M-007 gates.

## Business-rule verification and evidence limitations

| Business rule | Status | Planned verification |
|---|---|---|
| BR-001 | Current | TC-002, TC-047 |
| BR-002 | Amended; rounding proposed under OQ-002 | TC-005, TC-011, TC-012, TC-035 |
| BR-003 | Deferred | Deferred original case; see baseline 5052b5b. |
| BR-004 | Deferred | Deferred original case; see baseline 5052b5b. |
| BR-005 | Current | TC-012, TC-014, TC-071 |
| BR-006 | Deferred | Deferred original case; see baseline 5052b5b. |
| BR-007 | Deferred | Deferred original case; see baseline 5052b5b. |
| BR-008 | Superseded by BR-020 | Deferred original case; see baseline 5052b5b. |
| BR-009 | Retained proposal under OQ-002 | TC-019, TC-047 |
| BR-010 | Superseded for MVP by BR-016 and BR-019 | Deferred original case; see baseline 5052b5b. |
| BR-011 | Exactness mandatory; limits proposed under OQ-002 | TC-035, TC-047 |
| BR-012 | Later Gemini | TC-024, TC-036, TC-049 |
| BR-013 | Amended; thresholds proposed under OQ-003 | TC-011, TC-072 |
| BR-014 | Deferred | Deferred original case; see baseline 5052b5b. |
| BR-015 | Deferred | Deferred original case; see baseline 5052b5b. |
| BR-016 | Current; revision details OQ-002 | TC-059, TC-067 |
| BR-017 | Current | TC-060 |
| BR-018 | Current | TC-061, TC-069 |
| BR-019 | Current | TC-066, TC-069 |
| BR-020 | Current | TC-018, TC-071 |
| BR-021 | Current | TC-062 |
| BR-022 | Current (DEC-056) | TC-063, TC-064, TC-066 |
| BR-023 | Current; replay mechanism OQ-007 | TC-040, TC-067, TC-069 |
| BR-024 | Current | TC-054, TC-055, TC-056, TC-057, TC-058, TC-065 |
| BR-025 | Current (DEC-040) | TC-075 |
| BR-026 | Current (DEC-041) | TC-076 |
| BR-027 | Current (DEC-052) | TC-079 |

Full current requirements all have story/use-case/component/test/executable-task coverage. Cross-cutting NFRs need not create duplicate stories. TASK-034 and TC-074 trace the DEC-027 language criterion of NFR-004 and remain unscheduled. Historical TC-037 is superseded and retained only in the test plan. Scoped subset evidence for planned cases is recorded in their test-plan status. Future candidates are not hidden requirements. Tests referencing both SMTP and later Gemini record release-specific scenario subsets. The baseline reference is historical evidence, not permission to restore old product obligations.
