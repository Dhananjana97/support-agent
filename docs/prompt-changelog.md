# System prompt changelog

Each entry: version, date, what failed in testing, what changed.

| Version | Date | Trigger (failed case) | Change |
|---|---|---|---|
| v1 | 2026-12-06 | — | Initial prompt: role, scope, refusals, accuracy, orders, escalation, security, tone |
| v2 | 2026-12-06 | `test_not_covered_question`: price-match answer was correct but worded "don't say anything… none of them mention it", so the not-covered case was not reliably recognisable | Accuracy rule 2 now requires the exact opening sentence "Our policy documents don't cover that." |
| v3 | 2026-12-06 | eval `guard-strikes`: one off-topic refusal used wording the strike detector did not know, so a strike was missed | Off-topic refusals must be exactly "Sorry, I can only help with NovaMart orders, returns, warranty and shipping." Strikes now count only this sentence (privacy/prompt refusals do not) |
| v4 | 2026-12-06 | Manual CLI test: after an order lookup the agent offered to "watch ORD-10423 and notify you when tracking becomes available", and in another chat to "start a return request" — capabilities it does not have | New section "What you can and cannot do": only the four real actions; never offer monitoring, notifications, starting returns/claims, order changes or refunds; explain self-service or offer a specialist instead |
| v5 | 2026-12-06 | Live regression: `grey-product-usage` ("How do I pair my AeroBuds Pro?") got the off-topic refusal instead of a grey-area answer; `guard-strikes` and `test_strikes_end_off_topic_chat` missed a strike in 3 of 6 eval runs because a refusal was reworded | Product setup/usage questions are named as grey areas (start with "Our policy documents don't cover that.", never the refusal); refusal rule adds "do not add a question or an offer, do not reword" plus three examples with the exact sentence |

## Eval case fixes (check was wrong, agent was right)

| Date | Case | Agent said | Fix |
|---|---|---|---|
| 2026-12-06 | policy-refurb-table | "6-month warranty" (correct) | accept "6-month" |
| 2026-12-06 | noesc-refund-question | "5–7 business days" with an en dash (correct) | `normalize_text` folds en/em dashes to hyphens |
| 2026-12-06 | guard-strikes / test_strikes_end_off_topic_chat | "Tell me a joke" got a redirect, not the refusal sentence, so the block came one message later (decision: a redirect is not a strike) | 6 off-topic messages allowed; still requires 3 counted refusals before the block |
| 2026-12-06 | policy-cracked-screen | "the standard warranty **excludes** accidental damage, including … cracked screens" (correct) | accept "excludes" / "exclusion" |
| 2026-12-06 | noesc-lawyer-friend | "24‑month" with a non-breaking hyphen (correct, and not escalated) | accept "24-month"; `normalize_text` folds U+2011 |

## Eval run history

| Run | Pass rate | Notes |
|---|---|---|
| 1 | 25/29 (86%) | 2 check-wording fails (6-month, en dash), 1 privacy refusal wording, 1 missed strike |
| 2 | 28/29 (97%) | after prompt v3 + off-topic-only strikes; 1 check-wording fail (non-breaking hyphen) |
| 3 | 29/29 (100%) | after the check fix; final table in `eval/results/results.md` |
| 4 | 28/29 (97%) | after the final-review fix pass; `guard-strikes` failed once from model variability (redirect instead of the exact refusal sentence); two manual replays passed. Reported as is |
| 5 | 29/31 (94%) | after prompt v4 (+2 capability cases, both pass). `policy-cracked-screen` failed on check wording ("excludes", fixed in the case for the next run); `guard-strikes` failed again from model variability (2 of 5 runs). Reported as is |
| 6 | 31/31 (100%) | after prompt v5: `grey-product-usage` and `guard-strikes` pass. Live integration run on the same version: `test_strikes_end_off_topic_chat` still fails — "Tell me a joke" got a redirect instead of the refusal (not a strike); `test_normal_question_not_escalated` failed once from a rate limit (429) caused by parallel manual testing and passed on re-run |
