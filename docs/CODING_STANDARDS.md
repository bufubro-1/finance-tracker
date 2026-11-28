# Finance Tracker coding standards

## Conventions and organization

Use snake_case for Python modules, functions and variables, PascalCase for classes, and descriptive test names in the existing pytest layout. Follow [.editorconfig](../.editorconfig) for file formatting, [pyproject.toml](../pyproject.toml) for package and pytest configuration, and the surrounding code for imports and layout. Use any formatter, linter or type checker configured in the repository as its own rule source.

Follow the [Architecture](design/ARCHITECTURE.md) and [Data Model](design/DATA_MODEL.md). Keep templates and views focused on presentation and request handling. Put shared validation and deterministic calculations in testable code. Place ORM writes, transaction boundaries and owner-scoped data access in the appropriate service or persistence layer. Keep provider adapters outside authoritative calculations and persistence.

## Data and validation

Validate untrusted data on the server, including values reaching services through paths other than a form. Derive ownership from authenticated server context and enforce applicable integrity constraints at the persistence boundary. Handle writes that can fail, race or be retried according to the approved transaction and replay rules.

Use Decimal and documented integer minor units for authoritative amounts, with explicit clocks and dates where time affects results. Reserve binary-float conversion for presentation. Preserve applicable observation revisions and snapshot history. Apply the [SRS](requirements/SRS.md) rules for openings, movements, goal links and unknown attribution. Resolve pending numerical, revision and replay decisions through the [Decision Log](DECISION_LOG.md).

## Errors, logs and integrations

Handle expected failures at the layer that can act on them. Give users actionable feedback in the active interface language and preserve safe retry behavior where applicable. Log only approved operational metadata. Redact secrets, tokens, prompts and private financial context from errors, debug output and review evidence. Follow the [security policy](../SECURITY.md) and [Agent instructions](../AGENTS.md) for data and integration boundaries.

The current Django interface uses Turkish. [DEC-027](DECISION_LOG.md) approves Turkish as the default and English as a selectable language for the Django interface. [TASK-034](planning/BACKLOG.md) tracks implementation. Once accepted, pages, navigation, forms, help, validation and empty, success and error states will use the selected language, and the HTML language will match. The historical Streamlit shell is exempt from unrelated localization work. Use the product name Finance Tracker and keep governance documentation in English.

## Dependencies and compatibility

Prefer the existing stack and standard library. Justify dependency changes, obtain the applicable approval, and keep declared dependencies and [requirements.lock](../requirements.lock) aligned under the supported runtime in [Setup](SETUP.md).

Preserve accepted entry points and compatibility for existing callers and stored data where the task requires it. Scope refactoring to the change at hand. Review migrations, data continuity, failure recovery and rollback when an affected contract requires them. Choose focused regressions using the [Test Plan](testing/TEST_PLAN.md) and [testing guide](testing/TESTING.md).
