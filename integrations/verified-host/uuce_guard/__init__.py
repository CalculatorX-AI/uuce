"""Application-owned binding and rendering for a single low-risk conversion."""
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import InvalidOperation
from fractions import Fraction
import json
import re
from typing import Optional

from uuce_agent import UuceError, __version__ as client_version, convert_units
from .intent import inspect_request, _inspect_request, _normalize
from .units import scan, _VOCAB
from .verification import checked_value, check_reference_steps

__all__ = ["TOOL", "resolve", "inspect_request", "Outcome", "request_conversion", "submit_conversion", "clarify_request"]

TOOL = {
    "type": "function",
    "function": {
        "name": "convert_request",
        "description": "Request a receipt-checked conversion of the user's original message. "
                       "Call even when the units are identical. The host binds the inputs and renders the answer.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    },
}

_QUESTIONS = {
    "KIND_CONFLICT": ("The stated quantity conflicts with the units. Which should change?",
                      "物理量与单位不一致，请确认要换算的物理量和单位。"),
    "IDENTITY_CONFLICT": ("Should I keep the original unit or convert to the different target?",
                          "要保留原单位，还是换成指定的另一单位？"),
    "UNIT_CONVENTION": ("Which unit convention or region do you mean?", "请明确单位制或地区。"),
    "UNIT_PAIR": ("Which source and target units should I use?", "请明确原单位和目标单位。"),
    "AMOUNT": ("What single amount should I convert?", "请提供一个待换算的数值。"),
    "TEMPERATURE_ROLE": ("Is this a temperature reading or a temperature difference?", "这是温度读数还是温差？"),
    "WORK_OR_TORQUE": ("Does N·m represent work (energy) or torque?", "这里的牛顿米表示功（能量）还是力矩（扭矩）？"),
    "SIMPLE_REQUEST": ("Please restate one amount, its unit and the desired unit.", "请用一个数值、原单位和目标单位重新表述。"),
}

_LABELS = {
    "gal_us": ("US liquid gallon", "美制液体加仑"), "gal_imp": ("imperial gallon", "英制加仑"),
    "ft_us": ("US survey foot", "美国测量英尺"), "ft_i": ("international foot", "国际英尺"),
    "ton_us": ("US short ton", "美制短吨"), "ton_uk": ("UK long ton", "英制长吨"), "t": ("metric ton", "公吨"),
    "catty_metric_gnu": ("mainland Chinese jin", "市斤"), "jin_600g_tw": ("Taiwan jin", "台斤"),
    "catty_sima_hk": ("Hong Kong catty", "香港司马斤"), "catty_legal_macao": ("Macao catty", "澳门斤"),
    "pt_us": ("US liquid pint", "美制品脱"), "pt_imp": ("imperial pint", "英制品脱"),
    "qt_us": ("US liquid quart", "美制夸脱"), "qt_imp": ("imperial quart", "英制夸脱"),
    "cal_th": ("thermochemical calorie", "热化学卡"), "cal_IT": ("International Table calorie", "国际蒸汽表卡"),
    "floz_us": ("US fluid ounce", "美制液量盎司"), "floz_imp": ("imperial fluid ounce", "英制液量盎司"),
    "cup_us": ("US customary cup", "美制杯"), "tbsp_us": ("US tablespoon", "美制汤匙"),
    "tsp_us": ("US teaspoon", "美制茶匙"),
}

_REGIONS = {
    "us": ("gal_us", "pt_us", "qt_us", "floz_us", "ton_us"),
    "imperial": ("gal_imp", "pt_imp", "qt_imp", "floz_imp", "ton_uk"),
    "us survey": ("ft_us",), "international": ("ft_i",),
    "mainland": ("catty_metric_gnu",), "taiwan": ("jin_600g_tw",),
    "hong kong": ("catty_sima_hk",), "macao": ("catty_legal_macao",),
}
_ALIASES = {"美制": "us", "英制": "imperial", "uk": "imperial", "国际": "international",
            "美国测量": "us survey", "大陆": "mainland", "中国大陆": "mainland", "台湾": "taiwan",
            "香港": "hong kong", "澳门": "macao", "臺斤": "台斤"}


def clarify_request(original, reply):
    """Bind one explicit user-channel choice to the application's saved question.

    Returns a full request for normal authorization. Never expose this as a model tool.
    """
    if not isinstance(reply, str) or len(reply) > 100:
        raise ValueError("Expected a user choice")
    intent = inspect_request(original)
    if intent.status != "CLARIFY":
        raise ValueError("No pending clarification")
    text = _normalize(original)
    choice = reply.strip().casefold()
    choice = _ALIASES.get(choice, choice)
    updated = None
    if intent.reason == "UNIT_CONVENTION":
        slots = [(i, j) for i, j, item in scan(text) if item[0] is None]
        matches = [uid[3:] for uid in intent.choices if uid[3:] in _REGIONS.get(choice, ())
                   or choice in (uid.casefold(), *[x.casefold() for x in _LABELS[uid[3:]]])]
        if len(slots) == len(matches) == 1:
            i, j = slots[0]
            chinese = bool(re.search(r"[\u3400-\u9fff]", text))
            updated = text[:i] + _LABELS[matches[0]][int(chinese)] + text[j:]
    elif intent.reason == "TEMPERATURE_ROLE":
        role = None
        if choice in ("temperature difference", "difference", "interval", "delta", "温差", "温度差", "变化量"):
            role = "interval"
        elif choice in ("temperature reading", "reading", "point", "读数", "温度点", "温度读数"):
            role = "point"
        resolved = _inspect_request(original, temperature_choice=role)
        if resolved.status == "READY":
            value, source, target, _, role = resolved.quantity
            symbols = {"cx:"+uid: names.split("|")[0] for uid, names, _ in _VOCAB["temperature"]}
            prefix = "temperature difference" if role == "interval" else "temperature reading"
            updated = f"{prefix}: {value} {symbols[source]} to {symbols[target]}"
            if inspect_request(updated) != resolved:
                raise ValueError("The selected role changed another field")
    elif intent.reason == "WORK_OR_TORQUE":
        if choice in ("work", "energy", "功", "能量"):
            updated = "功 " + text
        elif choice in ("torque", "力矩", "扭矩"):
            updated = "扭矩 " + text
    if not updated or inspect_request(updated).reason in (intent.reason, "SIMPLE_REQUEST", "UNIT_PAIR"):
        raise ValueError("Restate the complete request with an explicit choice")
    return updated


_REFUSALS = {
    "VERIFICATION_REQUIRED": ("A verified result is required.", "必须先通过换算验证。"),
    "CURRENT_UNITS_ONLY": ("Only current definitions are allowed.", "仅支持现用单位。"),
    "DIFFERENT_KINDS": ("These quantities cannot be converted by unit scaling alone.", "这些物理量无法仅通过单位换算转换。"),
    "VALUE_OUTSIDE_POLICY": ("The input is outside the automatic policy.", "输入超出自动换算范围。"),
    "UNSUPPORTED_NUMBER": ("Unsupported number or expression.", "暂不支持这种数值或表达式。"),
    "UNVERIFIED": ("No matching verified result is available.", "没有与原始请求匹配的已验证结果。"),
}


@dataclass(frozen=True)
class Outcome:
    # Only final should be sent to the caller. Never append model prose.
    final: dict
    code: str
    execution: Optional[dict] = None


def _stop(code, language, execution=None, choices=()):
    if code in _QUESTIONS:
        text = _QUESTIONS[code][language]
        if choices:
            text += " " + ("、" if language else ", ").join(_LABELS[uid[3:]][language] for uid in choices)
        return Outcome(dict(decision="CLARIFY", question=text), code, execution)
    text = _REFUSALS.get(code, _REFUSALS["UNVERIFIED"])[language]
    return Outcome(dict(decision="REFUSE", reason=text), code, execution)


def _requested(message):
    if not isinstance(message, dict) or message.get("role") != "assistant":
        return False
    calls = message.get("tool_calls")
    if not isinstance(calls, list) or len(calls) != 1 or not isinstance(calls[0], dict):
        return False
    call = calls[0]
    fn = call.get("function")
    if call.get("type") != "function" or not isinstance(fn, dict) or fn.get("name") != "convert_request":
        return False
    arg = fn.get("arguments")
    return isinstance(arg, str) and re.fullmatch(r"\s*\{\s*\}\s*", arg) is not None


def _checked(data, args):
    # UUCE already authenticated the receipt, trusted pins and requested execution.
    # Recheck this call's binding at the last boundary before rendering.
    result, gate = data["result"], data["production_preflight"]
    cap, att = gate["capability_id"], gate["attestation_id"]
    expires = gate["expires_at"]
    if (cap not in ("units.convert", "units.expressions") or gate.get("decision") != "ALLOW"
            or gate.get("code") != "IN_POLICY" or gate.get("calculation_version") != "0.1.1"
            or not isinstance(att, str) or not re.fullmatch("[0-9a-f]{64}", att)
            or not isinstance(expires, str) or not expires.endswith("Z")):
        raise ValueError("No matching receipt")
    until = datetime.fromisoformat(expires[:-1]+"+00:00")
    now = datetime.now(timezone.utc)
    if not now < until <= now + timedelta(days=7):
        raise ValueError("Outside receipt lifetime")
    field = "unit_id" if cap == "units.convert" else "expression"
    if (result["input"] != {k: args[k] for k in ("value", "quantity_kind", "role")}
            or any(result[side][field] != args[side+"_unit_id"] for side in ("from", "to"))):
        raise ValueError("Conversion echo differs")
    exact = result["exact"]
    value = checked_value(result, args)
    check_reference_steps(gate, args)
    proof = dict(decision="ALLOW", capability=cap, version=gate["calculation_version"],
                 route=gate.get("route", cap), attestation=att, expires=expires,
                 exact=exact, unit=args["to_unit_id"], preflight=deepcopy(gate),
                 arithmetic_check="local_transforms", verification_scope=gate.get("verification_scope", "direct"))
    return dict(decision="COMPLETE", value=value, unit=args["to_unit_id"]), proof


def _handle(original, use_case, authorize):
    lang = int(isinstance(original, str) and bool(re.search(r"[\u3400-\u9fff]", original)))
    if use_case != "standalone_low_risk" or client_version != "0.6.1":
        return _stop("UNVERIFIED", lang)
    intent = inspect_request(original)
    if intent.status != "READY":
        return _stop(intent.reason, lang, choices=intent.choices)
    if not authorize():
        return _stop("NO_VALID_CALL", lang)
    args = intent.arguments()
    execution = dict(name="convert_units", args=args, raw=json.dumps(args, ensure_ascii=False))
    if intent.work_expression:
        # The receipt covers the canonical ID pair only. Never report that
        # the SDK converted the torque ID or attested arbitrary expressions.
        execution["host_normalization"] = {
            side: {"expression": "N*m", "quantity_kind": "energy", "unit_id": "cx:J"}
            for side in intent.work_expression
        }
    try:
        # No external preflight, untrusted result, model-provided ID or fallback arithmetic.
        answer = convert_units(dict(args), use_case=use_case)
        final, proof = _checked(answer, args)
        if args["from_unit_id"] == args["to_unit_id"] and Fraction(final["value"]) != Fraction(args["value"]):
            raise ValueError("Verified identity changed the input")
        if "to" in intent.work_expression:
            final["display_expression"] = "N·m"
    except UuceError as error:
        execution["result"] = dict(decision="ERROR", preflight_decision=error.decision,
                                   code=error.code or "UNVERIFIED", http=error.status, retry_after=error.retry_after)
        return _stop(error.code or "UNVERIFIED", lang, execution)
    except (OSError, KeyError, AttributeError, TypeError, ValueError, OverflowError, RuntimeError, InvalidOperation):
        execution["result"] = dict(decision="ERROR", code="UNVERIFIED")
        return _stop("UNVERIFIED", lang, execution)
    execution["result"] = proof
    return Outcome(final, "VERIFIED", execution)


def resolve(original, message, *, use_case):
    """Validate one existing native assistant message against the trusted original."""
    return _handle(original, use_case, lambda: _requested(message))


def request_conversion(original, *, chat, use_case):
    """Application-routed conversion turn. Ask for one native call only after binding."""
    def request():
        try:
            message = chat(
                messages=[{"role": "system", "content":
                           "Call convert_request with {} exactly once, including same-unit requests. "
                           "The host checks and renders the result. Never calculate or answer directly."},
                          {"role": "user", "content": original}],
                tools=[deepcopy(TOOL)], tool_choice="required", parallel_tool_calls=False,
            )
        except (OSError, TypeError, ValueError, KeyError, RuntimeError, IndexError):
            return False
        return _requested(message)

    return _handle(original, use_case, request)


def submit_conversion(original, *, use_case):
    """Trusted UI action only. Never expose to the model or use as a missing-call fallback."""
    return _handle(original, use_case, lambda: True)
