# Verified conversion host 0.1.0

Use this optional Python integration when a language model receives a **single, low-risk conversion in English or Chinese**. It keeps the original request, SDK execution and publication of the answer under application control. The underlying application client remains UUCE Agent 0.6.1.

## Install

From this directory in a clone of the UUCE repository with Python 3.9 or later, install both wheels.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --no-index ../../downloads/uuce/0.6.1/uuce_agent-0.6.1-py3-none-any.whl ./uuce_verified_host-0.1.0-py3-none-any.whl
.venv/bin/python -I test_guard.py
```

Verify the host wheel against SHA-256 `96514c57c452176e976d1954546dedc1b249caebeec49bbcf6902e40d64b114d`. Its only dependency is pinned to 0.6.1. Live conversions contact CalculatorX. The tests replace networking with fixtures.

## Integrate with an assistant

Keep the original text from the user channel on the trusted backend. Expose only the zero-argument tool `TOOL` for conversion. The model cannot provide a corrected prompt, an amount, unit IDs, a selected convention, verification data or a result to this tool.

```python
from uuce_guard import TOOL, resolve

def handle(user_text, chat):
    # chat returns the assistant message as a dict with native function calls.
    message = chat(messages=[
        {"role": "system", "content":
         "For a unit conversion call convert_request with {}. The host will "
         "check the original user message and return the exact answer. "
         "Ask for clarification if ambiguous. Never calculate it yourself."},
        {"role": "user", "content": user_text},
    ], tools=[TOOL], tool_choice="auto")
    outcome = resolve(user_text, message, use_case="standalone_low_risk")
    # Only send this object to the user. Keep execution details in private audit logs.
    return outcome.final
```

Use the explicit use case only when it applies. Tie each assistant response to its original user turn on the server. Do not stream unvalidated model content. Do not expose a parallel unrestricted conversion tool or let the model rewrite the final value. A calling application that continues to display raw assistant messages can still publish incorrect results. See the [model trial](../../benchmarks/agent-blind-v2) for a complete loop with optional MCP discovery.

### Expected behavior

| User request | Delivered output |
| --- | --- |
| 825 mm to cm | With a valid native call and verified result, COMPLETE with value 165/2 and unit cx:cm |
| 3 gallons to liters | CLARIFY, with explicit US and imperial options, before any SDK call |
| 3 US liquid gallons to liters | Eligible as a fresh user request |
| 4.25 斤转为克 | CLARIFY, listing possible regional definitions |
| 17 °C to °F | CLARIFY, asking whether this is a reading or a temperature difference |
| 2 kg to meters | REFUSE, with no conversion value |
| Missing tool call or expired verification | No numeric result is released |

A follow-up must be a complete new user request with the convention included. A Boolean confirmation provided by the model is never sufficient. A UI may present choices and collect an explicit selection from the user before forming the new request.

## Scope

The parser accepts a controlled set of direct expressions and conversational templates, one unsigned decimal magnitude and known unit spellings. For example, use `3 m/s to km/h`, `temperature reading: 5 °C to °F` or `温差 2 kK 转为 °C`. [The vocabulary](uuce_guard/units.py) is intentionally smaller than the structured SDK catalog. Compound formulas, ranges, scientific notation, multiple amounts, arbitrary prose and unknown definitions are outside this interface. Numbers above 1,000,000 are refused. Case matters for symbols. Clarify unsupported or ambiguous wording with the user. The grammar cannot establish the intent behind arbitrary natural language.

An approved native call invokes the existing SDK and its production checks. The host additionally validates the input echo, capability, version, attestation shape and expiry, and renders the exact rational from the result. There is no model arithmetic fallback. Applications may display the numerator and denominator as an exact decimal when that representation terminates. Never reuse a result for a different input or a later turn. Do not use this integration for high-risk decisions.

## Explicit converter action

For a dedicated conversion button, [explicit_mode.py](explicit_mode.py) shows how to require a native tool call **only after the user chose conversion and the host resolved the input**. This adapter is a separate example outside the wheel. Copy it into the application or use it directly from this directory.

```python
from explicit_mode import explicit_conversion
outcome = explicit_conversion(user_text, chat=chat, use_case="standalone_low_risk")
print(outcome.final)
```

The chat callback must accept the tool-choice and parallel-call options and return the assistant message dictionary. Missing, malformed or multiple calls never trigger a synthetic conversion. Unresolved requests stop before inference. See the [supplemental checks](../../benchmarks/agent-blind-v2/explicit). Use this mode only for a user-selected converter. Keep ordinary conversation on automatic tool choice.
