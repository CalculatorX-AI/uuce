# Verified conversion host 0.3.0

Use this optional Python integration when a language model receives a **single, low-risk conversion in English or Chinese**. It keeps the original request, SDK execution and publication of the answer under application control. The underlying application client remains UUCE Agent 0.6.1.

## Install

From the integrations/verified-host directory with Python 3.9 or later, install both wheels. The host is versioned separately from the SDK. The site checkout stores the client wheel under `public/downloads`.

```sh
python3 -m venv .venv
client=../../downloads/uuce/0.6.1
test -d "$client" || client=../../../public/downloads/uuce/0.6.1
.venv/bin/python -m pip install --no-index "$client/uuce_agent-0.6.1-py3-none-any.whl" ./uuce_verified_host-0.3.0-py3-none-any.whl
.venv/bin/python -I -B -m unittest discover -s . -v
```

Verify the 0.3.0 host wheel against SHA-256 `83a4b24f766d8f6320548a10f926d6f198ee6ac5eee4c2ae9986dab6125cc0a3`. Its only dependency is pinned to 0.6.1. Live conversions contact CalculatorX. The tests replace networking with fixtures. Keep the 0.1.0 wheel for [historical reproduction](../../benchmarks/agent-blind-v2/REPRODUCE.md).

## Integrate with an assistant

Route a standalone conversion turn to `request_conversion` on a trusted backend. Keep the original text from the user channel. The host resolves the input first. It returns any clarification or refusal before inference. For eligible inputs, including identical units, it requests one native `convert_request({})` call. The model cannot provide a rewritten prompt, an amount, unit IDs, a selected convention, verification data or a result to this tool.

```python
from uuce_guard import request_conversion

def handle(user_text, chat):
    outcome = request_conversion(user_text, chat=chat, use_case="standalone_low_risk")
    # Only send this object to the user. Keep execution details in private audit logs.
    return outcome.final
```

The `chat(**kwargs)` callback must accept `tool_choice="required"` and `parallel_tool_calls=False` and return the native assistant message as a dictionary. In a general conversation with automatic tool choice, keep using `TOOL` and `resolve(original, message, use_case=...)` to validate an existing assistant message. Missing, malformed or multiple calls never authorize a conversion. Never stream model content or retry a missing call via the dedicated UI action.

### Expected behavior

| User request | Delivered output |
| --- | --- |
| 825 mm to cm | With a valid native call and verified result, COMPLETE with value 165/2 and unit cx:cm |
| In meters, how much is 2.75km? | Bind km as source and m as target |
| 我想知道2.75千米折合多少米。 | Bind km as source and m as target |
| 1 N*m to J | CLARIFY whether the product represents work or torque |
| 功 1 N·m 等于多少焦耳？ | Normalize work to J, verify the J → J request, then return 1 J |
| 扭矩 1 N·m 等于多少焦耳？ | REFUSE |
| 3 gallons to liters | CLARIFY, with explicit US and imperial options, before any SDK call |
| 3 US liquid gallons to liters | Eligible as a fresh user request |
| 4.25 斤转为克 | CLARIFY, listing possible regional definitions |
| 17 °C to °F | CLARIFY, asking whether this is a reading or a temperature difference |
| 2 kg to meters | REFUSE, with no conversion value |
| 压力2 kg 转 g | CLARIFY because pressure and mass disagree |
| 2 kg 转 g 单位不变 | CLARIFY because changing the unit contradicts the request |
| 60 rpm to rad/s | COMPLETE with value 2π and unit cx:rad_s |
| 1 rad/s to rpm | COMPLETE with value 30/π and unit cx:rpm |
| Missing tool call or expired verification | No numeric result is released |

### Resolve a clarification

Save the pending request in the trusted application, scoped to the same user and conversation. Accept a new user message or explicit UI selection. Discard stale questions when the user changes tasks. Never pass a model-generated answer as the user choice.

```python
from uuce_guard import clarify_request, request_conversion

def continue_turn(saved_text, user_reply, chat):
    try:
        bound = clarify_request(saved_text, user_reply)
    except ValueError:
        return {"decision": "CLARIFY", "question": "Please restate the complete conversion."}
    outcome = request_conversion(bound, chat=chat, use_case="standalone_low_risk")
    return outcome.final
```

For example, use "US survey" for "2 ft to m", "台湾" for "2 斤转克", and "温差" or "读数" for "20 °C 转 °F". An ambiguous answer, multiple unresolved conventions, or a Boolean confirmation cannot authorize execution. Store the original, explicit reply, resolved request and outcome.execution together in a private audit record if needed. For explicit form submission see [clarification_example.py](clarification_example.py).

The stable ID `cx:N_m` denotes torque. For declared work, the host records the local SI identity `N·m = J` in `execution.host_normalization`. The SDK verifies the canonical ID pair only. If the target is the work product, `final.unit` stays `cx:J` and `final.display_expression` is `N·m`. No receipt for a torque conversion or arbitrary formula is implied.

## Scope

The parser accepts a controlled set of direct expressions and conversational templates, one unsigned decimal magnitude and known unit spellings. For example, use `3 m/s to km/h`, `temperature reading: 5 °C to °F` or `温差 2 kK 转为 °C`. [The vocabulary](uuce_guard/units.py) is intentionally smaller than the structured SDK catalog. Compound formulas, ranges, scientific notation, multiple amounts, arbitrary prose and unknown definitions are outside this interface. Numbers above 1,000,000 are refused. Case matters for symbols. Clarify unsupported or ambiguous wording with the user. The grammar cannot establish the intent behind arbitrary natural language.

An approved native call invokes the existing SDK and its production checks. The host validates the input echo, capability, version, attestation shape and expiry. It recomputes the exact coefficient, powers of π, decimal34 and binary64 from a bundled table for the supported vocabulary. This checks arithmetic against the same released definitions. It does not independently establish that the definitions are correct.

The final value is text. It can be a fraction or a symbolic expression such as 2π, π/30 or 30/π. Keep final.unit with it. For machine use read execution.result.exact (numerator, denominator, pi_power). The full SDK approval is retained in execution.result.preflight. On derived routes its verification_scope is reference_legs_only. The receipt covers the listed steps. The host checks those steps and the local result separately. For failed executions use final.decision and execution.result.decision. A successful preflight alone never permits output. There is no model arithmetic fallback. Applications may display the numerator and denominator as an exact decimal when that representation terminates. Never reuse a result for a different input or a later turn. Do not use this integration for high-risk decisions.

## Explicit converter action

When a user submits a dedicated conversion form, the application can call the SDK through the same checks without an inference step. Keep this action private to the trusted application. Do not register it as a model tool.

```python
from uuce_guard import submit_conversion
outcome = submit_conversion(user_text, use_case="standalone_low_risk")
print(outcome.final)
```

The original [explicit_mode.py](explicit_mode.py) adapter remains available for the [0.1.0 supplemental checks](../../benchmarks/agent-blind-v2/explicit). Version 0.3.0 includes the required native-call workflow in the wheel as `request_conversion`.
