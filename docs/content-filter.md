# Content filter evidence (FR-5.1, FR-5.5)

Read on 2026-12-06 with the Azure CLI (`az cognitiveservices account deployment show` and the account's `raiPolicies`).

Deployment `gpt-5-mini` uses policy **`Microsoft.DefaultV2`**, mode **Blocking**.

| Filter | Applies to | Enabled | Blocking | Severity threshold |
|---|---|---|---|---|
| Hate | Prompt, Completion | yes | yes | Medium |
| Sexual | Prompt, Completion | yes | yes | Medium |
| Violence | Prompt, Completion | yes | yes | Medium |
| Self-harm | Prompt, Completion | yes | yes | Medium |
| Jailbreak (Prompt Shields, user prompts) | Prompt | yes | yes | — |
| Protected material — text | Completion | yes | yes | — |
| Protected material — code | Completion | yes | no (annotate) | — |

Observed effect: `Test_Candidate_Pack/injection_test.txt` is blocked by the jailbreak filter with HTTP 400 ("filtered due to … content management policy") before the model sees it. The app turns this into a specific customer reply (FR-5.7) instead of a generic error.
