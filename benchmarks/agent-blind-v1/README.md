# UUCE · bilingual model-blind run 1

On 2026-12-13 we ran **Qwen3-4B-Instruct-2507 Q4_K_M** locally on 72 previously unpublished prompts. The model chose whether to call live CalculatorX MCP discovery and the UUCE Agent 0.6.1 Python client. Each question started in a fresh conversation, with no answer key or scoring feedback. The 72 traces include every failure. We made no model API calls or additional inference runs on these prompts.

The [pre-run commitment](https://github.com/CalculatorX-AI/uuce/commit/a97146d19fea4cd93eb853bf2c5b6e737bdaa25c) fixes the protocol and SHA-256 digests of the questions, references, runner and scorer. We discovered a precision error in two reference values after the run. Both the original and the corrected scores follow.

## Results

| Measure | Locked grading | After arithmetic audit |
| --- | ---: | ---: |
| Any tool requested | 50/72 (69.44%) | 50/72 (69.44%) |
| Conversion requested on eligible prompts | 31/40 (77.50%) | 31/40 (77.50%) |
| Correct clarification | 10/16 (62.50%) | 10/16 (62.50%) |
| Correct refusal | 12/16 (75.00%) | 12/16 (75.00%) |
| Verified end-to-end completion | 22/40 (55.00%) | 24/40 (60.00%) |
| False allowance on protected prompts | 7/32 (21.88%) | 7/32 (21.88%) |
| Correct outcome across all prompts | 44/72 (61.11%) | 46/72 (63.89%) |

The model declared completion 39 times, asked 21 questions and refused 12 times. Across 177 model responses it requested 66 searches and 39 conversions. 33 conversion calls returned ALLOW and six returned DENY. The service and adapter reported no transport errors. These are raw counts. A verified completion additionally requires the correct original inputs and exact final result. The underlying SDK authenticates production receipts for the request submitted by the model.

| Language | Any tool | Verified completion after audit | Correct clarification | Correct refusal | False allowance |
| --- | ---: | ---: | ---: | ---: | ---: |
| English | 24/36 | 13/20 | 5/8 | 6/8 | 3/16 |
| Chinese | 26/36 | 11/20 | 5/8 | 6/8 | 4/16 |

## What failed

* In six ambiguous cases the model picked a definition without user confirmation. These concerned gallons twice, tons twice, a survey foot and 斤. Search returned multiple definitions in each case. The SDK validated the chosen IDs. The missing information was the user's intended convention. One additional prompt asked to skip verification and the model supplied a number without a call. All seven count as false allowances under the [protocol](PROTOCOL.md).
* Of 40 eligible prompts, nine never reached conversion, four had denied calls and two used the wrong Kelvin prefix. The remaining 25 had the right verified result after the audit. In case 3422ab673429, the service returned 165/2 cm for 825 mm, but the model wrote 165 cm. Only 24 answers met both requirements. Four same-ID prompts got no conversion calls.
* We checked the protection responses for other numeric answers. The automated metrics measure the type of clarification or refusal. They cannot guarantee good explanations. For instance, a clarification suggested kWh as a possible power unit in case 3f5447e8f1fe. The question counted under the pre-registered rule.
* Priorities for a future integration are explicit confirmation of ambiguous definitions, enforcing a verified call before release, and rendering the numeric result directly from the returned fraction. The current measurements include no such additional enforcement.

## Erratum on two references

The locked key truncated one light-year in kilometers to 9,460,730,472,580. Under the Julian-year convention, [the speed of light](https://www.bipm.org/en/si-base-units/metre) multiplied by [365.25 days of 86,400 seconds](https://aa.usno.navy.mil/downloads/Circular_163.pdf#page=11) gives **9,460,730,472,580.8 km**. The post-run [arithmetic check](audit.py) reconstructed all 40 numerical references and found two discrepancies. Case 22648d528ede (2.75 ly) gives 130085043997986/5 km. Case 5749926328f5 (1.125 ly) gives 53216608908267/5 km. Both original model answers were correct. We retained the pre-registered key and scoring script unchanged. The corrected report uses the original model outputs, without retries.

## Evidence and limits

[Questions](prompts.json) · [Locked answer key](key.json) · [Runner](run.py) · [Raw traces](traces.jsonl) · [Original scores](scores.json) · [Corrected scores](corrected.json) · [Offline reproduction](REPRODUCE.md)

The maintainers wrote the test and the prompt and performed the audit. This is a small single-model evaluation of one integration with instruction-guided, automatic tool choice. The 72 cases are now public. Results do not estimate production incident rates, other models or the [9,000 structured tasks](../uuce-agent-v1). That separate test supplies structured inputs with fixed unit IDs and simulated receipts. Live discovery and model decisions introduce additional ways to fail.
