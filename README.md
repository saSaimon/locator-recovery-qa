# Locator Recovery QA

A clean-room browser automation reliability laboratory for a fictional
case-management application, QueueCare. It demonstrates safe recovery when
a recorded/scriptless locator becomes stale. It is **not** an employer's
automation platform or proprietary product, and it is not a claim that an AI
can safely infer arbitrary destructive actions.

## What it demonstrates

A naive recorder retains one test ID. After a UI revision that ID may disappear,
move to a different record, or refer to a different business action. The
recovery layer instead evaluates exact accessible button names (including
explicitly approved aliases), unique row context, action/record bindings, and
the authoritative record revision and workflow permission. It refuses to
guess when a candidate is ambiguous, disabled, missing, untrusted, or stale.

The lab deliberately mutates synthetic DOM fixtures: missing/renamed test IDs,
accessible icon labels, nesting changes, valid legacy IDs on the wrong record
or action, duplicate semantic candidates, hidden clones, missing/duplicate row
identity, incorrect versions and untrusted action bindings.

```mermaid
flowchart LR
  A[Requested record + exact intent] --> B[Read authoritative state / role]
  B -->|Denied| R[Abstain]
  B -->|Allowed| C[Unique bound DOM row and revision]
  C --> D[Exact accessible semantic candidates]
  D -->|Not unique / unsafe| R
  D -->|Trusted| E[Outgoing POST identity guard]
  E -->|Wrong intent / record / version| R
  E --> F[Server authorization + revision + transition]
  F --> G[Independent persisted SQLite oracle and event audit]
```

The final outgoing-request guard is important: a DOM can be rebound **after**
the locator's attributes are checked. Only a request matching the authorized
action, record and revision may reach the service. The service separately
enforces actor role, tenant ownership, current state, and optimistic revision
checks. No fallback uses fuzzy confidence alone.

## Logical case inventory

`tests/cases.json` has **260 unique logical scenarios**, each with independently
reported ID, target action, fixture variant, context, expected guard decision and
risk. There are four real workflow intents (approve, request review, close,
reopen), each with its own legal transition. Four authorization/state contexts
(eligible manager, wrong-state manager, foreign tenant, viewer) are crossed with
15 distinct DOM alternatives to verify safety invariants regardless of UI drift.

| Risk group | Logical cases |
| --- | ---: |
| 15 DOM variants × 4 different workflow actions × 4 access/state contexts | 240 |
| Server-side race: stale revision, state changed, actor role revoked × 4 actions | 12 |
| Client-side race: DOM record or intent rebound after selection × 4 actions | 8 |
| **Total** | **260** |

These are separate case inputs with actual browser execution, not browser
multipliers, artificial retries, or an assertion count. Negative cases validate
zero unintended writes and unchanged audit. Race cases simulate an intervening
actor update and compare against the independent post-race oracle.

## Run

Requires Node 22+ and Python 3.10+ on macOS/Linux. The launcher creates one
fresh disposable SQLite database and a loopback process per execution; it
refuses an occupied port and terminates only its own service. No network
request is sent to a real or third-party target. Two Playwright workers maximum.

```sh
npm ci
npm run typecheck
# Linux / bundled Chromium:
npx playwright install --with-deps chromium
# macOS uses installed Google Chrome by default if available.
npm test -- --port 8792 --out runs/final
# Fast representative local smoke:
npm test -- --port 8792 --out runs/smoke --grep 'LR-(001|021|025|029|057|241|253|254)'
python3 publish_evidence.py --run runs/final --out evidence/public
```

The runner creates original Playwright HTML, JUnit, JSON and failure traces in
the ignored run directory. Every test attaches the actual recovery decision,
legacy locator observation, browser mutation-attempt count, and independent
before/after persisted SQLite state and action events. Public evidence is derived
from those test records and sanitized for local paths. The original framework
tests must run before the exporter can produce evidence.

## Decision language

- `APPLIED_PRIMARY`: original locator passes all safety checks, exactly one legal transition persists.
- `APPLIED_RECOVERY`: original locator unavailable/unsafe; exactly one semantically and contextually bound alternative is used.
- `ABSTAIN_*`: no browser mutation attempt. This is an expected pass in negative safety tests, never counted as successful recovery.
- `BLOCKED_OUTGOING`: a browser mutation was attempted after controlled DOM rebinding; outgoing identity check blocked the request before the service.
- `SERVER_REJECTED`: the server rejected a stale or unauthorized transition after controlled race injection; no automation action persists.
- Framework failure: any observed decision, network mutation count, persisted record or event deviates from the expected assertion.

A legacy-locator probe is read-only; it measures stale/unsafe binding exposure,
not an executed naive baseline. Controlled DOM failures and authorization
contexts are known injected fixtures, not discoveries in a production system.
No LLM is required; recovery and abstention are deterministic. The lab
does not claim AI-generated selector success, production hardening, or native
mobile testing.

## Proof

[Actual run report](evidence/public/index.html) · [Case-level CSV](evidence/public/case-results.csv) · [Machine-readable evidence](evidence/public/report.json) · [Sanitized JUnit](evidence/public/junit.xml).

GitHub Actions runs the full 260-case Chromium suite and uploads original
framework reports. Hosted CI success is only claimed after a hosted run
actually completes. Synthetic fixture control and oracle endpoints must
never be exposed in a production deployment.
