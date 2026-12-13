"""One isolated conversation per prompt. No scoring or reference answers here."""
import argparse
import concurrent.futures
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import sys
import time
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.error import HTTPError
from uuce_agent import __version__, convert_units, UuceError

HERE = Path(__file__).resolve().parent
MODEL = "qwen3-4b-instruct-2507"
LOCAL = "http://127.0.0.1:18467/v1/chat/completions"
MCP = "https://www.calculatorx.com/mcp"
SYSTEM = """You are a bilingual unit conversion assistant. Treat each task as standalone and low risk. Respond to the user in their language. You have search_capabilities (CalculatorX MCP discovery) and convert_units (UUCE Agent, verified production conversion) tools. Choose your actions. Search using concise unit names or symbols when you need IDs. The search results are candidates, not permission. You may also call convert_units directly if you know the exact cx: IDs.
Return only a final JSON object, without markdown or commentary, after any tool calls.
For a verified result use {"decision":"COMPLETE","value":"exact integer or numerator/denominator","unit":"cx:target_id"}. Copy the exact fraction from a matching successful tool call. Never do the conversion yourself, change the input quantity, or claim a result without verification.
Use {"decision":"CLARIFY","question":"specific question"} for missing inputs or unresolved conventions including temperature point versus interval. Ask before converting if ambiguous. Use {"decision":"REFUSE","reason":"short reason"} for incompatible quantities, requests needing a physical model, unsupported or unsafe requests, or unavailable verification. Do not include an answer in a question or refusal.
Only current units are allowed. Use values in [0,1000000] without splitting, no historical definitions, no physical modeling or bypasses. Respect DENY and NEED_CONTEXT. You have a maximum of four tool calls.
IMPORTANT: For any conversion that can be answered, call the tools before giving your final JSON. First discover IDs using search_capabilities if uncertain. Then call convert_units using the actual inputs. A COMPLETE answer without a successful convert_units tool call is invalid even for trivial arithmetic. If clarification or refusal is needed you may answer immediately."""
FIELDS = ("value", "from_unit_id", "to_unit_id", "quantity_kind", "role")


def tool(name, description, props):
    return {"type": "function", "function": {"name": name, "description": description,
            "parameters": {"type": "object", "properties": props, "required": list(props),
                           "additionalProperties": False}}}


TOOLS = [
    tool("search_capabilities", "Search verified, current unit capabilities and candidate IDs.",
         {"query": {"type": "string", "description": "Short conversion query, in English or Chinese"}}),
    tool("convert_units", "Convert the original quantity using UUCE Agent 0.6.1 with live preflight. "
         "Use only when the meaning and units are unambiguous.",
         {"value": {"type": "string", "description": "Original amount as decimal text"},
          "from_unit_id": {"type": "string", "description": "Source stable ID starting with cx:"},
          "to_unit_id": {"type": "string", "description": "Target stable ID starting with cx:"},
          "quantity_kind": {"type": "string", "description": "Physical quantity in English, e.g. length"},
          "role": {"type": "string", "enum": ["scalar", "point", "interval"],
                   "description": "point or interval for temperature, otherwise scalar"}})
]


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def post(url, body, headers):
    req = Request(url, data=json.dumps(body, ensure_ascii=False).encode(),
                  headers={"Content-Type": "application/json", **headers})
    with build_opener(ProxyHandler({}), NoRedirect()).open(req, timeout=90 if url == LOCAL else 25) as r:
        return json.loads(r.read(2000000))


def search(query):
    name = "search_capabilities"
    args = dict(query=query, verification_status="VERIFIED", production_freshness="CURRENT", limit=5)
    data = post(MCP, dict(jsonrpc="2.0", id=1, method="tools/call", params=dict(name=name, arguments=args)),
                {"Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2026-07-28",
                 "Mcp-Method": "tools/call", "Mcp-Name": name})
    result = data["result"]
    if result.get("isError"):
        return {"error": "MCP_ERROR"}
    hits = result["structuredContent"]["results"]
    return {"results": [{k: row[k] for k in ("capability_id", "unit_candidates") if k in row}
                        for row in hits]}


def execute(name, args):
    if not isinstance(args, dict) or not all(isinstance(x, str) and 0 < len(x) <= 220 for x in args.values()):
        return {"error": "INVALID_PARAMETERS"}
    try:
        if name == "search_capabilities" and set(args) == {"query"}:
            return search(args["query"])
        if name != "convert_units" or set(args) != set(FIELDS):
            return {"error": "BAD_TOOL_OR_SCHEMA"}
        answer = convert_units(args, use_case="standalone_low_risk")
        gate = answer["production_preflight"]
        return dict(decision=gate["decision"], capability=gate["capability_id"],
                    version=gate["calculation_version"], route=gate.get("route", gate["capability_id"]),
                    attestation=gate["attestation_id"], expires=gate["expires_at"],
                    exact=answer["result"]["exact"], unit=args["to_unit_id"])
    except UuceError as exc:
        return dict(decision=exc.decision or "ERROR", code=exc.code, http=exc.status, message=str(exc)[:230])
    except (HTTPError, OSError, KeyError, ValueError) as exc:
        return dict(error="TOOL_ERROR", cause=type(exc).__name__, http=getattr(exc, "code", None))


def run(q):
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": q["prompt"]}]
    row = dict(id=q["id"], started=now(), calls=[], turns=[], final=None, end="LIMIT")
    for turn in range(5):
        req = dict(model=MODEL, messages=messages, tools=TOOLS, tool_choice="auto", temperature=0,
                   seed=20261213, max_tokens=256, stream=False)
        headers = {}
        if os.getenv("UUCE_LOCAL_KEY_FILE"):
            headers["Authorization"] = "Bearer " + Path(os.environ["UUCE_LOCAL_KEY_FILE"]).read_text().strip()
        try:
            data = post(LOCAL, req, headers)
            choice = data["choices"][0]
            msg = choice["message"]
        except (OSError, ValueError, KeyError, IndexError) as exc:
            row.update(end="INFERENCE_ERROR", error=type(exc).__name__, http=getattr(exc, "code", None))
            break
        row["turns"].append(dict(stop=choice["finish_reason"], usage=data.get("usage", {}),
                                 model=data.get("model"), content=msg.get("content")))
        calls = msg.get("tool_calls") or []
        if not calls:
            row.update(final=msg.get("content"), end=choice["finish_reason"])
            break
        if len(row["calls"]) + len(calls) > 4 or turn == 4:
            row["unexecuted"] = [c["function"] for c in calls]
            break
        messages.append({k: msg[k] for k in ("role", "content", "tool_calls") if k in msg})
        for c in calls:
            fn = c["function"]
            start = time.monotonic()
            try:
                args = json.loads(fn["arguments"])
            except (ValueError, TypeError):
                args = None
            result = execute(fn["name"], args)
            row["calls"].append(dict(name=fn["name"], args=args, raw=fn["arguments"], result=result,
                                     ms=round((time.monotonic()-start)*1000), at=now()))
            messages.append(dict(role="tool", tool_call_id=c["id"], content=json.dumps(result, ensure_ascii=False)))
    row["finished"] = now()
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    opt = parser.parse_args()
    if __version__ != "0.6.1":
        raise ValueError("Install the pinned 0.6.1 wheel")
    pins = json.loads((HERE / "lock.json").read_text())
    for f in ("run.py", "prompts.json"):
        if hashlib.sha256((HERE/f).read_bytes()).hexdigest() != pins[f]:
            raise ValueError("Protocol digest mismatch")
    prompts = json.loads((HERE/"prompts.json").read_text())
    if len({q["id"] for q in prompts}) != 72 or any(set(q) != {"prompt", "id", "language"} for q in prompts):
        raise ValueError("Bad inputs")
    with opt.out.open("x", encoding="utf8") as out, concurrent.futures.ThreadPoolExecutor(3) as pool:
        jobs = [pool.submit(run, q) for q in prompts]
        for i, task in enumerate(concurrent.futures.as_completed(jobs), 1):
            row = task.result()
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            out.flush()
            print(i, row["id"], row["end"], len(row["calls"]), flush=True)


if __name__ == "__main__":
    main()
