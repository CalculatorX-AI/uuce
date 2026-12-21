"""Corroborate an untrusted structured interpretation without granting authority."""
from decimal import Decimal
import json
import re

from uuce_agent import prepare_conversion

from .proposal import _unique
from .intent import _POINT, _inspect_request, ask
from .fields import Fields
from .mentions import mentions
from .alignment import align

OMITTED = object()
_FIELDS = ("action", "reason", "value", "source", "target", "kind", "role")
# For structured output only. Never register this as a calculation tool.
CANDIDATE_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": list(_FIELDS),
    "properties": {k: {"type": "string"} for k in _FIELDS},
}


_EDITS = ("request", "value", "target", "convention", "role", "reverse", "identity", "clarification")
_SPAN_FIELDS = ("value", "source", "target", "role")
_SPAN = {"anyOf": [
    {"type": "null"},
    {"type": "array", "minItems": 2, "maxItems": 2,
     "items": {"type": "integer", "minimum": 0, "maximum": 512}},
]}
GROUNDED_CANDIDATE_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": [*_FIELDS, "edit", "spans"],
    "properties": {
        **CANDIDATE_SCHEMA["properties"],
        "edit": {"type": "string", "enum": list(_EDITS)},
        "spans": {"type": "object", "additionalProperties": False,
                  "description": "Half-open Unicode code-point offsets in this user turn, null for absent literals.",
                  "required": list(_SPAN_FIELDS), "properties": {name: _SPAN for name in _SPAN_FIELDS}},
    },
}
QUOTED_CANDIDATE_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": [*_FIELDS, "edit", "quotes"],
    "properties": {
        **CANDIDATE_SCHEMA["properties"],
        "edit": {"type":"string","enum":list(_EDITS)},
        "quotes": {
            "type":"object", "additionalProperties":False, "required":list(_SPAN_FIELDS),
            "description":"Copy the exact literal for each field in this user turn. Use null for absent fields.",
            "properties": {name:{"anyOf":[{"type":"null"},{"type":"string","minLength":1,"maxLength":512}]}
                           for name in _SPAN_FIELDS},
        },
    },
}
_ROLE = {
    "interval": re.compile(r"\b(?:temperature )?(?:difference|interval|delta|change|increase|rise|drop|decrease)\b|温度差|温差|温升|升温幅度|变化量|升高(?!到|至|后)|降低(?!到|至|后)", re.I),
    "point": re.compile(r"\b(?:temperature |thermometer |sensor )?(?:reading|point)\b|温度读数|读数|温度点", re.I),
}
_DELTA_VERB = re.compile(r"\b(?:rose|fell|dropped|increased|decreased|warmed up|cooled down)(?= by\b)|"
                         r"(?:升温|降温)(?!到|至|后|幅度)", re.I)


def _grounded(obj, text, intent, method):
    """Use the host parse to locate evidence, never the model's offsets to parse."""
    key = "quotes" if "quotes" in obj else "spans"
    if (type(text) is not str or type(obj["edit"]) is not str or obj["edit"] != method
            or method not in _EDITS or type(obj[key]) is not dict):
        return None
    proposed = obj[key].copy()
    if set(proposed) != set(_SPAN_FIELDS) or any(type(k) is not str for k in proposed):
        return None
    for span in proposed.values():
        if key=="quotes":
            if span is not None and (type(span) is not str or not 1 <= len(span) <= 512):
                return None
            continue
        if span is not None and not (type(span) is list and len(span) == 2
                and all(type(i) is int for i in span) and 0 <= span[0] < span[1] <= len(text)):
            return None
    fields = Fields(*intent.quantity, work_expression=intent.work_expression)
    literals = intent.literals if method == "request" else mentions(text, fields)
    actual = dict.fromkeys(_SPAN_FIELDS)
    for item in literals:
        if item.field in actual:
            actual[item.field] = [item.start,item.end]
    if method == "request" and any(actual[name] is None for name in ("value","source","target")):
        return None
    if fields.role in _ROLE:
        # Use the first positive marker of the already verified role. Never
        # derive a role from a marker in a negated or unparsed clause.
        cue = _ROLE[fields.role].search(text)
        # Preserve the original span contract (first explicit role noun).
        # A verbatim quote can also cite the first change verb, but never
        # a point marker like "rose to" or a fragment of a longer token.
        if fields.role=="interval":
            verb = _DELTA_VERB.search(text)
            if verb and (not cue or (key=="quotes" and verb.start()<cue.start()
                                    and proposed["role"]==verb[0])):
                cue = verb
        if cue:
            actual["role"] = list(cue.span())
        elif method == "role":
            return None
    if key=="quotes":
        # An indefinite article can be outside a quoted fractional numeral.
        # Keep the audited offsets on the exact, independently located word.
        if actual["value"]:
            start, end = actual["value"]
            literal = text[start:end]
            if re.fullmatch(r"a (?:quarter|half)",literal,re.I) and proposed["value"]==literal[2:]:
                actual["value"] = [start+2,end]
        if fields.role=="point" and proposed["role"] and actual["value"]:
            # The noun in 温度读数 independently denotes a reading. Keep its
            # position within the selected marker, never a later occurrence.
            if actual["role"] and proposed["role"] == "读数":
                start, end = actual["role"]
                if text[start:end] == "温度读数":
                    actual["role"] = [end-2, end]
            # Only a literal display predicate attached to this reading.
            # Do not search a previous clause or a request for output.
            cue = re.search(r"((?:温度计|温度表|仪表|屏幕|显示屏)?(显示))(?:为)?\s*(?:摄氏|华氏)?\s*$",
                            text[:actual["value"][0]])
            if cue and actual["role"] is None:
                for group in (1,2):
                    if cue[group]==proposed["role"]:
                        actual["role"] = list(cue.span(group))
                instrument = cue[1].removesuffix(cue[2])
                if instrument in ("温度计","温度表") and proposed["role"]==instrument:
                    actual["role"] = [cue.start(1),cue.start(2)]
            marker = re.search(r"(气温|水温|室温|温度)(?:为|是|有)?\s*(?:摄氏|华氏)?\s*$",
                               text[:actual["value"][0]])
            if marker and not actual["role"] and proposed["role"]==marker[1]:
                actual["role"] = list(marker.span(1))
            # An environmental point is established by the full location
            # and predicate adjacent to this value, never by a copula alone.
            if not actual["role"]:
                point = _POINT.search(text)
                if (point and point.end()==actual["value"][0] and point[0].endswith(("是","为","有"))
                        and point[0]==proposed["role"]):
                    actual["role"] = list(point.span())
        if fields.role=="interval" and proposed["role"]:
            change = re.search(r"\b((?:warm|cool)(?:ed|s)(?: up| down)?) by\b",text,re.I)
            if change and (not actual["role"] or change.start()<=actual["role"][0]):
                for group in (0,1):
                    if change[group]==proposed["role"]:
                        actual["role"] = list(change.span(group))
        # Slice at the host's verified locations. Substring search could
        # accidentally cite the m inside mm, or an earlier discarded amount.
        quotes = {k:text[s[0]:s[1]] if s is not None else None for k,s in actual.items()}
        if proposed!=quotes:
            return None
        return dict(edit=method, spans=actual, quotes=quotes)
    if actual != proposed:
        return None
    return dict(edit=method, spans=actual)


def _decode(candidate):
    if type(candidate) is str:
        if len(candidate) > 2048:
            return None
        try:
            candidate = json.loads(candidate, object_pairs_hook=_unique)
        except (ValueError, RecursionError):
            return None
    if type(candidate) is not dict or len(candidate) not in (len(_FIELDS),len(_FIELDS)+2):
        return None
    if any(type(key) is not str for key in candidate):
        return None
    return candidate.copy()


def aligned_candidate(text, candidate, previous=None, last="", *, origin=""):
    """Choose a field hypothesis. Only validated, host-derived values can survive."""
    obj = _decode(candidate)
    if (not obj or any(type(obj.get(k)) is not str or len(obj[k])>96 for k in _FIELDS)
            or obj["action"]!="convert_request" or obj["reason"]!="none"
            or not re.fullmatch(r"-?[0-9]{1,12}(?:\.[0-9]{1,12})?",obj["value"])):
        return None
    fields = Fields(obj["value"],"cx:"+obj["source"],"cx:"+obj["target"],obj["kind"],obj["role"])
    # Keep the operation chosen from the original words even if its quoted
    # evidence is forged. Failing corroboration must never trigger a second
    # interpretation as a fresh request.
    return align(text,fields,previous,last,origin=origin)


def paired_request(text,candidate):
    bound = _inspect_request(text,paired=True)
    if (bound.status=="CLARIFY" and bound.reason in ("SIMPLE_REQUEST","UNIT_PAIR")
            and not bound.pending and not bound.choices and not bound.detail and not bound.integer_only):
        extra = aligned_candidate(text,candidate)
        if extra:
            return extra[0]
    return bound


def corroborate(candidate, intent, *, text=None, method="request", require_grounding=False):
    """Return a host-built audit record, or None. No model string enters execution."""
    if intent.status != "READY":
        return None
    obj = _decode(candidate)
    if obj is None:
        return None
    evidence = {}
    if "edit" in obj and (("spans" in obj) != ("quotes" in obj)):
        evidence = _grounded(obj, text, intent, method)
        if evidence is None:
            return None
        del obj["quotes" if "quotes" in obj else "spans"], obj["edit"]
    elif require_grounding:
        return None
    if (any(type(k) is not str or type(v) is not str or len(v) > 96 for k,v in obj.items())
            or set(obj) != set(_FIELDS) or not re.fullmatch(r"-?[0-9]{1,12}(?:\.[0-9]{1,12})?", obj["value"])):
        return None
    value, source, target, kind, role = intent.quantity
    if Decimal(value) != Decimal(obj["value"]):
        return None
    expected = dict(action="convert_request", reason="none", value=value, source=source[3:],
                    target=target[3:], kind=kind, role=role)
    if any(obj[k] != expected[k] for k in _FIELDS if k != "value"):
        return None
    # A local SDK plan must independently accept the grounded pair and role.
    plan = prepare_conversion({"value":value, "from":source, "to":target, "quantity_kind":kind, "role":role})
    if plan.get("decision") != "READY" or plan.get("inputs") != intent.arguments():
        return None
    return {**expected, **evidence}


def check_candidate(original, candidate, *, require_grounding=False):
    """Non-executing public check. This returns an Intent, never an authorization."""
    bound = paired_request(original,candidate)
    if bound.status == "READY" and corroborate(
            candidate, bound, text=original, require_grounding=require_grounding) is None:
        return ask("CANDIDATE_MISMATCH")
    return bound
