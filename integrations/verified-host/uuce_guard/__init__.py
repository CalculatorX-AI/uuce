"""Application-owned binding and rendering for a single low-risk conversion."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from fractions import Fraction
import json
import re
from typing import Optional

from uuce_agent import UuceError, __version__ as client_version, convert_units
from .intent import inspect_request

__all__ = ["TOOL", "resolve", "inspect_request", "Outcome"]

TOOL = {
    "type": "function",
    "function": {
        "name": "convert_request",
        "description": "Request a receipt-checked conversion of the user's original message. "
                       "The host binds the value and units, asks for missing context and renders the exact answer.",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    },
}

_QUESTIONS = {
    "UNIT_CONVENTION": ("Which unit convention do you mean? Please restate the conversion with that convention.",
                        "请明确单位制或地区，再完整写出换算请求。"),
    "UNIT_PAIR": ("Which source and target units should I use?", "请明确原单位和目标单位。"),
    "AMOUNT": ("What single amount should I convert?", "请提供一个待换算的数值。"),
    "TEMPERATURE_ROLE": ("Is this a temperature reading or a temperature difference?", "这是温度读数还是温差？"),
    "SIMPLE_REQUEST": ("Please restate one amount, its unit and the desired unit.", "请用一个数值、原单位和目标单位重新表述。"),
}

_LABELS = {
    "gal_us": ("US liquid gallon", "美制液体加仑"), "gal_imp": ("imperial gallon", "英制加仑"),
    "ft_us": ("US survey foot", "美国测量英尺"), "ft_i": ("international foot", "国际英尺"),
    "ton_us": ("US short ton", "美制短吨"), "ton_uk": ("UK long ton", "英制长吨"), "t": ("metric ton", "公吨"),
    "catty_metric_gnu": ("mainland Chinese jin", "市斤"), "jin_600g_tw": ("Taiwan jin", "台斤"),
    "catty_sima_hk": ("Hong Kong catty", "香港司马斤"), "catty_legal_macao": ("Macao catty", "澳门斤"),
    "pt_us": ("US liquid pint", "美制品脱"), "pt_imp": ("imperial pint", "英制品脱"),
    "floz_us": ("US fluid ounce", "美制液量盎司"), "floz_imp": ("imperial fluid ounce", "英制液量盎司"),
    "cup_us": ("US customary cup", "美制杯"), "tbsp_us": ("US tablespoon", "美制汤匙"),
    "tsp_us": ("US teaspoon", "美制茶匙"),
}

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
    num, den = exact["numerator"], exact["denominator"]
    if (type(exact.get("pi_power")) is not int or exact["pi_power"] != 0
            or not isinstance(num, str) or not isinstance(den, str)
            or not re.fullmatch(r"-?[0-9]{1,90}", num) or not re.fullmatch(r"[1-9][0-9]{0,89}", den)):
        raise ValueError("Expected a finite rational")
    value = str(Fraction(int(num), int(den)))
    proof = dict(decision="ALLOW", capability=cap, version=gate["calculation_version"],
                 route=gate.get("route", cap), attestation=att, expires=expires,
                 exact=exact, unit=args["to_unit_id"])
    return dict(decision="COMPLETE", value=value, unit=args["to_unit_id"]), proof


def resolve(original, message, *, use_case):
    """Call once per turn with text from the trusted user channel and the native assistant message.

    Never expose original, use_case or the SDK itself as an LLM-editable parameter.
    A clarification starts a fresh request with the user's explicit definition.
    """
    lang = int(isinstance(original, str) and bool(re.search(r"[\u3400-\u9fff]", original)))
    if use_case != "standalone_low_risk" or client_version != "0.6.1":
        return _stop("UNVERIFIED", lang)
    intent = inspect_request(original)
    if intent.status != "READY":
        return _stop(intent.reason, lang, choices=intent.choices)
    if not _requested(message):
        return _stop("NO_VALID_CALL", lang)
    args = intent.arguments()
    execution = dict(name="convert_units", args=args, raw=json.dumps(args, ensure_ascii=False))
    try:
        # No external preflight, untrusted result, model-provided ID or fallback arithmetic.
        answer = convert_units(dict(args), use_case=use_case)
        final, proof = _checked(answer, args)
    except UuceError as error:
        execution["result"] = dict(decision=error.decision or "ERROR", code=error.code, http=error.status)
        return _stop(error.code or "UNVERIFIED", lang, execution)
    except (OSError, KeyError, AttributeError, TypeError, ValueError, OverflowError, RuntimeError):
        execution["result"] = dict(decision="ERROR", code="UNVERIFIED")
        return _stop("UNVERIFIED", lang, execution)
    execution["result"] = proof
    return Outcome(final, "VERIFIED", execution)
