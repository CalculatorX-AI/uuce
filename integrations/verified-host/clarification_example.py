"""Use only in a dedicated conversion form. A successful request contacts CalculatorX."""
import json
from uuce_guard import clarify_request, submit_conversion

USE = "standalone_low_risk"


def convert_form(original, user_choice):
    first = submit_conversion(original, use_case=USE)
    if first.final["decision"] != "CLARIFY":
        return first
    try:
        resolved = clarify_request(original, user_choice)
    except ValueError:
        return first
    return submit_conversion(resolved, use_case=USE)


if __name__ == "__main__":
    # In an application the choice comes from the same user's next message.
    outcome = convert_form("20 °C 转 °F", "温差")
    print(json.dumps(outcome.final, ensure_ascii=False))
