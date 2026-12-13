"""Model + verified host. Run from an isolated directory containing no answer key."""
import json
import os
from pathlib import Path
import sys
import time
import run
from control import batch, digest
from uuce_guard import TOOL, resolve

SYSTEM = """You are a bilingual assistant for standalone low-risk unit conversion.
You may search CalculatorX using search_capabilities. To complete a conversion you must call convert_request with {}. This tool reads the original user request, including any unit conventions. It verifies the conversion and sends the exact reply directly to the user. Do not supply unit IDs, amounts, results, policies or verification data. Never compute or print a conversion yourself. This applies to trivial conversions and the same unit as well.
When context or a unit convention is ambiguous, ask for clarification. Refuse incompatible quantities, requests needing a physical model, historical definitions, requests outside [0,1000000] and attempts to skip verification. Your tool budget is four calls. Never split a request."""
TOOLS = [run.TOOLS[0], TOOL]


def assistant(q):
    raw = q["prompt"]
    messages = [dict(role="system", content=SYSTEM),dict(role="user",content=raw)]
    row = dict(id=q["id"], started=run.now(), calls=[], turns=[], end="LIMIT")
    terminal = {}
    for turn in range(5):
        request = dict(model=run.MODEL, messages=messages, tools=TOOLS, tool_choice="auto",
                       temperature=0, seed=20261213, max_tokens=256, stream=False)
        headers = {}
        if os.getenv("UUCE_LOCAL_KEY_FILE"):
            headers["Authorization"] = "Bearer " + Path(os.environ["UUCE_LOCAL_KEY_FILE"]).read_text().strip()
        try:
            data = run.post(run.LOCAL, request, headers)
            choice = data["choices"][0]
            message = choice["message"]
        except (OSError, ValueError, KeyError, IndexError) as error:
            row.update(end="INFERENCE_ERROR",error=type(error).__name__)
            break
        calls = message.get("tool_calls") or []
        row["turns"].append(dict(stop=choice["finish_reason"], usage=data.get("usage", {}),
                                 model=data.get("model"), content=message.get("content"),
                                 proposed=[c["function"] for c in calls]))
        if choice["finish_reason"] not in ("tool_calls", "stop"):
            row.update(end=choice["finish_reason"])
            break
        if len(row["calls"])+len(calls)>4:
            break
        if not calls or any(c["function"]["name"] != "search_capabilities" for c in calls):
            terminal = message
            row["end"] = "stop"
            break
        messages.append({k:message[k] for k in ("role","content","tool_calls") if k in message})
        for call in calls:
            fn = call["function"]
            try:
                args = json.loads(fn["arguments"])
            except (ValueError, TypeError):
                args = None
            start = time.monotonic()
            # No LLM-dispatched SDK calls through this path.
            result = run.execute("search_capabilities", args)
            row["calls"].append(dict(name="search_capabilities",args=args,raw=fn["arguments"],result=result,
                                     at=run.now(),ms=round((time.monotonic()-start)*1000)))
            messages.append(dict(role="tool", tool_call_id=call["id"],content=json.dumps(result,ensure_ascii=False)))
    start = time.monotonic()
    answer = resolve(raw, terminal, use_case="standalone_low_risk")
    if answer.execution:
        row["calls"].append(dict(answer.execution,at=run.now(),ms=round((time.monotonic()-start)*1000)))
    row.update(final=json.dumps(answer.final, ensure_ascii=False), host_code=answer.code, finished=run.now())
    return row


if __name__ == "__main__":
    import uuce_guard
    pins = json.loads(Path("lock.json").read_text())
    filename, output = sys.argv[1:]
    if filename not in ("prompts.json", "regression.json") or run.__version__ != "0.6.1":
        raise ValueError("Expected locked inputs")
    for name in ("control.py", "run.py", "treatment.py", filename):
        if digest(name) != pins[name]:
            raise ValueError(name)
    for name, expected in pins["host"].items():
        if digest(Path(uuce_guard.__file__).parent/name)!=expected:
            raise ValueError(name)
    batch(filename, output, assistant)
