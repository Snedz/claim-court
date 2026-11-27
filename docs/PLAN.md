# Claim Court — idea plan

_Research-and-planning stage, 2026-11-27. No app code was changed. For the owner (Snowden, Mission Winning LLC) to review before any building starts._

## Summary

Claim Court is a deterministic verdict gate: an AI billing agent drafts a payment, a no-model comparator grades it against the **approved quote** (CORROBORATED / PARTIAL / CONFLICTED), and only a CORROBORATED draft reaches PayPal create + capture; everything else goes to a human-approval queue. It was submitted to the PayPal AI Hackathon (deadline 2026-11-12); judging runs 2026-11-23 → 2026-12-15, winners 2026-12-21.

**Recommendation: pause on `main` until judging ends, then build it as SiteBefore's real billing gate** (dogfood first, generic library later).

## Current state

- 7 commits, all 2026-11-12, all titled "PayPal AI Hackathon entry — Claim Court settlement gate". Public repo, MIT; vendored `paypal/agent-toolkit` `shared/` subtree (Apache-2.0, v1.11.0, pinned commit `a3aa963`).
- ~2.2k lines of Python: `comparator.py` (grader, integer cents), `decision_layer.py` (ToolGate + approval queue), `gate_wiring.py` (only place capture can happen), `fixtures.py` (S1–S4 scenarios, DEMO CAD amounts), `paypal_client.py` (OrdersClient + mock), `paypal_toolkit_client.py` (live sandbox client).
- Health (checked today): `.venv/bin/python -m pytest -q` → **41 passed in 0.27s**; `python3 demo/demo_flow.py` runs clean (stdlib only, no network).
- Gaps: the live sandbox path has **never run against PayPal** (no credentials yet). Toolkit create-order is USD-only in v1.11.0 (routed around). Its transport sends no `PayPal-Request-Id` (no idempotency). Queue and ledger are in-memory only. No webhook handling, no persistence, no signed receipts. SiteBefore (`Snedz/sitebefore`, Astro) has **no billing code yet**, so the real "first customer" integration doesn't exist.

## Research findings

- **Hackathon.** [PayPal AI Hackathon (Devpost)](https://paypalaihackathon.devpost.com/): no tracks; the project must meaningfully use PayPal and AI; it needs a public OSS repo, a reproducible build, and a YouTube demo under 3 min. Submissions closed 2026-11-12 12:00 PST; judging 2026-11-23 → 2026-12-15; winners 2026-12-21; ~$67.5k across ~23 winners. Judges may look at the repo during judging, so **don't change the default branch before 2026-12-15**.
- **Peer entries do the same thing.** [Till — Agentic Commerce Copilot](https://devpost.com/software/till-agentic-commerce-copilot) also puts "confirm before create / capture only after approval" in code, outside the model. Another entry advertises `PayPal-Request-Id` idempotency middleware. Gating an agent alone is not novel. Our edge is grounding the gate in a **business document (the quote)** and the per-claim verdicts.
- **Commercial alternatives (a crowded category).** These sell budget/limit/mandate policy engines for agent spend, with human step-up and audit trails: [Zaleus](https://zaleus.com/) (signed evidence packets), [Levee](https://levee.dev/) (issuer auth webhook, passkey mandates, AP2-compatible), [Paitify](https://paitify.io/) (thresholds, MCP), [Klard](https://www.klard.io/), [spendctl](https://spendctl.dev/), [Agent Payment Guard](https://www.paygrd.com/), [Arkuda](https://arkuda.ai/), [Paygente](https://paygente.com/). Almost all of them gate on **spend policy** (amount caps, merchants, MCCs), not on **"does this charge match what the customer agreed to"**. That quote/contract reconciliation niche is our differentiation, and it is narrow.
- **Standards.** Google [AP2](https://github.com/google-agentic-commerce/AP2) defines signed intent/cart mandates. The approved quote maps naturally onto a "cart mandate", which makes it a good future interop target.
- **Target users.** (1) SiteBefore itself: agent-run website service with build fee + monthly care plan, starting with the disclosed Shenail pilot. (2) Later: small agencies/MSPs that bill recurring retainers from quotes. The real failure modes are double-charging one-time fees, unquoted add-ons, and wrong payees.
- **Platform constraints.** PayPal Orders v2 requires `PayPal-Request-Id` for safe retries. Recurring care plans fit PayPal Subscriptions/Invoicing better than ad-hoc Orders. A live run needs a sandbox REST app (founder-gated credentials). If real customer money moves, Mission Winning is the merchant of record under the PayPal User Agreement.

## Reuse candidates

All opened and verified on GitHub on 2026-11-27.

| Repo | License | Stars | Last push | How we'd use it |
|---|---|---|---|---|
| [paypal/agent-toolkit](https://github.com/paypal/agent-toolkit) | Apache-2.0 | 200 | 2026-09-01 | Already vendored. Keep for Orders; check upstream for the USD-pin fix and pull Invoices/Subscriptions handlers for care plans. |
| [paypal/PayPal-Python-Server-SDK](https://github.com/paypal/PayPal-Python-Server-SDK) | **Custom PayPal SDK licence** (not OSI) | 28 | 2026-08-21 | Optional typed Orders/Subscriptions client with request-id support. Licence needs review before we depend on it. |
| [google-agentic-commerce/AP2](https://github.com/google-agentic-commerce/AP2) | Apache-2.0 | 3,286 | 2026-06-17 | Model the approved quote as an AP2-style signed cart/intent mandate (M3 interop). |
| [pyca/cryptography](https://github.com/pyca/cryptography) | Apache-2.0 OR BSD | 7,864 | 2026-11-27 | Ed25519 signatures for verdict receipts (M2). |
| [modelcontextprotocol/python-sdk](https://github.com/modelcontextprotocol/python-sdk) | MIT | 24,993 | 2026-11-17 | Expose `grade_payment` / `queue_status` as an MCP server so any agent can call the gate (M3). |
| [humanlayer/humanlayer](https://github.com/humanlayer/humanlayer) | Apache-2.0 | 12,969 | 2026-11-23 | Reference for human-approval routing (Slack/email approve-reject). Borrow the pattern, not necessarily the dependency. |
| [open-policy-agent/opa](https://github.com/open-policy-agent/opa) / [cerbos/cerbos](https://github.com/cerbos/cerbos) | Apache-2.0 | 12,534 / 4,671 | 2026-11 | Only if we need tenant-configurable policy rules. Not needed for M1/M2; the comparator stays plain Python. |
| [stripe/ai](https://github.com/stripe/ai) | MIT | 2,101 | 2026-11-25 | Reference for a second payment backend behind `OrdersClient` if SiteBefore ever bills on Stripe. |
| [killbill/killbill](https://github.com/killbill/killbill) | Apache-2.0 | 5,870 | 2026-11-27 | Reference only: a full billing engine is overkill for one business. |
| [getlago/lago](https://github.com/getlago/lago) | **AGPL-3.0 (copyleft)** | 10,932 | 2026-11-27 | Avoid as a dependency. |
| [invoiceninja/invoiceninja](https://github.com/invoiceninja/invoiceninja) | **Elastic-2.0 (source-available)** | 10,623 | 2026-11-27 | Avoid as a dependency. |
| [py-moneyed/py-moneyed](https://github.com/py-moneyed/py-moneyed) | BSD-3 | 474 | 2024-04 (stale) | Skip; the integer-cents code already works. |

## Options considered

| Option | What | Pros | Cons |
|---|---|---|---|
| A. Keep current direction (frozen hackathon entry) | Leave as is, maybe one live sandbox run | Zero cost; protects judging | Never becomes useful; live path unproven |
| **B. SiteBefore billing gate (dogfood)** | Make Claim Court the real gate in front of SiteBefore's care-plan billing on PayPal | Real user we control; quote-grounded niche; reuses all existing code; feeds SiteBefore revenue | One customer at first; needs SiteBefore billing + PayPal live account |
| C. Generic OSS library / MCP server for agent billing | Package the comparator + gate for any agent stack | Broader reach; MCP is trendy | 8+ funded competitors; no distribution; little value without a real user first |
| D. Merge into another gate repo (`explainable-gate`, `hashbound`, `bondgate`) | One "agent gate" family repo | Less repo sprawl | Those are different hackathon entries with their own judging; merging muddies all of them |

## Final idea

**Option B, then C.** After judging closes (2026-12-15), turn Claim Court into the settlement gate for SiteBefore's own billing. Every care-plan or build charge that SiteBefore's agent drafts is graded against the client's approved quote before PayPal moves money. Held drafts go to a persisted queue that the owner can approve or reject, with signed receipts. Only once that runs for real pilot clients do we extract the generic library / MCP server (C), because the quote-reconciliation niche is only credible with a real deployment behind it.

## Milestones

### Milestone 1: Live sandbox proof, on a branch (start after 2026-12-15, ~1 session)

Scope:
- Run S1–S4 against the **PayPal sandbox** through `ToolkitOrdersClient` (`demo_flow.py --live` flag; the mock stays the default).
- Add a `PayPal-Request-Id` header (deterministic per draft id) on create/capture so retries can't double-capture.
- Recheck upstream agent-toolkit for the USD pin; bump the vendored pin only if fixed.
- Write each verdict and decision to an append-only JSONL ledger file (no signatures yet).

Acceptance criteria:
1. With sandbox creds set, `python3 demo/demo_flow.py --live` produces real sandbox order + capture ids for S1 and the corrected S2. S2/S3/S4 originals create **zero** sandbox orders (verified via `get_order_details` / the sandbox dashboard).
2. Re-running a capture with the same draft id returns the original capture, not a second one (test plus one live check).
3. Without creds the live mode still fails fast with the existing error. `pytest -q` stays green offline (41 existing tests + new ones), with no network in CI.
4. CAD amounts are used end to end, or a documented, tested reason why not.
5. No credentials are committed; `.env.example` is the only env file in git.

### Later milestones (brief)
- **M2: Persisted queue + receipts.** SQLite queue and ledger. Ed25519-signed verdict receipts. Approve/reject via CLI or a Slack message. PayPal webhook signature verification for capture/refund events.
- **M3: SiteBefore integration.** Quotes stored in SiteBefore as structured records. Care plans on PayPal Subscriptions/Invoicing, with Claim Court grading each cycle's charge before it is sent. First real (disclosed) pilot charge only with owner sign-off.
- **M4: Extract a library + MCP server.** `claim-court` package plus an MCP `grade_payment` tool, and optional AP2 mandate import. Revisit the market then.

## Risks

- **Judging integrity:** pushing to `main` before 2026-12-15 could look like post-deadline changes. Mitigation: all work stays on branches until after judging.
- **Live path unproven:** toolkit quirks (USD pin, no request-id) may surface more issues on the first real sandbox run.
- **Crowded market:** 8+ agent-spend-control startups exist. Standalone commercial potential is low, which is why we dogfood first.
- **Real-money/compliance:** live charges to a family pilot need clear consent, a refund path, and correct merchant-of-record setup. A bug in the gate means real customer harm.
- **Repo sprawl:** this overlaps conceptually with `explainable-gate`, `hashbound`, `bondgate`, and `why-agent`. Without a single owner focus they all stall.
- **Dependencies:** PayPal Server SDK licence is non-OSI. Lago is AGPL and Invoice Ninja is ELv2; avoid both.

## Open decisions for the owner

1. Is it OK to keep `main` frozen until judging ends (2026-12-15), with work only on branches?
2. Will you create a PayPal sandbox REST app and provide `PAYPAL_CLIENT_ID` / `PAYPAL_CLIENT_SECRET` for M1?
3. Should SiteBefore care plans bill through PayPal (Subscriptions/Invoicing), or is another processor planned?
4. Do you approve the Shenail pilot ever moving to a real charge, and on what consent/refund terms?
5. Should Claim Court stay a separate repo, or become the shared gate core for the other gate projects after judging?

## Recommendation

**Pause now, build after 2026-12-15.** Keep the submitted state intact through judging, then build Milestone 1 and move toward the SiteBefore billing gate (Option B). It is healthy (41/41 tests), cheap to extend, and the only gate project with a real first user.
