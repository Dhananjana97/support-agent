# System prompt changelog

Each entry: version, date, what failed in testing, what changed.

| Version | Date | Trigger (failed case) | Change |
|---|---|---|---|
| v1 | 2026-12-06 | — | Initial prompt: role, scope, refusals, accuracy, orders, escalation, security, tone |
| v2 | 2026-12-06 | `test_not_covered_question`: price-match answer was correct but worded "don't say anything… none of them mention it", so the not-covered case was not reliably recognisable | Accuracy rule 2 now requires the exact opening sentence "Our policy documents don't cover that." |
