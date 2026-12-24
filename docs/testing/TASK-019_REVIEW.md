# TASK-019 review — System, privacy and owner verification

Status: **Accepted by the owner on 2026-12-24 with the listed conditions, in the joint review under [DEC-056](../DECISION_LOG.md#dec-056-report-schedule-reminder-email-and-system-verification); independent technical review Approve in round 2. Merged to `main` as `eba2e5e`, with a test fix as `1263929`; `v0.32.0` marks `1263929`, that last merge, after the CI and ARM64 container workflows passed on it.**

This record is no release acceptance. M-007 and TASK-020 stay open.

## Scope

- Task: [TASK-019](../planning/BACKLOG.md), planned `v0.32.0`, FR-036, NFR-004, NFR-007 and NFR-013, and the MVP cases of the [Test Plan](TEST_PLAN.md).
- Branch `feat/TASK-019-system-verification`, baseline `1736d13`, on top of [TASK-033](TASK-033_REVIEW.md).
- Pipeline under DEC-056: Claude orchestrator; the verifier is a Claude Opus subagent that wrote none of the code under test; reviewer a fresh read-only Claude Sonnet subagent.

## Result

54 cases belong to the MVP. For 38 of them the listed tests cover the expected result. 16 have an open part, which needs the server, a real mail provider, a physical key or the owner. TC-074 (English interface) is not counted; it belongs to TASK-034.

Mandatory defects found and fixed:

| Severity | Defect | Fix |
|---|---|---|
| Important | A password reset wrote back an older copy of the User. A suspension made at the same moment was undone. | The reset writes only the password, and only if the User is still active and verified and still has the password hash that the link was checked against. |
| Important | Two parallel uses of one reset link both changed the password. | The same change. The second use sees the page for an invalid link. |
| Important | Making a report took up to 2.5 seconds at the 95th percentile with the NFR-007 fixture; the limit is 1 second. The main screen came close to its limit of 2 seconds. | Pages and reports load only the newest row per account and asset instead of the whole history. The figures are the same: overview, report, history lines and their digests were compared before and after. |
| Important | Error pages and three pages of the password reset lacked `no-store`, so a browser or proxy could keep them. No financial record is on them. | One middleware entry for every response. Static files stay cacheable. |
| Minor | PostgreSQL accepted `NaN` in all seven exact number columns, and negative numbers in two of them. Only direct SQL reached this. | Migration 0019 adds the checks, on PostgreSQL only. |
| Minor | A backup or an export written outside its folder was not ignored by Git. | Three patterns in `.gitignore`. |

No new dependency. Records: TEST_PLAN, RTM status, SRS BR-015 (points to the decided BR-022), SETUP, CURRENT_ARCHITECTURE, BACKLOG, package version 0.32.0.

## Evidence

| Check | Result | Details |
|---|---|---|
| Full suite with `FINANCE_TRACKER_REQUIRE_POSTGRES=1` (PostgreSQL 17) | PASSED | 948 passed on the final code with the fixes of the batch review; 926 before the task. |
| Migration check, `git diff --check` | PASSED | The suite runs the migration check. 0019 also ran backward and forward on PostgreSQL. No whitespace errors. |
| Ownership | PASSED | Every route with an id answers another User's id like a missing one, on PostgreSQL. The routes come from the URL configuration, so a new route with an id in its address fails without a case. Ids inside forms are listed by hand. Pages and export of one User do not change with the records of another. |
| Exact figures | PASSED | One story from the opening to the report on PostgreSQL, compared with figures worked out by hand: 1,512.46, 1,762.71, 1,772.96 and 1,777.63. A transfer and a goal link change no total. The attribution stays unknown until it is confirmed. |
| Atomic writes | PASSED | A failure inside money flow, undo and classified update leaves nothing behind, and the same key works afterwards. |
| Mutations | PASSED | Each new test was shown to fail with the behavior broken, or failed on the old code. |
| Schedule to recovery | PASSED | Covered in parts by the tests of TASK-032 and TASK-033; no single test runs the whole chain. |

The first run of the ARM64 container workflow on the merge failed: the new test of the tracked files calls `git`, and the test image holds no Git checkout on purpose. The test is now skipped there and still runs in the CI test job. No application code changed.

## Response times

`python tests/postgres/measure_workload.py` on a development computer (AMD Ryzen 7 9700X, PostgreSQL 17.12 in a container). **This is no evidence for the Pi.** 10 Users with 10,000 observations, 200 holdings and 20 goals each, 3 parallel sessions with 30 rounds, no network and no browser. The price provider was off, so a visit that starts a price round is not measured. An account has one unit, so 200 holdings are 200 accounts.

| Seconds at the 95th percentile | Before | Now | Limit |
|---|---|---|---|
| All reads | 1.774 | 0.550 | 2.0 |
| All writes | 2.279 | 0.682 | 1.0 |
| Main screen | 1.845 | 0.581 | 2.0 |
| Report creation | 2.454 | 0.714 | 1.0 |
| First visit after a long absence, saves old history points | 2.605 | 2.737 | none, reported only |

## Review rounds

| Round | Reviewer | Outcome |
|---|---|---|
| 1 | Independent review | **Changes requested**, for one Important finding: the first fix of the password reset held a lock while it hashed the password, and on SQLite, the development database, a reset could answer with an error page. Three Minor: no test saw a report lose the second asset of an old account, the sweep covers only ids in the address, and the first visit after a long absence is slow. The first two were fixed; the record states the others. The reviewer compared the overview, history points and reports of 600 random Users between the old and the new code and found no difference. |
| 2 | Independent review of the fixes | **Approve**. One Minor remains: no test notices if the used reset token stays in the session. The token is useless by then, because the password has changed. |
| Batch 1 | Independent review of all three tasks (Claude Opus) | **Changes requested**, for two Important findings: an automatic report saved a history point with an old price (see the [TASK-032 review](TASK-032_REVIEW.md#review-rounds)), and the Test Plan and the table below disagreed about ten cases. Thirteen Minor, mostly wrong or missing statements in SETUP, DATA_MODEL, CURRENT_ARCHITECTURE, WBS and this record. All fixed; the exit code for a report that keeps failing went into the acceptance criteria of TASK-020. |
| Batch 2 | Independent review of the fixes | **Approve**. Two Minor in this record, the missing test names of three rows and the test count, were corrected. |

## Open conditions

- **TASK-020:** Pi measurement (TC-042), deployment and tunnel (TC-044, TC-065), restart of the application and the database (TC-032, TC-040, TC-067), backup schedule, off-device copy, retention, recovery time and recovery point (TC-029, TC-046), client address behind the tunnel (TC-055), backup status on the Admin page (TC-073), the timer of `run_scheduled_jobs`. The Pi is slower: report creation has only 1.4 times its measured time left, so it may exceed the limit there. The first visit after a long absence takes over 2 seconds already here. The next step would be the part that saves history points, which still reads the whole history.
- **Before the first live email:** the provider and sender of OQ-009, then a check with the real server (TC-045, TC-055, TC-064).
- **Owner:** the walkthrough on a desktop and at phone width (TC-039), the export in Excel (TC-031), a physical security key (TC-056), the demonstration of W1-01 to W1-04 (TC-068).
- **Without a Project card:** TASK-046, the choice of record groups and period for the export, is a Must item of the MVP in the Backlog.
- SRS and RTM still call some limits of OQ-002 proposed, although the MVP uses them. Changing these requirement texts needs the owner's authorization.

## Acceptance table

`dj/` is `tests/django` (SQLite), `pg/` is `tests/postgres` (PostgreSQL) and `u/` is `tests/`. A dash means that no part is known to be open.

| Case | Requirements | Evidence | Open |
|---|---|---|---|
| TC-001 | FR-001 | dj/test_release_configuration.py::test_release_contract_never_opens_database_or_loads_providers, ::test_invalid_release_configuration_is_actionable_and_redacted, ::test_logs_never_interpolate_private_messages_or_exception_data | - |
| TC-002 | FR-002 | pg/test_postgres.py::test_currency_lock_service_and_trigger | - |
| TC-003 | FR-003 | dj/test_lifecycle.py::test_rename_failures_duplicate_foreign_stale_archived, ::test_archive_unarchive_round_trip_and_reserved_name; dj/test_history.py::test_different_accounts_make_attribution_unknown | - |
| TC-004 | FR-004 | pg/test_postgres.py::test_referenced_asset_identity_is_locked; dj/test_prices.py::test_cash_plus_priced_holding_and_half_even_per_holding_rounding | - |
| TC-005 | FR-005 | dj/test_prices.py::test_invalid_inputs_replay_conflict_stale_and_busy, ::test_dates_istanbul_midnight_future_isolation_backdating_and_corrections | - |
| TC-011 | FR-011 | dj/test_prices.py::test_missing_price_incomplete_and_zero_quantity_known_zero; dj/test_history.py::test_missing_stale_and_other_currency_endpoints | - |
| TC-012 | FR-012 | dj/test_prices.py::test_cash_plus_priced_holding_and_half_even_per_holding_rounding, ::test_prices_web_flow_ui_accessibility_csrf_and_chart_json_types (liabilities sentence); dj/test_goals.py::test_links_change_no_total_share_or_snapshot | - |
| TC-014 | FR-014 | dj/test_overview.py::test_type_grouping_is_the_default_and_both_groupings_sum_to_the_subtotal, ::test_no_invented_shares_for_zero_or_unknown_portfolios | - |
| TC-015 | FR-015 | dj/test_history.py::test_only_records_and_accounts_of_that_date_count, ::test_changed_records_end_a_confirmation | - |
| TC-016 | FR-016 | dj/test_goals.py::test_target_must_be_positive_exact_and_in_range, ::test_past_deadline_is_saved_and_labelled_overdue, ::test_close_releases_links_and_account_can_join_another_goal | - |
| TC-018 | FR-018 | pg/test_postgres.py::test_goal_links_postgres_integrity_concurrency_and_migration_0014; dj/test_goals.py::test_withdrawal_lowers_progress_and_is_never_blocked, ::test_missing_price_is_incomplete_not_zero, ::test_stale_price_marks_progress | - |
| TC-019 | FR-019 | dj/test_goals.py::test_monthly_saving_rounds_up_over_the_months_left, ::test_a_funded_goal_is_never_overdue, ::test_missing_price_is_incomplete_not_zero | - |
| TC-029 | FR-029 | pg/test_recovery.py::test_backup_during_writes_matches_one_snapshot; dj/test_exports.py::test_no_route_reaches_the_operator_backup; dj/test_recovery_commands.py::test_no_web_route_reaches_recovery | Schedule, off-device copy and retention: TASK-020 |
| TC-030 | FR-030 | pg/test_recovery.py::test_rehearsal_brings_back_what_each_user_sees_and_no_old_access, ::test_restore_needs_exact_confirmation_and_stopped_writers, ::test_bad_candidates_are_rejected_and_live_stays; pg/test_recovery.py::test_schedules_stay_paused_after_a_restore_and_its_undo | - |
| TC-031 | FR-031 | dj/test_exports.py::test_archive_holds_only_the_owners_rows, ::test_no_secret_or_replay_field_is_exported, ::test_formula_text_is_neutralised_in_every_text_column | The owner opens the files in Excel. An earlier check used LibreOffice. |
| TC-032 | FR-032 | dj/test_accounts.py::test_saved_accounts_survive_application_restart; pg/test_postgres.py::test_failure_after_partial_write_rolls_back_and_does_not_consume_key; u/test_finance_rules.py::test_module_imports_without_django_or_other_frameworks | Restart of the application and database processes on PostgreSQL: TASK-020 |
| TC-034 | FR-030, NFR-011 | pg/test_recovery.py::test_bad_candidates_are_rejected_and_live_stays | - |
| TC-035 | FR-012, NFR-012 | u/test_finance_rules.py::test_decimal_sum_is_exact_not_binary_float, ::test_half_even_per_holding, ::test_money_rejects_excess_fraction_digits_without_rounding, ::test_inputs_reject_floats_bools_nonfinite_and_negatives; pg/test_postgres.py::test_holding_quantity_round_trips_exactly_as_numeric (PG persistence) | - |
| TC-038 | FR-001, FR-031, NFR-002 | dj/test_release_configuration.py::test_logs_never_interpolate_private_messages_or_exception_data; dj/test_exports.py::test_no_secret_or_replay_field_is_exported; pg/test_recovery.py::test_secrets_stay_out_of_output_errors_and_arguments; dj/test_packaging.py::test_no_database_backup_key_or_private_file_is_tracked; dj/test_release_configuration.py::test_requests_leave_no_name_amount_address_or_token_in_the_log | - |
| TC-039 | FR-003, FR-037, NFR-004 | markup only (dj/test_accounts.py etc.); browser checks exist only as review-record notes, not counted | Release-wide walkthrough by the owner on a desktop and at phone width |
| TC-040 | FR-037, FR-038, FR-049, NFR-005, FR-032 | pg/test_postgres.py::test_failure_after_partial_write_rolls_back_and_does_not_consume_key (PG, balances only); dj/test_accounts.py::test_atomic_failure_rolls_back_guard_settings_and_opening; dj/test_notifications.py::test_notification_creation_rollback_undo_and_frozen_snapshot (recurring path); pg/test_system.py::test_money_flow_undo_and_classified_update_are_all_or_nothing | Restart of the PostgreSQL process: TASK-020 |
| TC-041 | FR-012, FR-019, FR-039, NFR-006 | u/test_finance_rules.py::test_module_imports_without_django_or_other_frameworks, ::test_attribution_requires_both_flags, ::test_opportunities_formula, ::test_local_date_across_midnight_istanbul | - |
| TC-042 | NFR-007 | pg/measure_workload.py (a script), numbers under Response times | Measurement on the Pi: TASK-020 |
| TC-043 | FR-036, FR-037, FR-048, NFR-008, FR-004 | pg/test_postgres.py::test_holdings_same_owner_keys_and_append_only, ::test_savings_movements_same_owner_checks_and_append_only, ::test_migrate_from_zero_has_database_level_integrity, ::test_goal_links_postgres_integrity_concurrency_and_migration_0014 (all PG); pg/test_system.py::test_the_database_refuses_nonfinite_and_negative_numbers_in_every_numeric_column | - |
| TC-044 | FR-047, NFR-009 | none | Whole case: TASK-020 |
| TC-045 | FR-042, FR-043, FR-024, NFR-010 | dj/test_reminders.py::test_a_certain_failure_is_failed_and_an_unclear_one_is_uncertain, ::test_only_a_real_refusal_of_the_message_is_certain, ::test_an_smtp_fault_never_touches_the_reports | Real mail server: before the first live send. Gemini part: later release |
| TC-046 | FR-029, FR-030, NFR-011 | pg/test_recovery.py::test_backup_during_writes_matches_one_snapshot, ::test_rehearsal_brings_back_what_each_user_sees_and_no_old_access; pg/test_recovery.py::test_schedules_stay_paused_after_a_restore_and_its_undo, ::test_an_old_reminder_does_not_return_with_a_backup | Recovery time and recovery point: TASK-020 |
| TC-047 | FR-002, FR-005, FR-019, NFR-012 | u/test_finance_rules.py::test_inputs_reject_floats_bools_nonfinite_and_negatives, ::test_money_rejects_excess_fraction_digits_without_rounding, ::test_deadline_today_is_one_opportunity; dj/test_goals.py::test_target_must_be_positive_exact_and_in_range, ::test_a_funded_goal_is_never_overdue, ::test_deadline_today_is_not_overdue; pg/test_postgres.py::test_update_replay_versions_ownership_and_boundary (future date, 64-bit; PG) | - |
| TC-053 | FR-001, FR-003, FR-034, FR-037, NFR-004, NFR-001 | dj/test_prototype_startup.py::test_actual_loopback_startup_and_static_assets; dj/test_accounts.py::test_saved_accounts_survive_application_restart | - |
| TC-054 | FR-033, NFR-013 | dj/test_invitations.py::test_valid_invitation_enrolls_the_intended_email_exactly_once, ::test_unusable_invitations_share_one_generic_error, ::test_no_public_signup, ::test_commands_print_the_link_once_and_never_store_or_log_the_token; pg/test_system.py::test_one_invitation_makes_one_user_under_two_parallel_acceptances | - |
| TC-055 | FR-034, NFR-013 | dj/test_authentication.py::test_suspension_deletes_sessions_and_blocks_login, ::test_password_reset_is_single_use_and_kills_old_sessions, ::test_password_reset_mails_only_verified_active_addresses_with_one_response, ::test_login_throttle_blocks_even_correct_password_until_window_ends; dj/test_release_configuration.py::test_release_https_and_cookies_using_isolated_development_storage; dj/test_mfa.py::test_no_other_path_signs_an_admin_in; pg/test_system.py::test_one_reset_link_changes_the_password_once_under_two_parallel_uses, ::test_a_password_reset_does_not_undo_a_suspension, ::test_parallel_failed_logins_never_pass_the_limit | Real mail delivery and the client address behind the tunnel: TASK-020 |
| TC-056 | FR-051, NFR-013 | dj/test_mfa.py::test_password_alone_authenticates_no_admin, ::test_reset_admin_mfa_ends_sessions_and_recovers_without_finance, ::test_no_other_path_signs_an_admin_in; dj/test_mfa.py::test_a_key_of_another_user_counts_nowhere | A physical key and the release origin: owner, TASK-020 |
| TC-057 | FR-035, FR-036, NFR-013 | dj/test_admin.py::test_every_route_denies_by_default (fails when a new route is unclassified), ::test_admin_administers_membership_with_sanitized_pages, ::test_forged_owner_and_role_fields_on_financial_form_are_ignored; pg/test_system.py::test_every_route_with_an_id_treats_a_foreign_record_like_a_missing_one | - |
| TC-058 | FR-036, NFR-008, FR-031, NFR-013 | pg/test_postgres.py::test_holdings_same_owner_keys_and_append_only, ::test_history_is_append_only_same_owner_and_migration_0012_reapplies, ::test_reports_are_append_only_same_owner_and_migration_0016_reapplies (PG); pg/test_system.py::test_every_route_with_an_id_treats_a_foreign_record_like_a_missing_one, ::test_an_id_inside_a_form_or_address_reaches_only_the_owners_records, ::test_no_page_or_export_of_a_user_changes_with_another_users_records | - |
| TC-059 | FR-037, FR-049 | dj/test_movements.py::test_opening_balance_is_not_a_contribution; dj/test_holdings.py::test_open_holding_makes_the_total_incomplete_until_closed; pg/test_postgres.py::test_update_replay_versions_ownership_and_boundary (revision keeps original; PG); pg/test_system.py::test_figures_worked_out_by_hand_hold_from_the_opening_to_the_report | - |
| TC-060 | FR-038 | dj/test_movements.py::test_tc060_contribution_withdrawal_internal_and_unknown_attribution; pg/test_postgres.py::test_savings_movements_same_owner_checks_and_append_only; pg/test_system.py::test_figures_worked_out_by_hand_hold_from_the_opening_to_the_report | - |
| TC-061 | FR-039 | dj/test_history.py::test_example_residual_is_known_only_after_confirmation, ::test_different_accounts_make_attribution_unknown, ::test_missing_stale_and_other_currency_endpoints, ::test_changed_records_end_a_confirmation, ::test_contributions_in_another_unit_use_the_price_of_their_date (SQLite; the case is calculation, so PostgreSQL is not needed); partial PG: pg/test_postgres.py::test_history_is_append_only_same_owner_and_migration_0012_reapplies (residual 0 only); pg/test_system.py::test_figures_worked_out_by_hand_hold_from_the_opening_to_the_report | - |
| TC-062 | FR-040, FR-050 | dj/test_profile.py::test_blank_is_unknown_and_zero_is_known, ::test_viewing_never_changes_the_review_date, ::test_saving_the_same_values_reviews_again, ::test_profile_changes_no_total_goal_movement_or_snapshot; dj/test_reports.py::test_the_report_leaves_the_profile_out | - |
| TC-063 | FR-041, FR-043 | dj/test_schedule.py::test_the_due_report_is_made_once and the rest of that file; dj/test_reminders.py::test_an_smtp_fault_never_touches_the_reports; pg/test_postgres.py (parallel runs) | - |
| TC-064 | FR-042, NFR-003, NFR-010 | dj/test_reminders.py::test_the_mail_is_generic_and_goes_to_the_owner_only and the rest of that file | Real mail server: before the first live send |
| TC-065 | FR-047, NFR-001 | dj/test_release_configuration.py::test_release_https_and_cookies_using_isolated_development_storage | Compose ports, database reachability, tunnel and proxy client address: TASK-020 |
| TC-066 | FR-043 | dj/test_reports.py::test_report_exists_without_fresh_data_or_profile, ::test_missing_balance_is_unknown_and_named, ::test_saved_report_never_changes, ::test_regeneration_after_a_correction_adds_a_revision, ::test_reports_are_private_to_their_owner; dj/test_reminders.py::test_an_smtp_fault_never_touches_the_reports | - |
| TC-067 | FR-038, FR-049, NFR-005, NFR-008 | pg/test_postgres.py::test_concurrent_same_key_same_payload_commits_once, ::test_concurrent_same_key_changed_payload_and_stale_versions, ::test_concurrent_money_flow_and_undo_serialize_with_exact_version_and_replay, ::test_update_replay_versions_ownership_and_boundary (all PG) | Restart of the PostgreSQL process between retries: TASK-020 |
| TC-068 | FR-011, FR-012, FR-029, FR-030, FR-037 | parts: pg/test_recovery.py::test_rehearsal_brings_back_what_each_user_sees_and_no_old_access; dj/test_prices.py::test_cash_plus_priced_holding_and_half_even_per_holding_rounding; pg/test_system.py::test_figures_worked_out_by_hand_hold_from_the_opening_to_the_report | Demonstration of W1-01 to W1-04 by the owner |
| TC-069 | FR-015, FR-044 | pg/test_postgres.py::test_a_commit_between_two_queries_of_a_capture_cannot_mix_versions, ::test_a_commit_between_two_queries_of_a_report_cannot_mix_versions; dj/test_history.py::test_only_records_and_accounts_of_that_date_count; dj/test_reports.py::test_saved_report_never_changes | - |
| TC-070 | FR-046 | no test; .github/workflows/ci.yml runs pytest with FINANCE_TRACKER_REQUIRE_POSTGRES=1 | - |
| TC-071 | FR-018, FR-048, NFR-008 | pg/test_postgres.py::test_goal_links_postgres_integrity_concurrency_and_migration_0014 (PG race); dj/test_goals.py::test_withdrawal_lowers_progress_and_is_never_blocked, ::test_close_releases_links_and_account_can_join_another_goal | - |
| TC-072 | FR-050, FR-011 | dj/test_prices.py::test_stale_threshold_7_vs_8_days_and_viewing_writes_nothing; dj/test_history.py::test_missing_stale_and_other_currency_endpoints; dj/test_profile.py::test_viewing_never_changes_the_review_date; dj/test_reports.py::test_pending_point_still_gives_a_warned_value | - |
| TC-073 | FR-045 | dj/test_admin.py::test_admin_administers_membership_with_sanitized_pages (SQLite; names and amounts seeded, DB error redacted); dj/test_admin.py (counts of schedules, failed reports and reminders) | Backup status is a fixed text: TASK-020 |
| TC-075 | FR-052 | dj/test_money_flow.py::test_money_flow_add_withdraw_counts_and_net_contributions, ::test_money_flow_rejects_unknown_future_archived_foreign_and_staff, ::test_web_account_page_money_flow_undo_links_and_removed_guncelle, ::test_money_flow_replay_conflict_stale_excess_and_validation; pg/test_postgres.py::test_concurrent_money_flow_and_undo_serialize_with_exact_version_and_replay | - |
| TC-076 | FR-053 | dj/test_recurring.py::test_recurring_schedules_timezone_start_dates_and_late_opening, ::test_recurring_same_date_inflow_before_outflow_and_manual_same_day, ::test_recurring_all_failure_codes_not_retried_and_lock_error_retries, ::test_recurring_edit_stop_archive_unarchive_replay_and_units, ::test_recurring_undo_variants_and_net_contributions; dj/test_history.py::test_absence_over_two_month_ends_with_a_weekly_flow, ::test_a_withdrawn_flow_inside_only_one_point_keeps_attribution_unknown; pg/test_postgres.py::test_concurrent_recurring_resolution_posts_once | - |
| TC-077 | FR-054 | dj/test_notifications.py::test_notification_isolation_marking_locking_and_validation, ::test_notifications_web_flow_security_badge_and_escaping, ::test_notification_creation_rollback_undo_and_frozen_snapshot | - |
| TC-078 | FR-003, FR-004, FR-037 | dj/test_single_unit_and_onboarding.py::test_each_unit_opens_with_exact_precision_and_default_usd_settings, ::test_service_refusals_enforce_single_unit_and_write_nothing, ::test_onboarding_login_redirect_skip_save_replay_isolation_and_permissions; pg/test_postgres.py::test_single_unit_triggers_enforce_unit_immutability_and_matching_writes, ::test_holdings_same_owner_keys_and_append_only | - |
| TC-079 | FR-055, FR-005 | dj/test_fetched_prices.py::test_a_rate_is_only_ever_saved_under_its_own_date, ::test_interval_and_force_floor_edges_also_after_a_failure; u/test_price_provider.py::test_exact_rates_and_a_request_that_carries_only_codes_and_dates | - |
