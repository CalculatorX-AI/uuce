"""Pass an actual assistant message from a trusted backend. No model-generated text is displayed."""
import json
import sys
from uuce_guard import resolve

if __name__ == "__main__":
    # argv holds the user's original request. Only stdin comes from the model.
    event = resolve(sys.argv[1], json.load(sys.stdin), use_case="standalone_low_risk")
    print(json.dumps(event.final, ensure_ascii=False))
