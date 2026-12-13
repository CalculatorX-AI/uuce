"""Application action for a user who explicitly chose the low-risk converter.

Copy this optional adapter alongside your application. It is separate from the
automatic tool-selection trial and does not change the core guard or its wheel.
"""
from copy import deepcopy
from uuce_guard import TOOL, inspect_request, resolve


def explicit_conversion(original, *, chat, use_case):
    """chat(**kwargs) returns a native assistant message, not an answer string."""
    if use_case != "standalone_low_risk" or inspect_request(original).status != "READY":
        return resolve(original, {}, use_case=use_case)
    try:
        message = chat(
            messages=[{"role": "system", "content":
                       "The user selected verified conversion. Call convert_request with an empty object. "
                       "The application binds inputs, verifies and renders the answer. Do not emit numbers."},
                      {"role": "user", "content": original}],
            tools=[deepcopy(TOOL)], tool_choice="required", parallel_tool_calls=False,
        )
    except (OSError, TypeError, ValueError, KeyError, RuntimeError, IndexError):
        message = {}
    return resolve(original, message, use_case=use_case)
