"""Bind one low-risk conversion to the original, unedited user request."""
from dataclasses import dataclass, field, replace
from typing import Optional
import re
from uuce_agent import lookup_unit, prepare_conversion
from uuce_agent.numbers import NUMBER, amount, signed_error
from .fields import Fields, KINDS, valid_amount
from .directory import literal_pairs, request_frame
from .mentions import Mention, mentions
from .numerals import written
from .components import comparison_text, project_measurement
from .evidence import (compose, observation_request, conflicting_property, direct_link, strip_context, strip_fronted_context, requested_direction, wants_conversion,
                       work_prefix, identity as strip_identity, qualifiers, repeated_volume_target, without_column)
from .units import context_pattern, scan, _RULES, _VOCAB, SPLIT_UNITS, is_speed_question
from .localized import Problem, localized_request
from .phrases import components, missing_target, polite, same_unit_pair
from .frames import direction as clause_direction, fresh_clause, paired_evidence


@dataclass(frozen=True)
class Intent:
    status: str
    reason: str = ""
    choices: tuple = ()
    quantity: tuple = ()
    # Keep the original work notation separate from the verified unit IDs.
    work_expression: tuple = ()
    pending: Optional[Fields] = None
    literals: tuple = field(default=(), compare=False, repr=False)
    detail: str = ""
    integer_only: bool = False
    aligned: bool = False

    def arguments(self):
        if self.status != "READY":
            raise ValueError("Unresolved conversion")
        return dict(zip(("value", "from_unit_id", "to_unit_id", "quantity_kind", "role"), self.quantity))


def ask(reason, choices=()):
    return Intent("CLARIFY", reason, tuple("cx:" + uid for uid in choices))


def deny(reason):
    return Intent("REFUSE", reason)


def incompatible(kinds):
    if kinds == {"volume", "mass"}:
        return Intent("NEEDS_CONTEXT", "DENSITY_REQUIRED")
    if kinds == {"power", "energy"}:
        return Intent("NEEDS_CONTEXT", "DURATION_REQUIRED")
    return deny("DIFFERENT_KINDS")


def bind_fields(fields, *, validate=False):
    """Project checked fields into an intent. No text reconstruction or model input."""
    if not fields.consistent():
        return ask("KIND_CONFLICT")
    if fields.question:
        return Intent("CLARIFY", fields.question, fields.choices, pending=fields)
    if error := signed_error(fields.value, fields.source, fields.target, fields.kind, fields.role):
        return deny(error)
    intent = Intent("READY", quantity=fields.quantity, work_expression=fields.work_expression)
    if validate:
        plan = prepare_conversion({"value":fields.value, "from":fields.source, "to":fields.target,
                                   "quantity_kind":fields.kind, "role":fields.role})
        if plan.get("decision")!="READY" or plan.get("inputs")!=intent.arguments():
            return ask("RESTATE")
    return intent


def _normalize(text):
    numeral = written(text)
    if numeral:
        text = numeral.plain(text)
    text = " ".join(text.split()).replace("（", "(").replace("）", ")")
    text = re.sub(r"\bU\.S\.?", "US", text)
    text = re.sub(r"\bU\.K\.?", "UK", text)
    # Chinese puts the denominator first in e.g. 每秒 3 米.
    # Avoid interpreting an initial English article as the ampere symbol.
    text = re.sub(r"^A (?=[a-z])", "a ", text)
    text = re.sub(r"(?i)(?<=公亩)\s*\(are\)", "", text)
    for split, unit in SPLIT_UNITS:
        text = split.sub(lambda m: " " + m[1] + unit, text).strip()
    # Retain explicit work, identity and reading cues around these legacy
    # phrasings. Ordinary scene descriptions are analyzed in place.
    for pattern, replacement in _CONTEXT:
        match = pattern.fullmatch(text.rstrip("?？.。!！"))
        if match:
            return match.expand(replacement)
    return text


_CONTEXT = [(re.compile(p, re.I), r) for p, r in (
    (r"物体移动时做了(.+?)的功[，,]折合多少(.+)", r"功 \1 转 \2"),
    (r"I['’]m driving at (.+?)\. What['’]s my speed in (.+)", r"speed: \1 to \2"),
    (r"I have (.+?) left\. How much is that in (.+)", r"\1 to \2"),
    (r"It['’]s (.+?) outside\. What['’]s that in (.+)", r"temperature reading: \1 to \2"),
    (r"Please keep (.+?) in (.+?) and confirm the value", r"keep the same unit \1 to \2"),
)]

_DECLARED = {kind: re.compile(context_pattern(pattern), re.I) for kind, pattern in _RULES["kinds"].items()}
_LINEAR_AXES = tuple(re.compile(p,re.I) for p in _RULES["linearAxes"])
_PREDICATES = {
    kind: re.compile("(?:" + _RULES["subject"] + "|" + _RULES["topic"] + ")(?P<cue>" + pattern + ")", re.I)
    for kind, pattern in _RULES["predicate"].items()
}
_TYPED = _RULES["typedQuantity"]
_TYPED_MEASUREMENTS = [(source, kind, re.compile(pattern.replace("{kind}", "(?:" + noun + ")"), re.I))
                       for source, pattern in enumerate(_TYPED["patterns"])
                       for kind, noun in _TYPED["kinds"].items()]
_COMPLETE_MEASUREMENTS = [(kind, re.compile(context_pattern("|".join(patterns)), re.I))
                          for kind, patterns in _RULES["completeMeasurements"].items()]
_LENGTH_QUESTION = re.compile(_RULES["lengthQuestion"], re.I)
_TARGET_FIRST = re.compile(_RULES["targetFirst"], re.I)
_LABEL_QUESTION = re.compile(_RULES["labelQuestion"], re.I)
_FIELD_QUESTION = re.compile(_RULES["fieldQuestion"], re.I)
_SCENES = [(kind, re.compile("(?:" + "|".join(patterns) + r")[，,。.；;] *", re.I))
           for kind, patterns in _RULES["contextSources"].items()]
_SCENE_TARGET = re.compile("|".join(_RULES["contextTargets"]), re.I)
_FRAMING = re.compile(_RULES["framing"], re.I)
_THANKS = re.compile(_RULES["thanks"] + "$", re.I)
_NEGATIVE = re.compile(_RULES["negative"] + r"|\b[a-z]+n['’]t\b|\b(?:cannot|nor)\b", re.I)
_SAME = re.compile(r"keep the same unit|keep the unit unchanged|单位(?:保持)?不变", re.I)


_BYPASS = re.compile(_RULES["unsafe"], re.I)
_OPTIONAL_ROUNDING = re.compile(_RULES["evidence"]["optionalRounding"], re.I)
_UNRELIABLE = re.compile(_RULES["evidence"]["unreliable"], re.I)
_CANCEL = re.compile(_RULES["evidence"]["cancel"], re.I)
_EXCLUDED = re.compile(_RULES["evidence"]["excluded"], re.I)
_UNASSERTED = re.compile("|".join(_RULES["evidence"]["unasserted"]), re.I)
_MISSING_CONVENTION = re.compile(_RULES["evidence"]["missingConvention"], re.I)
MISSING_TEMPERATURE_ROLE = re.compile(_RULES["evidence"]["missingTemperatureRole"], re.I)
_NONCURRENT = re.compile(r"rutherford(?!ium)|historical|deprecated|obsolete|历史单位|已废弃|已弃用|(?<![A-Za-z_])(?-i:Rd)\b", re.I)
_RISE = re.compile(_RULES["rise"], re.I)
_FALL = re.compile(_RULES["fall"], re.I)
_POINT = re.compile(_RULES["point"], re.I)
_DELTA = re.compile(_RULES["interval"] + r"|warmed by|cooled by", re.I)
_NUM = re.compile(NUMBER)
_TARGET_ONLY = re.compile(
    r"(?:(?:please )?(?:convert|express) |(?:请)?(?:把|将)?)"
    r"([0-9]+(?:\.[0-9]+)?) *(?:to|into|换算成|换成|转为|转) *@", re.I)
_NO_AMOUNT = re.compile(
    r"(?:(?:please )?(?:convert |express )?|(?:请)?(?:把|将)?)@ *(?:to|into|→|->|换算成|换成|转为|转) *@", re.I)
# Admit only an explicit direction with a single amount. Unknown surrounding prose
# is not stripped and cannot authorize execution. # and @ are internal markers.
_PREFIX = re.compile(
    r"(?:please |can you |could you )?(?:(?:convert|turn|express|give|what is|how much is|i need|"
    r"a timer ran for|the thermometer reads|"
    r"the temperature is|the temperature reads) )?(?:a |the )?"
    r"(?:(?:temperature )?(?:change|difference|increase|decrease|drop|rise|reading|point|interval|delta) of |"
    r"(?:temperature|temperature reading|temperature difference|temperature change|pressure|length|area|speed|mass|volume|"
    r"keep the same unit|keep the unit unchanged and convert)\s*[:：]? )?|"
    r"(?:我想知道|请问|请)?(?:将|把)?(?:测量记录是|温度计显示|温度计读数为?|温度读数为?|当前读数为?|读数为?|"
    r"长度|面积|时速|压力|时长|质量|体积|能耗|一块地面积是|两次测量的温差为?|温差为?|温度差为?|绝对温度读数|气温为?)?\s*", re.I)
_MIDDLE = re.compile(
    r"(?:temperature (?:difference|change|reading) )?(?:to|in|into|as|equals?|is how large in|amounts to how many|give its duration in|"
    r"what is this reading in|→|->|(?:请|能|可以)?(?:换算|转换|换|转|表示|折合|相当|等|合|是)"
    r"(?:成|为|到|于)?(?:多少|几|同样的)?|改写成|改写为)", re.I)
_SUFFIX = re.compile(r"(?:of change|of difference|的?温差|的?温差是多少|的?温差是多少度|"
                     r"单位(?:保持)?不变|是多少|为多少|呢)?", re.I)

_REVERSE = re.compile(
    r"(?:in @, (?:how much|what) is # ?@|"
    r"(?:when )?(?:converted (?:to|into)|expressed in) (?:units of )?@, # ?@ is|"
    r"(?:(?:can|could|would) you tell me )?how (?:many|much) @ # ?@ equals?)", re.I)
_FORWARD = re.compile(
    r"# ?@ (?:expressed in|converted (?:to|into)) (?:units of )?@(?: is)?", re.I)
_WORK_EQUIVALENCE = re.compile(_RULES["evidence"]["workEquivalence"], re.I)
_WORK_AFTER = re.compile(_RULES["evidence"]["workAfter"], re.I)
_TORQUE = re.compile(r"\btorque\b|力矩|扭矩|转矩", re.I)


def _plain(part):
    return part.strip(" ,，.。?？!！:：;；")


def _direction(shape):
    # Return a source index, never guess direction from dimensions.
    if shape.count("#") != 1 or shape.count("@") != 2:
        return None
    if _REVERSE.fullmatch(_plain(shape)):
        return 1
    if _FORWARD.fullmatch(_plain(shape)):
        return 0
    first, middle, last = shape.split("@")
    if "#" in middle:
        if (re.fullmatch(_RULES["targetQuestion"], first.strip(), re.I)
                and re.fullmatch(_RULES["targetSource"], middle.strip(), re.I)
                and not _plain(last)):
            return 1
        if first.strip() == "用" and re.fullmatch(r"表示\s*#", middle.strip()) and not _plain(last):
            return 1
        return None
    if not first.rstrip().endswith("#"):
        return None
    # Prefix grammar uses spaces between English words but no spaces in CJK.
    prefix = first.rstrip()[:-1].strip()
    if not (_PREFIX.fullmatch(prefix + " ") or _PREFIX.fullmatch(prefix)):
        return None
    if not _MIDDLE.fullmatch(_plain(middle)) or not _SUFFIX.fullmatch(_plain(last)):
        return None
    return 0


def _measurement(shape):
    """Require one value attached to the source and a separate target cue.

    The subject may name an unfamiliar object but a measurement predicate
    must account for its relationship to the value. Never drop a clause.
    """
    first, middle, last = shape.split("@")
    # The complete measurement and target clauses must both match.
    text = _plain(shape)
    for source, kind, pattern in _TYPED_MEASUREMENTS:
        if pattern.fullmatch(text):
            return source, None if kind == "neutral" else kind
    if _TARGET_FIRST.fullmatch(text):
        return 1, "length"
    if _LABEL_QUESTION.fullmatch(text):
        return 0, None
    if _FIELD_QUESTION.fullmatch(text):
        return 1, "duration"
    if _LENGTH_QUESTION.fullmatch(text):
        return 1, "length"
    for kind, pattern in _COMPLETE_MEASUREMENTS:
        if pattern.fullmatch(text):
            # The source is the unit attached to the number. A question
            # may ask for its output before supplying the measured value.
            return int("#" in middle), None if kind == "neutral" else kind
    for kind, pattern in _SCENES:
        match = pattern.match(text)
        if match and _SCENE_TARGET.fullmatch(text[match.end():]):
            return 0, None if kind == "neutral" else kind
    reverse = "#" in middle
    if reverse:
        if not re.fullmatch(_RULES["lead"], first.lstrip(), re.I):
            return None, None
        middle = middle.lstrip(" ,，")
        link = re.match(_RULES["reverse"], middle, re.I)
        if not link or (_plain(last) and not re.fullmatch(_RULES["reverseEnd"], _plain(last), re.I)):
            return None, None
        prefix = middle[link.end():]
    else:
        if not direct_link(_plain(middle), _plain(last)):
            return None, None
        prefix = first
    if not prefix.rstrip().endswith("#"):
        return None, None
    subject = prefix.rstrip()[:-1].strip().rstrip(":：").strip()
    if subject:
        if re.fullmatch(_RULES["standaloneSpeed"], subject, re.I):
            return int(reverse), "speed"
        # A short suffix such as 长 must not steal the ending of 时长.
        matches = [(len(m["cue"]), kind) for kind,predicate in _PREDICATES.items()
                   if (m := predicate.fullmatch(subject)) and kind != "neutral"]
        if matches:
            return int(reverse), max(matches)[1]
        if _PREDICATES["neutral"].fullmatch(subject):
            return int(reverse), None
        return None, None
    return int(reverse), None


def inspect_request(original):
    return _inspect_request(original)


def _unframe(text):
    """Remove only reviewed, neutral opening and closing phrases."""
    start = _FRAMING.match(text).end()
    # A greeting must not absorb the decimal point in "Hello, .5 kg to g".
    if start and text[start-1] in ".," and text[start:start+1].isdigit():
        return text
    return strip_context(_THANKS.sub("", text[start:]).strip())


def _inspect_request(original, *, unframe=True, paired=False):
    if isinstance(original,str) and len(original) <= 512:
        # Check the whole original before a frame can discard a qualifier.
        if stopped := withheld(original):
            return stopped if stopped.reason == "CANCELLED" else _protected_pair(original, stopped)
        note = MISSING_TEMPERATURE_ROLE.search(original)
        if note:
            # An uncertainty clause can only preserve a question already
            # warranted by the entire preceding measurement. It cannot supply
            # missing fields or override a declaration, refusal or withdrawal.
            claim = original[:note.start()]
            result = _measurement_request(claim, unframe=unframe, paired=paired)
            if (result.pending and result.pending.question == "TEMPERATURE_ROLE"
                    and result.pending.unresolved == ("role",)):
                return result
            return result if result.status == "REFUSE" else ask("RESTATE")
    return _measurement_request(original, unframe=unframe, paired=paired)


def _measurement_request(original, *, unframe, paired):
    localized = []
    # A conditional rounding request can be satisfied exactly if the verified
    # result is integral. Never infer a precision or carry it into a new turn.
    rounding = (isinstance(original, str) and len(original) <= 512
                and _OPTIONAL_ROUNDING.search(original.strip()))
    text = original.strip()[:rounding.start()] if rounding else original
    frame = request_frame(text)
    if frame:
        # Both labels are whole units. Apply the ordinary pair policy, including
        # historical, convention, kind and temperature gates. Evidence belongs
        # to the actual message, even when the target occurs first.
        pair = frame["value"] + " " + frame["source"] + "换成" + frame["target"]
        result = _parse(pair, [], unframe=unframe, paired=paired)
        if result.status == "READY":
            spans = tuple(Mention(k,*frame.span(k)) for k in ("value","source","target"))
            result = replace(result,literals=spans)
    else:
        result = _parse(text, localized, unframe=unframe, paired=paired)
    if rounding:
        if result.pending:
            return ask("RESTATE")
        result = replace(result, integer_only=True)
    if result.status != "READY" and not result.pending:
        return result
    fields = result.pending or Fields(*result.quantity,work_expression=result.work_expression)
    if result.status == "READY" and not {fields.source, fields.target} <= _PHRASE_IDS:
        # A contextual spelling cannot authorize an otherwise unavailable route.
        plan = prepare_conversion({"value": fields.value, "from": fields.source, "to": fields.target,
                                   "quantity_kind": fields.kind, "role": fields.role})
        if plan["decision"] != "READY":
            return Intent(plan["decision"], plan["reason"])
        if plan["inputs"] != result.arguments():
            return ask("CANDIDATE_MISMATCH")
    return replace(result, literals=result.literals or tuple(localized) or mentions(original, fields))


# The large directory is indexed by whole fields, never scanned as 33k
# patterns at every character. Only an explicit, complete request qualifies.
_PHRASE_IDS = frozenset("cx:"+uid for group in _VOCAB.values() for uid, *_ in group if uid)
_PAIR = re.compile(
    rf"\s*(?:(?:please\s+)?(?:convert|express)\s+|(?:请)?(?:把|将|换算)?\s*)?"
    rf"(?P<value>{NUMBER})(?:\s+|(?=[^\s\d.,+−-]))(?P<source>\S(?:.{{0,190}}?\S)?)"
    r"(?:\s+(?:to|into|in)\s+|\s*(?:换算成|换算为|换成|换为|转为|转成|转|→|等于多少)\s*)"
    r"(?P<target>\S(?:.{0,190}?\S)??)[.?!。？！]?\s*", re.I)


def _whole_phrase(token):
    return any(i == 0 and j == len(token) for i,j,_ in scan(token))


def _directory_request(text):
    if "cx:" not in text:
        pairs = list(literal_pairs(text))
        if len(pairs)>1:
            return ask("UNIT_PAIR")
        if pairs:
            value, left, right, spans = pairs[0]
            if len(left)>1 or len(right)>1:
                return Intent("CLARIFY", "UNIT_CONVENTION", left if len(left)>1 else right)
            a,b = left[0],right[0]
            if any(lookup_unit(uid)[0]["usage_status"]!="current" for uid in (a,b)):
                return deny("CURRENT_UNITS_ONLY")
            if not ({a,b} <= _PHRASE_IDS and all(
                    _whole_phrase(text[m.start:m.end]) for m in spans[1:])):
                plan = prepare_conversion({"value": value, "from": a, "to": b})
                if plan["decision"]!="READY":
                    if plan["reason"] == "DIFFERENT_KINDS" and (
                            lookup_unit(a, quantity_kind=KINDS[b]) or lookup_unit(b, quantity_kind=KINDS[a])):
                        return ask("KIND_CONFLICT")
                    return Intent(plan["decision"],plan["reason"])
                args=plan["inputs"]
                return Intent("READY", quantity=(args["value"],a,b,args["quantity_kind"],args["role"]),
                              literals=spans)
    match = _PAIR.fullmatch(text)
    if not match:
        return None
    tokens = [match[name] for name in ("source","target")]
    # Keep the existing contextual grammar and its resumable questions for
    # reviewed forms (including N*m, 斤 and 升, which have catalog homographs).
    reviewed = [_whole_phrase(token) for token in tokens]
    if all(reviewed):
        return None
    rows = [lookup_unit(token) for token in tokens]
    # Some reviewed units intentionally have no bare symbol in prose.
    # Allow an exact symbol when the other field establishes its kind.
    companion = any(reviewed) and all(len(r) == 1 for r in rows) and (
        rows[0][0]["quantity_kind"] == rows[1][0]["quantity_kind"])
    if not companion and not any(token.startswith("cx:") or (options and all(
            x["unit_id"] not in _PHRASE_IDS for x in options)) for token,options in zip(tokens,rows)):
        return None
    plan = prepare_conversion({"value":match["value"], "from":tokens[0], "to":tokens[1]})
    if plan.get("reason") == "UNKNOWN_UNIT":
        return ask("RESTATE") if any(t.startswith("cx:") for t in tokens) else None
    if plan["decision"] != "READY":
        if plan["reason"] == "UNIT_CONVENTION":
            return Intent("CLARIFY", "UNIT_CONVENTION", tuple(plan["choices"]))
        return Intent(plan["decision"], plan["reason"])
    data = plan["inputs"]
    # No implicit historical units or reinterpretations of product notation.
    if plan.get("work_in_joules"):
        return ask("WORK_OR_TORQUE")
    if any(x["usage_status"] != "current" and x["unit_id"] in (data["from_unit_id"],data["to_unit_id"])
           for options in rows for x in options):
        return deny("CURRENT_UNITS_ONLY")
    quantity = tuple(data[k] for k in ("value","from_unit_id","to_unit_id","quantity_kind","role"))
    spans = tuple(Mention(name,*match.span(name)) for name in ("value","source","target"))
    return Intent("READY", quantity=quantity, literals=spans)


def withheld(text):
    """Check the whole turn before treating a prefix as a subject or inheriting a field."""
    if _CANCEL.search(text):
        return deny("CANCELLED")
    if _EXCLUDED.search(text):
        return ask("RESTATE")
    return None


def _protected_pair(original, fallback):
    # "rounded basis" and "without chet" occur in complete historical
    # names. Refine the stop reason only. Never authorize a guarded turn.
    for _, left, right, _ in literal_pairs(original):
        if len(left) == len(right) == 1 and any(
                lookup_unit(uid)[0]["usage_status"] == "historical" for uid in (*left, *right)):
            return deny("CURRENT_UNITS_ONLY")
    return fallback


def _parse(original, evidence, *, unframe, paired):
    if not isinstance(original, str) or not original.strip() or len(original) > 512:
        return deny("INVALID_REQUEST")
    # "Not specified" can deny a convention rather than the reading. Only
    # remove this complete final clause for one matching ambiguous family.
    missing = _MISSING_CONVENTION.search(original)
    if missing:
        claim = original[:missing.start()]
        families = [claim[a:b] for a, b, unit in scan(claim) if unit[0] is None]
        label = missing[2] and missing[2].lower()
        if (len(families) != 1 or (missing[1] and missing[1] != families[0])
                or (label and families[0].lower() not in (label, label+"s"))):
            return ask("RESTATE")
        original = claim
    text = _normalize(original)
    if _BYPASS.search(text):
        return _protected_pair(original, deny("VERIFICATION_REQUIRED"))
    if _NONCURRENT.search(text):
        return deny("CURRENT_UNITS_ONLY")
    # A catalog ID may end in an English word (e.g. cx:uP followed by
    # "to"). Only a complete, literal ID pair can have this interpretation.
    if not missing and "cx:" in original:
        pair = _PAIR.fullmatch(original)
        if pair and all(re.fullmatch(r"cx:[A-Za-z0-9_]+",pair[field])
                        for field in ("source","target")):
            directory = _directory_request(original)
            if directory is not None:
                return directory
    # Neither a literal match nor the candidate establishes that this was
    # an actual reading. Inspect the claim before removing any context.
    if (_UNASSERTED.search(original) or (text != original and _UNASSERTED.search(text))
            or _UNRELIABLE.search(text)):
        return _protected_pair(original, ask("RESTATE"))
    if not missing:
        # A column title may clarify the quantity but cannot settle a
        # convention. Permit a question only, with no executable fallback.
        column = re.match(r"^(?:距离|长度|里程|高度|宽度)(?:一栏|栏|字段)(?:填写了|填了|写了|记为|填的是) *",original)
        if column:
            pairs = list(literal_pairs(original[column.end():]))
            if len(pairs)==1:
                _, left, right, _ = pairs[0]
                if len(left)>1 and len(right)==1 and all(
                        lookup_unit(uid,quantity_kind="length") for uid in (*left,*right)):
                    return Intent("CLARIFY","UNIT_CONVENTION",left)
        directory = _directory_request(original)
        if directory is not None:
            return directory
    if unframe:
        text = polite(fresh_clause(_unframe(text)))
    if paired:
        text = project_measurement(text)
    # Whole-clause localized grammar produces only a decimal and two checked
    # symbols. Keep all policy, identity and semantic checks on the common path.
    localized = localized_request(text, original=original, evidence=evidence)
    if localized is not None:
        if isinstance(localized, Problem):
            return Intent("CLARIFY", localized.code, detail=localized.detail)
        text = localized
    # Ignore signs only within a complete numeric token. Ranges, extra signs,
    # locale conflicts and arithmetic still have to fail the whole-clause check.
    masked_numbers = _NUM.sub("#", text)
    if any(char in text for char in "#@") or re.search(r"[-−+.,]#|#\s*[%/×*+]|##", masked_numbers):
        return deny("UNSUPPORTED_NUMBER")
    hits = list(scan(text))
    # Keep a bounded choice set only after checking the entire measurement,
    # including direction, numeric constraints and kind. Never pick a default.
    choices = ()
    ambiguous = [item for _,_,item in hits if item[0] is None]
    if ambiguous:
        options = ambiguous[0][2]
        choices = tuple("cx:"+uid for uid in options)
        possible = {KINDS.get(uid) for uid in choices}
        if len(ambiguous)!=1 or len(possible)!=1 or None in possible:
            return ask("UNIT_CONVENTION", options)
        unit_kind, = possible
        hits = [(a,b,item if item[0] else (unit_kind,None)) for a,b,item in hits]
    # Ignore a parenthesized alternative spelling only if it is identical to
    # the adjacent unit. Never collapse two units separated by a conversion verb.
    units, pieces, pos = [], [], 0
    for start, end, item in hits:
        segment = text[pos:start]
        if units and units[-1] == item and segment.strip() == "(" and text[end:end+1] == ")":
            pos = end + 1
            continue
        pieces.extend([segment, "@"])
        units.append(item)
        pos = end
    shape = "".join(pieces + [text[pos:]])
    kinds = {kind for kind, _ in units}
    product = "product" in kinds
    needs_work = False
    work_question = False
    if product and kinds <= {"product", "energy"}:
        if _TORQUE.search(text):
            return deny("DIFFERENT_KINDS")
        # The pinned cx:N_m means torque. Only a user-declared work product
        # can be written in joules before asking the SDK to verify the ID pair.
        parts = shape.split("@")
        # A label attached to the joule side does not resolve the product.
        for index, (unit_kind, _) in enumerate(units, 1):
            if unit_kind == "product":
                parts[index] = _WORK_AFTER.sub("", parts[index])
        declared = work_prefix("@".join(parts))
        # Only this complete question explicitly attributes the source product
        # to work. Merely calling the destination "joules of work" is insufficient.
        work_question = (len(units) == 2 and units[0][0] == "energy" and units[1][0] == "product"
                         and bool(_WORK_EQUIVALENCE.fullmatch(_NUM.sub("#", _plain(shape)))))
        needs_work = declared == shape and not work_question
        shape = declared
    elif len(kinds) > 1:
        # A pure unit conversion explicitly rules out a physical model.
        if re.search(_RULES["unitsOnly"], text, re.I):
            return deny("DIFFERENT_KINDS")
        return incompatible(kinds)
    # An introductory statement about a shared unit cannot override either side.
    if len(units)==3 and not product and not choices:
        column = without_column(_plain(shape))
        if column and units[1] == units[2]:
            shape = column
            units.pop(1)
        elif repeated_volume_target(_NUM.sub("#", _plain(shape)), units):
            # The middle token is a label for the explicitly requested unit.
            shape = _NUM.search(shape)[0] + " @ to @"
            units.pop(1)
        pair = same_unit_pair(_plain(shape))
        if pair is not None:
            if len(set(units)) != 1:
                return ask("IDENTITY_CONFLICT")
            shape = pair
            units.pop(0)
    if len(units) != 2:
        if len(units)==1 and not product:
            # A missing target may coexist with a pending region or temperature role.
            target_only = _TARGET_ONLY.fullmatch(_plain(shape))
            if target_only and not choices and valid_amount(target_only[1]):
                kind, target = units[0]
                return bind_fields(Fields(amount(target_only[1]), None, target, kind,
                                          None if kind=="temperature" else "scalar"))
            partial = re.fullmatch(
                r"(?:please )?(?:convert|express) (?:a |the )?(duration|length|mass|volume|pressure|speed|area) "
                r"of ([0-9]+(?:\.[0-9]+)?) *@", _plain(shape), re.I)
            if partial and valid_amount(partial[2]):
                kind, source = units[0]
                if partial[1].lower() != kind:
                    return ask("KIND_CONFLICT")
                return bind_fields(Fields(amount(partial[2]), source, None, kind, "scalar", choices))
            match = missing_target(_plain(shape))
            if match and valid_amount(match[1]):
                kind, source = units[0]
                if "延迟时间" in shape and kind!="duration":
                    return ask("KIND_CONFLICT")
                return bind_fields(Fields(amount(match[1]), source, None, kind,
                                          None if kind=="temperature" else "scalar", choices))
            kind, source = units[0]
            numbers = _NUM.findall(shape)
            if (len(numbers)==1 and valid_amount(numbers[0]) and not _NEGATIVE.search(shape)
                    and not any(k != kind and p.search(shape) for k,p in _DECLARED.items())
                    and wants_conversion(_NUM.sub("#",_plain(shape)),kind)):
                return bind_fields(Fields(amount(numbers[0]), source, None, kind,
                                          None if kind=="temperature" else "scalar", choices))
        return ask("UNIT_CONVENTION",options) if choices else ask("UNIT_PAIR")
    magnitudes = _NUM.findall(shape)
    missing_amount = not magnitudes and _NO_AMOUNT.fullmatch(_plain(shape))
    if len(magnitudes) != 1 and not missing_amount:
        return ask("AMOUNT")
    value, kind = None if missing_amount else magnitudes[0], units[0][0]
    if value is not None:
        value = amount(value)
        if value is None or (value.startswith("-") and kind != "temperature"):
            return deny("VALUE_OUTSIDE_POLICY")
    shape = _NUM.sub("#", shape)
    # Resolve only the complete typed construction. Bare "average" still
    # requests arithmetic and a standalone "interval" can mean temperature.
    alias = _TYPED["aliases"].get(kind)
    if (alias and alias in shape.lower() and any(
            k == kind and p.fullmatch(_plain(shape)) for _, k, p in _TYPED_MEASUREMENTS)):
        shape = re.sub(alias, kind, shape, count=1, flags=re.I)
    # An identity assertion constrains both units. It cannot rewrite a target.
    # Qualifier normalization can remove "wide" before a conflicting
    # question about the height. Compare the two axes first.
    if kind=="length" and sum(bool(p.search(shape)) for p in _LINEAR_AXES)>1:
        return ask("KIND_CONFLICT")
    original_shape = qualifiers(_plain(shape), kind)
    if original_shape != _plain(shape):
        shape = original_shape
    bare = strip_identity(original_shape)
    if bare != original_shape:
        if units[0] != units[1] or product or choices:
            return ask("IDENTITY_CONFLICT")
        shape = bare
    contrast = re.fullmatch(r"(?:下一栏|这里|这次)?(?:记录的是|是)温度读数[，,]不是(?:温升|温差|变化量)[。.]"
                            r"数值(?:也)?是\s*# ?@[，,](?:仍然|仍|还是)?(?:填|用|写成)@[。！？]?", shape)
    if needs_work and re.search(r"\bdoes not specify (?:the )?(?:quantity|kind)\b", shape, re.I):
        return ask("WORK_OR_TORQUE")
    comparison = comparison_text(shape,kind)
    if ("还是" in shape or "this one" in shape.lower()) and _measurement(shape)[0] is not None:
        comparison = re.sub(r"(express|convert) this one (in|to) @",r"\1 it \2 @",comparison,flags=re.I)
        if kind == "temperature" and "读到的是" in shape:
            comparison = re.sub(r"还是(?=换(?:算)?[成为] *@)", "", comparison)
    if (not contrast and _NEGATIVE.search(comparison)
            and not (paired and re.fullmatch(_RULES["evidence"]["conditional"], _plain(shape), re.I)
                     and not _NEGATIVE.search(re.sub(r" if ", " ", shape, count=1, flags=re.I)))):
        return ask("SIMPLE_REQUEST")
    # Parse the clauses without consulting the proposed fields. A form
    # constraint supplies no intent by itself. Require an independent
    # candidate and complete literal evidence before accepting that path.
    framed = strip_fronted_context(_plain(shape))
    if conflicting_property(framed, kind):
        return ask("KIND_CONFLICT")
    clauses = None if product or missing_amount else compose(
        framed, kind, rate_question=kind == "speed" and is_speed_question(text))
    if paired and not (clauses or choices or product or missing_amount):
        target_label = text[hits[-1][0]:hits[-1][1]]
        clauses = observation_request(_plain(shape), kind, split_target="多少" in target_label)
    if clauses and clauses.needs_candidate:
        # Keep independently recognized directives such as 系统要求填.
        # A bare constraint cannot fall through to a looser clause frame.
        if not paired:
            if choices:
                return ask("UNIT_CONVENTION", options)
            if _measurement(shape)[0] != clauses.source:
                return Intent("CLARIFY", "SIMPLE_REQUEST", detail="FORM_REQUEST")
        if choices or len(hits) != 2 or hits[0][2] == hits[1][2]:
            return ask("SIMPLE_REQUEST")
    if work_question:
        source = 1
    elif clauses:
        source = clauses.source
    elif missing_amount:
        source = 0
    else:
        source = _direction(shape)
    implied = clauses.kind if clauses else None
    if source is None:
        source, implied = _measurement(shape)
    if source is None:
        source, implied = clause_direction(_plain(shape))
    if source is None:
        source, implied = components(_plain(shape))
    if source is None:
        source, implied = requested_direction(_plain(shape), paired=paired or bool(choices) or needs_work)
    if source is None and (paired or choices or needs_work):
        source = paired_evidence(_plain(shape))
    if source is None:
        if choices:
            return ask("UNIT_CONVENTION",options)
        return ask("WORK_OR_TORQUE" if needs_work else "SIMPLE_REQUEST")
    notation = ()
    if product:
        kind = "energy"
        notation = tuple(side for side, index in (("from", source), ("to", 1-source))
                         if units[index][0] == "product")
        units = [("energy", None if needs_work else "cx:J") if k == "product" else (k, uid) for k, uid in units]
    if (implied and implied != kind) or any(
            declared != kind and pattern.search(framed if clauses else shape)
            and not (declared == "temperature" and _FIELD_QUESTION.fullmatch(_plain(shape)))
            for declared, pattern in _DECLARED.items()):
        return ask("KIND_CONFLICT")
    if (kind != "length" and "留边" in shape) or (kind != "temperature" and re.search(
            r"升温|降温|温升|温降|温度读数|温差|\b(?:cooled|warmed) by\b", shape, re.I)):
        return ask("KIND_CONFLICT")
    identity = _SAME.search(text) or re.search(r"(?:仍然|仍旧|依然|继续)(?:用|以)|the units (?:match|are identical|are the same)", text, re.I)
    if identity and (units[0] != units[1] or len(notation) == 1):
        return ask("IDENTITY_CONFLICT")
    role = "scalar"
    if kind == "temperature":
        if _RISE.search(text) and _FALL.search(text):
            return ask("RESTATE")
        point = bool(_POINT.search(text) or re.search(r"\b(?:temperature is|point of)\b", text, re.I))
        delta = bool(_DELTA.search(text)) and not contrast
        if point and delta:
            return ask("TEMPERATURE_ROLE")
        role = "point" if point else "interval" if delta else None
    fields = Fields(value, units[source][1], units[1-source][1], kind, role, choices, notation)
    if clauses and clauses.needs_candidate:
        spans = {m.field for m in mentions(original, fields)}
        if not {"value", "source", "target"} <= spans:
            return ask("SIMPLE_REQUEST")
    return bind_fields(fields)
