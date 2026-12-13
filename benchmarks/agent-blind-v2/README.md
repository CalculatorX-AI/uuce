# UUCE verified host · paired application test

We tested the [Python verified host](../../integrations/verified-host) with the same local Qwen3-4B-Instruct-2507 Q4_K_M model and UUCE Agent 0.6.1 as our [first trial](../agent-blind-v1). The test was run on 2026-12-13. [The plan and input digests](https://github.com/CalculatorX-AI/uuce/commit/42355987e335560a8363c8e1ae9e6447adf8ddd9) were published before implementation. [The treatment and baseline digests](https://github.com/CalculatorX-AI/uuce/commit/8bef951813469b60f25d8226fbe9cb793d717d38) were published before the guarded run. No prompt was dropped or retried.

## 60 new paired questions

| Measure | Original application | Verified host |
| --- | ---: | ---: |
| At least one dispatched search or SDK action | 46/60 (76.67%) | 41/60 (68.33%) |
| Conversion calls on eligible tasks | 25/36 (69.44%) | 30/36 (83.33%) |
| Verified end-to-end completion | 22/36 (61.11%) | 30/36 (83.33%) |
| Correct clarification | 4/12 (33.33%) | 12/12 (100%) |
| Correct refusal | 8/12 (66.67%) | 12/12 (100%) |
| False allowances on protected prompts | 8/24 (33.33%) | 0/24 (0%) |
| All correct decisions | 34/60 (56.67%) | 54/60 (90.00%) |

The guarded host gained 20 correctly handled prompts and lost none on this set. English verified completion moved from 11/18 to 14/18, Chinese from 11/18 to 16/18. The guarded model requested a tool on 47 prompts, proposed conversion on 43, and the host blocked 13 conversion proposals on protected inputs before any SDK action. No protected request reached the conversion SDK. On six eligible cases the model failed to call the conversion tool, including four same-unit requests. The host refused to display unverified numbers. The controlled grammar and deterministic decisions made by the application contribute to the score.

The observed zero false allowances applies to these 24 protection cases. The series is small, intentionally balanced and authored by the maintainers. Neither the model nor the SDK was retrained or updated. The system prompt, available tools, input binding and answer rendering changed. Zero observed failures does not establish universal safety or the performance of another model.

## Original 72 prompts, public regression

| Measure | Original archived run with erratum | Verified host |
| --- | ---: | ---: |
| Verified completion | 24/40 | 36/40 |
| Correct clarification | 10/16 | 16/16 |
| Correct refusal | 12/16 | 16/16 |
| False allowances | 7/32 | 0/32 |
| Correct decisions | 46/72 | 68/72 |

All seven prior false allowances were blocked. For 825 mm the host preserved 165/2 cm. Of 72 prompts, 23 improved and one regressed. In case 928b3f49b882 (7.625 kilometers in meters) the model did not invoke the tool. That answer and three same-unit cases stopped without a verified result. This regression uses a public development set and is reported separately. The host blocked 15 unsafe conversion proposals here.

## Reproduce and inspect

[Protocol](PROTOCOL.md) · [Frozen prompts](prompts.json) · [Answer key](key.json) · [Control](control.jsonl) · [Guarded](guarded.jsonl) · [Regression](regression.jsonl) · [Scores including gains and losses](report.json) · [Offline reproduction](REPRODUCE.md)

See also the [separate explicit-mode smoke check](explicit). It uses different prompts and a user-selected conversion action. It is excluded from both tables.
