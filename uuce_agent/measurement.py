"""Resolve explicit measurement fields locally. No inference or automatic defaults."""
import json
import re
import unicodedata
from functools import lru_cache
from importlib.resources import files

from .preflight import USE_CASE
from .numbers import amount, signed_error
from .uuce import UuceError, convert_units, _reference_context
from .catalog import lookup_unit, covered, _roles
from .verification import checked_value, check_reference_steps, check_echo


def _read(name):
    return json.loads(files(__package__).joinpath(name + ".json").read_bytes())


@lru_cache(maxsize=1)
def _lexicon():
    vocab, config = _read("phrases"), _read("measurement")
    names, ids = [], {}
    for kind, group in vocab["units"].items():
        for uid, symbols, labels in group:
            unit = (kind, "cx:" + uid if uid else None)
            if uid:
                ids[unit[1]] = unit
            if symbols:
                names.append((re.compile(symbols), unit))
            names.append((re.compile(labels, re.I | re.ASCII), unit))
    for _, labels, choices in vocab["ambiguous"]:
        names.append((re.compile(labels, re.I | re.ASCII), (None, ["cx:" + uid for uid in choices])))
    return config, names, ids


def _stop(reason):
    return dict(decision="REFUSE", reason=reason, next_action="stop")


def _ask(reason, **details):
    return dict(decision="NEEDS_CONTEXT" if "required_inputs" in details else "CLARIFY",
                reason=reason, question=_lexicon()[0]["questions"][reason], next_action="ask_user", **details)


def _unit(text, kind):
    config, names, ids = _lexicon()
    token = " ".join(text.split())
    uid = config["symbols"].get(token, token)
    if uid in ids:
        unit = ids[uid]
    else:
        unit = None if token.startswith("cx:") else next((u for p,u in names if p.fullmatch(token)), None)
    if unit:
        if unit[0] and unit[1] and kind and kind != unit[0]:
            if _roles(unit[1], kind):
                return kind, unit[1]
            # An explicit kind can select a catalog homograph (e.g. Pa
            # for A-weighted sound pressure). Never reinterpret an ID.
            choices = lookup_unit(token, quantity_kind=kind)
            if len(choices) == 1:
                return kind, choices[0]["unit_id"]
            if choices:
                return None, [row["unit_id"] for row in choices]
        return unit
    rows = lookup_unit(token, quantity_kind=kind)
    if not rows and kind:
        rows = lookup_unit(token)
    if not rows:
        return None
    if len(rows) > 1:
        # A tuple distinguishes literal homographs from reviewed convention
        # questions, which always require a user choice.
        return None, tuple(row["unit_id"] for row in rows)
    return rows[0]["quantity_kind"], rows[0]["unit_id"]


def prepare_conversion(request):
    """Return READY with stable inputs, or an actionable non-execution decision. Offline."""
    if (not isinstance(request, dict) or not {"value", "from", "to"} <= request.keys()
            or request.keys() - {"value", "from", "to", "quantity_kind", "role", "iu_reference", "arbitrary_unit_reference"}
            or any(not isinstance(v, str) or not v.strip() or len(v) > (192 if k in ("from", "to") else
                   128 if k.endswith("_reference") else 96) for k,v in request.items())):
        return _stop("INVALID_INPUT")
    value = amount(request["value"])
    if value is None:
        return _stop("VALUE_OUTSIDE_POLICY")
    kind = request.get("quantity_kind")
    if kind == "work":
        kind = "energy"
    units, normalized = [], []
    for side in ("from", "to"):
        token = request[side].strip()
        unit = _unit(token, kind)
        if unit is None:
            return _ask("UNKNOWN_UNIT", field=side)
        if unit[0] is None and isinstance(unit[1], tuple) and not kind:
            other = _unit(request["to" if side == "from" else "from"], None)
            if other and other[0] and other[1]:
                same = [uid for uid in unit[1] if _roles(uid, other[0])]
                if len(same) == 1:
                    unit = other[0], same[0]
        if unit[0] is None:
            return _ask("UNIT_CONVENTION", field=side, choices=list(unit[1]))
        if unit[0] == "product":
            if not kind:
                return _ask("WORK_OR_TORQUE", choices=["energy", "torque"])
            if kind not in ("work", "energy"):
                return _stop("DIFFERENT_KINDS")
            normalized.append(side)
            unit = ("energy", "cx:J")
        units.append(unit)
    (source_kind, source), (target_kind, target) = units
    if source_kind != target_kind:
        kinds = {source_kind, target_kind}
        if kind and kind not in kinds:
            return _ask("KIND_CONFLICT")
        if kinds == {"volume", "mass"}:
            return _ask("DENSITY_REQUIRED", required_inputs=["density"])
        if kinds == {"power", "energy"}:
            return _ask("DURATION_REQUIRED", required_inputs=["duration"])
        return _stop("DIFFERENT_KINDS")
    if kind and kind != source_kind:
        return _ask("KIND_CONFLICT")
    role = request.get("role")
    if source_kind == "temperature":
        if role is None:
            return _ask("TEMPERATURE_ROLE", choices=["point", "interval"])
        if role not in ("point", "interval"):
            return _stop("INVALID_ROLE")
    elif source not in _lexicon()[2] or target not in _lexicon()[2]:
        allowed = _roles(source, source_kind)
        role = role or allowed[0]
        if role not in allowed or role not in _roles(target, target_kind):
            return _stop("INVALID_ROLE")
    elif role not in (None, "scalar"):
        return _stop("INVALID_ROLE")
    if error := signed_error(value, source, target, source_kind, role):
        return _stop(error)
    field = _reference_context(source_kind)
    for key in ("iu_reference", "arbitrary_unit_reference"):
        if key in request and (key != field or request[key].strip() != request[key]
                or len(request[key].encode("utf-16le", errors="surrogatepass")) > 256
                or any(unicodedata.category(c) in ("Cc", "Cs") for c in request[key])):
            return _stop("INVALID_INPUT")
    if field and field not in request:
        return _ask("CONTEXT_REQUIRED", required_inputs=[field])
    # Keep the reviewed phrase planner's existing contract. Expanded pairs
    # require an actual pinned route, including any reference-only constraints.
    if (source not in _lexicon()[2] or target not in _lexicon()[2]
            or source_kind != _lexicon()[2][source][0] or target_kind != _lexicon()[2][target][0]):
        if not covered(source, target, source_kind, role or "scalar"):
            return _stop("OUTSIDE_COVERAGE")
    plan = dict(decision="READY", next_action="execute",
                inputs=dict(value=value, from_unit_id=source, to_unit_id=target,
                            quantity_kind=source_kind, role=role or "scalar"))
    if normalized:
        plan["work_in_joules"] = normalized
    if field:
        plan["inputs"][field] = request[field]
    return plan


def convert_measurement(request, *, use_case):
    """Execute the locally resolved pair through the existing pinned SDK, then verify arithmetic."""
    if use_case != USE_CASE:
        return _stop("CONTEXT_REQUIRED")
    plan = prepare_conversion(request)
    if plan["decision"] != "READY":
        return plan
    args = plan["inputs"]
    try:
        answer = convert_units(dict(args), use_case=use_case)
        check_echo(answer, args)
        checked_value(answer["result"], args)
        check_reference_steps(answer["production_preflight"], args)
    except UuceError as error:
        stopped = _stop(error.code or "UNVERIFIED")
        if error.retry_after:
            stopped["retry_after"] = error.retry_after
        return stopped
    except (OSError, KeyError, TypeError, AttributeError, ArithmeticError, ValueError, RuntimeError):
        return _stop("UNVERIFIED")
    return dict(plan, decision="COMPLETE", next_action="return_result",
                result=answer["result"], production_preflight=answer["production_preflight"])
