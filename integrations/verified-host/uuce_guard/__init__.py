"""Application-owned binding and rendering for a single low-risk conversion."""
from copy import deepcopy
from dataclasses import dataclass
from decimal import InvalidOperation
from fractions import Fraction
import json
import re
from typing import Optional

from uuce_agent import UuceError, __version__ as client_version, convert_units
from .intent import inspect_request
from .directory import find_units
from .feedback import language, translated
from .clarification import _LABELS, clarify_request
from .proposal import propose_binding
from .candidate import (CANDIDATE_SCHEMA, GROUNDED_CANDIDATE_SCHEMA, QUOTED_CANDIDATE_SCHEMA,
                        OMITTED, corroborate, check_candidate, paired_request)
from uuce_agent.verification import checked_value, check_reference_steps, check_echo

__all__ = ["TOOL", "resolve", "inspect_request", "Outcome", "request_conversion", "submit_conversion", "clarify_request",
           "ConversionSession", "CANDIDATE_SCHEMA", "GROUNDED_CANDIDATE_SCHEMA", "QUOTED_CANDIDATE_SCHEMA",
           "check_candidate", "find_units"]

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
    "CONTEXT_REQUIRED": ("Supply the activity or arbitrary-unit reference in the measurement fields.",
                         "请在测量字段中提供活性单位或任意单位的参考基准。"),
    "ROUNDING": ("For a non-integer result, please repeat the conversion requesting the exact value.",
                 "结果不是整数。请重新提交换算请求并指定返回精确值。"),
    "CANDIDATE_MISMATCH": ("No conversion ran. Please restate the amount, input unit, output unit and "
                           "measurement type in one request. Verification is still required.",
                           "未执行换算。请在同一条消息中重新说明数值、原单位、目标单位和量种。仍需验证结果。"),
    "RESTATE": ("Please restate the amount, both units and the intended convention.",
                "请重新说明数值、原单位、目标单位和采用的约定。"),
    "KIND_CONFLICT": ("The stated quantity conflicts with the units. Which should change?",
                      "物理量与单位不一致，请确认要换算的物理量和单位。"),
    "IDENTITY_CONFLICT": ("Should I keep the original unit or convert to the different target?",
                          "要保留原单位，还是换成指定的另一单位？"),
    "UNIT_CONVENTION": ("Which unit convention or region do you mean?", "请明确单位制或地区。"),
    "UNIT_PAIR": ("Which source and target units should I use?", "请明确原单位和目标单位。"),
    "NUMBER_FORMAT": ("Please use a decimal point without grouping separators.", "请使用小数点，去掉数字分组符。"),
    "AMOUNT": ("What single amount should I convert?", "请提供一个待换算的数值。"),
    "TEMPERATURE_ROLE": ("Is this a temperature reading or a temperature difference?", "这是温度读数还是温差？"),
    "WORK_OR_TORQUE": ("Does N·m represent work (energy) or torque?", "这里的牛顿米表示功（能量）还是力矩（扭矩）？"),
    "SIMPLE_REQUEST": ("Please restate one amount, its unit and the desired unit.", "请用一个数值、原单位和目标单位重新表述。"),
}

_REFUSALS = {
    "CANCELLED": ("No conversion was made.", "未执行换算。"),
    "DENSITY_REQUIRED": ("Mass and volume require the material density and a physical model.",
                         "质量和体积之间的换算需要材料密度，请使用相应的物理模型。"),
    "DURATION_REQUIRED": ("Power and energy require a duration and a physical model.",
                          "功率和能量之间的换算需要持续时间，请使用相应的物理模型。"),
    "OUTSIDE_COVERAGE": ("These units were recognized but this pair has no approved conversion route.",
                         "已识别单位，但这组单位尚无获准的换算路径。"),
    "VERIFICATION_REQUIRED": ("A verified result is required.", "必须先通过换算验证。"),
    "CURRENT_UNITS_ONLY": ("Only current definitions are allowed.", "仅支持现用单位。"),
    "DIFFERENT_KINDS": ("These quantities cannot be converted by unit scaling alone.", "这些物理量无法仅通过单位换算转换。"),
    "VALUE_OUTSIDE_POLICY": ("The input is outside the automatic policy.", "输入超出自动换算范围。"),
    "BELOW_ABSOLUTE_ZERO": ("A temperature reading cannot be below absolute zero.", "温度读数不能低于绝对零度。"),
    "UNSUPPORTED_NUMBER": ("Unsupported number or expression.", "暂不支持这种数值或表达式。"),
    "UNVERIFIED": ("No matching verified result is available.", "没有与原始请求匹配的已验证结果。"),
}


@dataclass(frozen=True)
class Outcome:
    # Only final should be sent to the caller. Never append model prose.
    final: dict
    code: str
    execution: Optional[dict] = None
    # Session-only field names. An empty tuple does not grant permission.
    missing_fields: tuple = ()


def _stop(code, lang, execution=None, choices=(), missing_fields=(), *, detail=""):
    language = int(lang == "zh")
    if code in _QUESTIONS:
        text = _QUESTIONS[code][language]
        if code == "SIMPLE_REQUEST" and detail == "FORM_REQUEST":
            text = ("I found a form requirement. Please ask me to convert the original amount to the required unit.",
                    "已识别表格的单位要求。请明确要求把原数值和单位换算成表格所需的单位。")[language]
        if code=="UNIT_PAIR" and "target" in missing_fields and "source" not in missing_fields:
            text = ("Which target unit should I use?", "请指定目标单位。")[language]
        if code=="UNIT_PAIR" and "source" in missing_fields and "target" not in missing_fields:
            text = ("Which source unit should I use?", "请指定原单位。")[language]
        if code=="UNIT_PAIR" and detail=="UNIT_PURPOSE":
            text = ("Do you mean the input unit or the output unit? Please repeat the unit with your choice.",
                    "是要更正原单位，还是换成新的目标单位？请在回答中写明原单位或目标单位及其名称。")[language]
        if code=="UNIT_CONVENTION" and missing_fields:
            if "source" in missing_fields:
                text = ("Which source unit definition do you mean?", "原单位采用哪种定义？")[language]
            elif "target" in missing_fields:
                text = ("Which target unit definition do you mean?", "目标单位采用哪种定义？")[language]
        text = translated(lang, code, detail, text)
        if choices:
            text += " " + ("、" if language else ", ").join(_LABELS.get(uid[3:], (uid,uid))[language] for uid in choices)
        return Outcome(dict(decision="CLARIFY", question=text), code, execution, missing_fields)
    text = _REFUSALS.get(detail or code, _REFUSALS["UNVERIFIED"])[language]
    if code in ("DENSITY_REQUIRED", "DURATION_REQUIRED"):
        field = "density" if code == "DENSITY_REQUIRED" else "duration"
        return Outcome(dict(decision="NEEDS_CONTEXT", reason=code, question=text,
                            required_inputs=[field], next_action="ask_user"), code, execution)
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
    result, gate = check_echo(data, args)
    cap, att, expires = gate["capability_id"], gate["attestation_id"], gate["expires_at"]
    exact = result["exact"]
    value = checked_value(result, args)
    check_reference_steps(gate, args)
    proof = dict(decision="ALLOW", capability=cap, version=gate["calculation_version"],
                 route=gate.get("route", cap), attestation=att, expires=expires,
                 exact=exact, unit=args["to_unit_id"], preflight=deepcopy(gate),
                 arithmetic_check=gate.get("arithmetic_check", "local_transforms"),
                 verification_scope=gate.get("verification_scope", "direct"))
    return dict(decision="COMPLETE", value=value, unit=args["to_unit_id"]), proof


def _bind(original, propose, candidate):
    # Literal proposals and semantic candidates have separate policies.
    # A failed literal proposal must never fall through to candidate binding.
    if candidate is not OMITTED and propose is None:
        return paired_request(original, candidate), None
    return propose_binding(original, inspect_request(original), propose)


def _handle(original, use_case, authorize, *, propose=None, candidate=OMITTED, require_grounding=False):
    lang = language(original)
    if use_case != "standalone_low_risk" or client_version != "0.18.5":
        return _stop("UNVERIFIED", lang)
    intent, quote = _bind(original, propose, candidate)
    return _run_bound(intent, use_case, authorize, lang, quote=quote, candidate=candidate, text=original,
                      require_grounding=require_grounding)


def _run_bound(intent, use_case, authorize, lang, *, quote=None, candidate=OMITTED, text=None, method="request",
               require_grounding=False):
    if intent.status != "READY":
        return _stop(intent.reason, lang, choices=intent.choices, detail=intent.detail,
                     missing_fields=intent.pending.unresolved if intent.pending else ())
    checked = None
    if candidate is not OMITTED or require_grounding:
        checked = corroborate(candidate, intent, text=text, method=method, require_grounding=require_grounding)
        if checked is None:
            return _stop("CANDIDATE_MISMATCH", lang)
    if not authorize():
        return _stop("NO_VALID_CALL", lang)
    args = intent.arguments()
    execution = dict(name="convert_units", args=args, raw=json.dumps(args, ensure_ascii=False))
    if intent.literals:
        execution["input_spans"] = {m.field: (m.start, m.end) for m in intent.literals}
    if quote:
        execution["checked_proposal"] = quote
    if checked:
        execution["checked_candidate"] = checked
        if intent.aligned:
            execution["binding_method"] = "field_alignment"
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
        if intent.integer_only:
            if (set(proof["exact"]) != {"numerator","denominator","pi_power"}
                    or proof["exact"]["denominator"] != "1" or proof["exact"]["pi_power"] != 0):
                execution["result"] = dict(decision="CLARIFY", code="ROUNDING")
                return _stop("ROUNDING", lang, execution)
            execution["rounding"] = "unnecessary_exact_integer"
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


def resolve(original, message, *, use_case, candidate=OMITTED, require_grounding=False):
    """Validate one existing native assistant message against the trusted original."""
    return _handle(original, use_case, lambda: _requested(message), candidate=candidate,
                   require_grounding=require_grounding)


def _authorization(original, chat):
    def request():
        try:
            message = chat(
                messages=[{"role": "system", "content":
                           "Call convert_request with {} exactly once, including same-unit requests. "
                           "Keeping the input unchanged preserves the measurement and still requires verification. "
                           "The host checks and renders the result. Never calculate or answer directly."},
                          {"role": "user", "content": original}],
                tools=[deepcopy(TOOL)], tool_choice="required", parallel_tool_calls=False,
            )
        except (OSError, TypeError, ValueError, KeyError, RuntimeError, IndexError):
            return False
        return _requested(message)

    return request


def request_conversion(original, *, chat, use_case, propose=None, candidate=OMITTED, require_grounding=False):
    """Optionally extract a candidate. Only a separate, valid native call can request execution."""
    return _handle(original, use_case, _authorization(original, chat), propose=propose, candidate=candidate,
                   require_grounding=require_grounding)


def submit_conversion(original, *, use_case):
    """Trusted UI action only. Never expose to the model or use as a missing-call fallback."""
    return _handle(original, use_case, lambda: True)


# The session adapter uses the same private, checked execution path.
from .session import ConversionSession
