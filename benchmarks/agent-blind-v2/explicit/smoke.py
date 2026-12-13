"""Supplemental UX check. Only eligible requests reach the model."""
import json
import os
from pathlib import Path
import sys
from explicit_mode import explicit_conversion
from control import batch
from run import MODEL, LOCAL, post, now


def handle(q):
    row = dict(id=q["id"], started=now(),calls=[],turns=[],end="stop")
    def model(**kwargs):
        headers = {}
        if os.getenv("UUCE_LOCAL_KEY_FILE"):
            headers["Authorization"] = "Bearer "+Path(os.environ["UUCE_LOCAL_KEY_FILE"]).read_text().strip()
        response = post(LOCAL,dict(model=MODEL,temperature=0,seed=20261213,max_tokens=256,
                                   stream=False,**kwargs),headers)
        choice = response["choices"][0]
        msg = choice["message"]
        row["turns"].append(dict(stop=choice["finish_reason"],model=response["model"],
                                 usage=response.get("usage"),content=msg.get("content"),
                                 proposed=[c["function"] for c in msg.get("tool_calls") or []]))
        if choice["finish_reason"] not in ("tool_calls","stop"):
            return {}
        return msg
    answer = explicit_conversion(q["prompt"],chat=model,use_case="standalone_low_risk")
    if answer.execution:
        row["calls"].append(answer.execution)
    row.update(final=json.dumps(answer.final,ensure_ascii=False),host_code=answer.code,finished=now())
    return row


if __name__=="__main__":
    batch("examples.json",sys.argv[1],handle)
