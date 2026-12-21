"""Optional model extraction. A proposal is evidence to check, never a tool grant."""
from copy import deepcopy
from dataclasses import replace
import json
import re

from uuce_agent import prepare_conversion

from .intent import _FRAMING, _NEGATIVE, _inspect_request, _normalize, _unframe, inspect_request
from .units import scan

_FIELDS = ("quote", "value", "from", "to", "quantity_kind", "role")
_PROPOSAL = {
    "type": "function",
    "function": {
        "name": "propose_conversion",
        "description": "Quote one complete measurement request verbatim. Copy the number and both unit "
                       "spellings exactly. Preserve the user's direction, quantity and temperature role. "
                       "Do not supply a conversion or select a unit convention.",
        "parameters": {"type": "object", "additionalProperties": False, "required": list(_FIELDS),
                       "properties": {field: {"type": "string"} for field in _FIELDS}},
    },
}

# Restrict omitted text to neutral framing. Every other word, including a
# qualifier or a contradictory unit convention, must survive the host parser.
_BEFORE = _FRAMING
_AFTER = re.compile(r"[ ,，。.!！?？]*(?:(?:thank you|thanks|非常感谢|谢谢你|谢谢)[ 。.!！]*)?", re.I)


def _unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Duplicate proposal field")
    return dict(pairs)


def _extract(message):
    if not isinstance(message, dict) or message.get("role") != "assistant":
        return None
    calls = message.get("tool_calls")
    if not isinstance(calls, list) or len(calls) != 1 or not isinstance(calls[0], dict):
        return None
    fn = calls[0].get("function")
    if calls[0].get("type") != "function" or not isinstance(fn, dict) or fn.get("name") != "propose_conversion":
        return None
    raw = fn.get("arguments")
    if not isinstance(raw, str) or len(raw) > 4096:
        return None
    obj = json.loads(raw, object_pairs_hook=_unique)
    if (isinstance(obj, dict) and set(obj) == set(_FIELDS)
            and all(isinstance(v, str) and v.strip() for v in obj.values())):
        return obj
    return None


def _possible_quote(text):
    # Any accepted quote must be READY between two allowed boundaries.
    # Cap the local search and keep normal validation for larger inputs.
    if len(text) > 160:
        return True
    starts = [i for i in range(len(text)) if _BEFORE.fullmatch(text[:i].lstrip())]
    ends = [j for j in range(1, len(text)+1) if _AFTER.fullmatch(text[j:])]
    return len(starts) * len(ends) > 16 or any(
        inspect_request(text[i:j]).status == "READY" for i in starts for j in ends if i < j)


def propose_binding(original, initial, propose):
    """Check a literal quote on opt-in. It cannot authorize execution."""
    # Retain the explicit proposal contract for previously unresolved framed
    # requests. A malformed proposal must never fall back to a direct call.
    confirmed = None
    if propose is not None and initial.status == "READY":
        text = _normalize(original)
        if _unframe(text) != text:
            plain = _inspect_request(original, unframe=False)
            if plain.reason == "SIMPLE_REQUEST":
                confirmed, initial = initial, plain
    if propose is None or initial.reason != "SIMPLE_REQUEST":
        return initial, None
    hits = list(scan(original))
    if len(hits) != 2 or any(unit[0] in (None, "product") for _, _, unit in hits):
        return initial, None
    masked = (original[:hits[0][0]] + " @ " + original[hits[0][1]:hits[1][0]]
              + " @ " + original[hits[1][1]:])
    # "Please double-check" is neutral only in a recognized opening. Never
    # discard a multiplier or constraint inside the measurement itself.
    if _NEGATIVE.search(_unframe(masked) if confirmed else masked):
        return initial, None
    if confirmed is None and not _possible_quote(original):
        return initial, None
    # User input cannot set schema fields. Only the reviewed scan supplies the kind.
    kind = hits[0][2][0]
    tool = deepcopy(_PROPOSAL)
    fields = tool["function"]["parameters"]["properties"]
    fields["quantity_kind"]["enum"] = [kind]
    fields["role"]["enum"] = ["point", "interval"] if kind == "temperature" else ["scalar"]
    try:
        message = propose(messages=[
            {"role": "system", "content": "Extract a single conversion. Omit only greetings, polite framing "
             "or a note about preparing a report. Never omit constraints. Use scalar for non-temperature, "
             "point or interval for temperature. Return only a proposal, never an answer."},
            {"role": "user", "content": original}],
            tools=[tool], tool_choice="required", parallel_tool_calls=False)
        obj = _extract(message)
    except (OSError, TypeError, ValueError, KeyError, RuntimeError, IndexError):
        return initial, None
    if not obj:
        return initial, None
    quote = obj.pop("quote")
    before, found, after = original.partition(quote)
    if not found or not _BEFORE.fullmatch(before.lstrip()) or not _AFTER.fullmatch(after):
        return initial, None
    # A source identifier, synonym, rewritten quantity or invented role from
    # the model cannot stand in for a literal occurrence in this message.
    if sorted(original[i:j] for i, j, _ in hits) != sorted((obj["from"], obj["to"])):
        return initial, None
    if not any(original[i:j] == obj["from"] and original[:i].rstrip().endswith(obj["value"])
               for i, j, _ in hits):
        return initial, None
    bound = inspect_request(quote)
    plan = prepare_conversion(obj)
    if confirmed and confirmed != bound:
        return initial, None
    if bound.status != "READY" or plan.get("inputs") != bound.arguments():
        return initial, None
    # Offsets exposed to the application always index the original user turn.
    literals = tuple(replace(m,start=m.start+len(before),end=m.end+len(before)) for m in bound.literals)
    return replace(bound,literals=literals), dict(quote=quote, **obj)
