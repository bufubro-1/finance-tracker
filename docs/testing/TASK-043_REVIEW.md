# TASK-043 review — In-app notifications

Status: **In review. The owner reviews TASK-042, TASK-043 and TASK-008A together at the end, under DEC-049. Not merged, pushed or tagged.**

## Scope

- Task: [TASK-043](../planning/BACKLOG.md), planned `v0.18.0`, under [DEC-041](../DECISION_LOG.md#dec-041-automatic-recurring-flows-and-notifications) and DEC-049.
- Branch `feat/TASK-043-notifications`, baseline `86a4a19` (tip of [TASK-042](TASK-042_REVIEW.md)).
- Pipeline (DEC-046): Claude orchestrator; implementer Gemini Neon High; reviewer Gemini Hydrogen High in fresh read-only runs, a different model because the work touches ownership and the balance-writing transaction.

## Change summary

| Area | Change |
|---|---|
| Schema | Migration 0009 adds `Notification`: owner, kind, one occurrence, created and read times. PostgreSQL adds a same-owner foreign key, a check that the kind matches the occurrence, and rows whose only change is `read_at`, once. |
| Creation | `resolve_due_occurrences` writes the notification in the transaction that stores the occurrence. Undo writes none; the row then shows "Geri alındı". |
| Page | `/bildirimler/` posts due flows first, then lists 50 per page, newest first, with the flow's name, amount and result as they were. Marking one or all as read uses POST. Marking all stops at the newest row the page showed, so a later one stays unread. |
| Navigation | Fourth User item with an unread count, also given as text for screen readers. The count is read only when that navigation renders, so signed-out and Admin pages never query it. A database lock hides the count instead of failing the page. |
