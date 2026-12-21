"""Bind one literal amount to one adjacent source and one requested target.

The rules are shared with MCP discovery. No model value, unreviewed trailing
clause or bare pair of dimensionally compatible units is evidence of intent.
"""
import re
from typing import NamedTuple, Optional

from .units import _RULES, context_pattern, scan
from .components import (TERMS, component_goal, component_subject, component_tail,
                         explicit_relation, fronted_measurement)

_RULE = _RULES["evidence"]
_SOURCE = re.compile("|".join(_RULE["source"]), re.I)
_TARGET = re.compile(context_pattern("|".join(_RULE["target"])), re.I)
_ASIDE = re.compile(_RULE["aside"], re.I)
_LEAD = re.compile(_RULE["lead"], re.I)
_BRIDGE = re.compile("^(?:" + _RULE["bridge"] + ")", re.I)
_QUESTION_END = re.compile(_RULE["tails"], re.I)
_CONFLICT = re.compile(_RULE["conflict"], re.I)
_CONDITION = re.compile(_RULE["conditional"], re.I)
_JOIN = re.compile(_RULE["join"])
_CONTEXT = _RULES["context"]
_OBS = _CONTEXT["observations"]


def _observation_patterns(slot):
    return {kind: re.compile(context_pattern(pattern), re.I) for kind, pattern in _OBS[slot].items()}


_LEADS = _observation_patterns("lead")
_READING_CUES = _observation_patterns("cue")
_TAILS = _observation_patterns("tail")
_GOAL = re.compile(context_pattern(_OBS["goal"]), re.I)
_MEASUREMENTS = [(kinds.split("|"), re.compile(context_pattern(pattern), re.I))
                 for kinds, pattern in _CONTEXT["measurements"].items()]
ITEMS = {kind:context_pattern(pattern) for kind,pattern in _CONTEXT["items"].items()}


def _item_patterns(name):
    return {kind:re.compile(_CONTEXT[name].replace("{item}",item), re.I)
            for kind,item in ITEMS.items()}


_ITEM_QUESTION = _item_patterns("itemQuestion")
_ITEM_MEASUREMENT = _item_patterns("itemMeasurement")
_MEASURED = {kind: re.compile(context_pattern(pattern), re.I)
             for kind, pattern in _CONTEXT["measuredClauses"].items()}
_MARKED_ITEM = _item_patterns("markedItem")
_PROPERTY = {kind:re.compile(_CONTEXT["propertyQuestion"].replace("{property}", terms),re.I)
             for kind,terms in _CONTEXT["properties"].items()}
_CONTENTS = re.compile(context_pattern(_CONTEXT["contents"]), re.I)
_BLOCKED_SUBJECT = re.compile(_CONTEXT["subjectConflict"], re.I)
_COLUMN = re.compile(_CONTEXT["column"])
_COLUMN_QUESTION = re.compile(_CONTEXT["columnQuestion"])
_SUBJECT = _CONTEXT["subject"]
_FIELD_NAMES = _CONTEXT["fieldNames"]
_DIMENSION_QUESTIONS = {kind: re.compile(_CONTEXT["dimensionQuestion"].replace("{question}", pattern))
                        for kind, pattern in _CONTEXT["dimensionQuestions"].items()}
_FIELD_REQUEST = {kind: re.compile("|".join(_CONTEXT["fieldRequests"]).replace(
    "{field}", "(?:" + names + ")"), re.I) for kind,names in _FIELD_NAMES.items()}
_OBSERVATIONS = [
    (kind, re.compile(_SUBJECT + r"?(?P<term>(?:" + names + ")" + _CONTEXT["fieldLink"] + ")", re.I))
    for kind,names in _FIELD_NAMES.items()]
_OBSERVATIONS.extend((kind, re.compile(_SUBJECT + "(?P<term>" + predicate + ")", re.I))
                     for table in (_CONTEXT["relations"], _RULES["predicate"])
                     for kind,predicate in table.items())
_QUALIFIERS = [(kind, re.compile(context_pattern(pattern), re.I)) for kind, pattern in _CONTEXT["qualifiers"]]
_VOLUME_COLUMN = re.compile(_CONTEXT["volumeColumn"])
_SPEED_COLUMN = re.compile(_CONTEXT["speedColumn"])
_OPENER = re.compile(context_pattern("|".join(_CONTEXT["openers"])), re.I)
_TOPICS = [(kind, re.compile(pattern, re.I)) for kind,pattern in _CONTEXT["topicKinds"].items()]
_CUES = [(kind, re.compile(context_pattern(pattern), re.I)) for kind, pattern in _CONTEXT["source"].items()]
_REQUEST = re.compile(context_pattern("|".join(_CONTEXT["request"])), re.I)
_CONSTRAINT = re.compile("|".join(_CONTEXT["constraint"]), re.I)
_SUFFIX = re.compile(_CONTEXT["suffix"], re.I)
_AMOUNT = re.compile(r"(.*?)# *@")
_MOTION = re.compile(_CONTEXT["motion"])
_MOTION_RATE = re.compile(_CONTEXT["motionRate"], re.I)
_THERMAL_REQUEST = re.compile(_CONTEXT["thermalRequest"], re.I)
_LINK = re.compile("|".join(_RULES["link"]), re.I)
_TAIL = re.compile(_RULES["tail"], re.I)
_RATE_QUESTION = re.compile(_RULES["rateQuestion"])
_SPEED_REQUEST = re.compile(_RULES["speedRequest"])
_ID = re.compile("^(?:" + _RULE["identity"] + ")", re.I)
_ID_END = re.compile(_RULE["identityTail"], re.I)
_EXPLICIT = re.compile(_RULE["onlyWork"], re.I)
_KINDS = [(kind, re.compile(p, re.I)) for kind, p in _RULE["evidenceKind"].items()]
_DIRECT = re.compile(
    r"(?:请|麻烦|用|折|合多少|等于|转|换|改|以|表示|相当|多少|@数|how |what(?: |['’]s )|please |can |could |would |"
    r"(?:i|we) (?:need|want|require) (?:@ for |the (?:answer|result) in @|"
    r"(?:it|that) in @)|convert |express |give |report |show |write |put |in |to )", re.I)


def work_prefix(text):
    return _EXPLICIT.sub("", text, count=1)


def qualifiers(shape, kind):
    """Keep every amount and unit token. Remove only reviewed display modifiers."""
    for scope, pattern in _QUALIFIERS:
        if scope in ("any", kind):
            shape = pattern.sub(r"\1", shape, count=1)
    return shape


def repeated_volume_target(shape, units):
    return (units[0][0] == "volume" and units[1] == units[2]
            and _VOLUME_COLUMN.fullmatch(shape))


def without_column(shape):
    """Only a reviewed form label may precede a second, explicit target."""
    parts = _JOIN.split(shape)
    if (len(parts) == 3 and not _BLOCKED_SUBJECT.search(parts[1]) and _COLUMN.fullmatch(parts[1])
            and "@" in parts[2] and _COLUMN_QUESTION.fullmatch(parts[2])):
        return parts[0] + "，" + parts[2]
    return None


def _observation(cue):
    """A topic has no numerical authority. Require its entire measurement relation."""
    if _BLOCKED_SUBJECT.search(cue):
        return None
    terms = [(len(m["term"]), kind, m) for kind, pattern in _OBSERVATIONS
             if (m := pattern.fullmatch(cue))]
    if not terms:
        return None
    # Prefer the most specific term, e.g. 温度读数 over 读数, 时长 over 长.
    return max(terms, key=lambda term: (term[0], term[1] != "neutral"))


def observation(cue, unit_kind):
    term = _observation(cue)
    if not term:
        return None
    kind = term[1]
    if "|" in kind:
        return unit_kind if unit_kind in kind.split("|") else None
    return kind


def same_observation(original, cue, kind):
    """Check a definite reference to a previously measured subject."""
    cue = cue.casefold()
    if _CONFLICT.search(cue) or _BLOCKED_SUBJECT.search(cue):
        return False
    if re.fullmatch(r"(?:the |my )?(?:meter|gauge|display|instrument) (?:actually|now|really) "
                    r"(?:reads|shows|says|displays)|(?:仪表|仪器|表盘)(?:实际|现在|目前)显示", cue):
        return True
    clean = re.sub(r" (?:actually|now|really) ", " ", cue, count=1)
    clean = re.sub(r"(?<=[一-龥])(?:其实|实际|现在)(?=[一-龥])","",clean,count=1)
    match = _observation(clean)
    if not match or _measurement_kind(clean,kind) != kind:
        return False
    subject = clean[:match[2].start("term")].strip()
    if subject == "it":
        return clean != cue
    name = re.fullmatch(r"(?:the|this|that) (?:same )?([a-z]+(?: [a-z]+){0,3})", subject)
    zh = re.fullmatch(r"(?:(?:这|那|一)(?:个|只|件|根|条|段|辆|台|袋|块|包|瓶|杯)?)?([一-龥]{1,8})", subject)
    if not (name or zh):
        return False
    # Require the same head noun (and any repeated modifiers) in the
    # original subject, not just any word from the old request.
    head = re.split(r"[0-9]", original.casefold(), maxsplit=1)[0].strip()
    prior = _observation(head)
    if not prior or _measurement_kind(head,kind) != kind:
        return False
    topic = head[:prior[2].start("term")].strip()
    if name:
        return topic.endswith(" " + name[1])
    if len(zh[1])<2 or (subject==zh[1] and clean==cue):
        return False
    base = re.sub(r"^(?:这|那|一)(?:个|只|件|根|条|段|辆|台|袋|块|包|瓶|杯)?","",topic)
    return base == zh[1]


def field_request(text, unit_kind):
    if unit_kind in _PROPERTY and _PROPERTY[unit_kind].fullmatch(text):
        return True
    if unit_kind in _DIMENSION_QUESTIONS and _DIMENSION_QUESTIONS[unit_kind].fullmatch(text):
        return True
    return any(pattern.fullmatch(text) for kind, pattern in _FIELD_REQUEST.items()
               if kind in (unit_kind, "neutral"))


def conflicting_property(shape, kind):
    """A named property constrains all fallback paths, including direct links."""
    for clause in _JOIN.split(shape):
        before, _, rest = clause.partition("@")
        query = rest.lstrip() if "#" in before and rest.count("@")==1 else clause
        for patterns in (_PROPERTY, _DIMENSION_QUESTIONS):
            if any(p.fullmatch(query) for p in patterns.values()) and not (
                    kind in patterns and patterns[kind].fullmatch(query)):
                return True
    return False


def output_request(text, kind):
    """Recognize only a single direct target clause, without inferring its unit."""
    if text.count("@") != 1 or "#" in text or conflicting_property(text, kind):
        return False
    link, tail = text.split("@")
    return bool(direct_link(link.strip(), tail.strip()) or _REQUEST.fullmatch(text)
                or field_request(text, kind)
                or (kind == "temperature" and _THERMAL_REQUEST.fullmatch(text)))


def strip_context(text):
    """Consume one reviewed activity, never arbitrary words before a comma."""
    match = _OPENER.match(text)
    if not match or (match[0][-1] in ".," and text[match.end():match.end()+1].isdigit()):
        return text
    remainder = text[match.end():]
    # A purpose naming a physical quantity still constrains the measurement.
    # Never discard a conflicting label or a second unit in an aside.
    for kind, cue in _TOPICS:
        if cue.search(match[0]) and ("@" in remainder or any(u[0]!=kind for _,_,u in scan(remainder))):
            return text
    return remainder


def direct_link(link, tail):
    return bool(_LINK.fullmatch(link) and _TAIL.fullmatch(tail))


class Clauses(NamedTuple):
    source: int
    kind: Optional[str]
    needs_candidate: bool


def reading_parts(shape, kind):
    """Separate optional background, measured subject, contents and requested output.

    Each nonempty fragment needs a positive match of the same kind. The caller
    checks the subject and output, including any dialogue-specific references.
    """
    if shape.count("#") != 1:
        return None
    before, after = shape.split("#")
    prefix = _JOIN.split(before, maxsplit=1)
    if len(prefix)==2 and kind in _LEADS and _LEADS[kind].fullmatch(prefix[0].strip()):
        before = prefix[1]
    parts = [s.strip() for s in _JOIN.split("#"+after)]
    if len(parts)>2 or not all(parts):
        return None
    match = re.fullmatch(r"([^@#]*)# *@(.*)", before + parts[0])
    if not match:
        return None
    subject, tail = (s.strip() for s in match.groups())
    goal = parts[1] if len(parts) == 2 else ""
    if not goal and "@" in tail:
        goal, tail = tail, ""
    if tail and not (component_tail(tail,kind) or (kind in _TAILS and _TAILS[kind].fullmatch(tail))):
        return None
    return subject, goal


def reading_subject(subject, kind):
    return kind in _READING_CUES and bool(_READING_CUES[kind].fullmatch(subject))


def reading_goal(goal, kind):
    if kind == "speed" and re.fullmatch(r"what speed (?:is|would) (?:that|this|it)(?: be)? in @", goal, re.I):
        return True
    return bool(_GOAL.fullmatch(goal) or output_request(goal, kind) or component_goal(goal,kind))


def observation_request(shape, kind, *, split_target=False):
    if _CONFLICT.search(shape):
        return None
    # A typed activity may introduce any already supported measurement.
    # Only a single fully matched, unit-free preface can be removed.
    prefix = _JOIN.split(shape, maxsplit=1)
    if len(prefix)==2 and kind in _LEADS and _LEADS[kind].fullmatch(prefix[0].strip()):
        existing = compose(prefix[1].strip(), kind)
        if existing and existing.kind in (None, kind):
            return Clauses(existing.source, kind, True)
    parts = reading_parts(shape, kind)
    if parts and (reading_subject(parts[0],kind) or component_subject(parts[0],kind)) and (
            reading_goal(parts[1], kind) or (split_target and parts[1] in ("@","那会儿@","这时@","当时@"))):
        return Clauses(0, kind, True)
    return None


def strip_fronted_context(shape):
    """Keep the same reviewed context out of binding and kind inference."""
    # A fronted request can precede a complete activity + measurement.
    # Strip only a reviewed opener at that boundary, never an arbitrary aside.
    boundary = _JOIN.search(shape)
    if boundary and shape[:boundary.start()].count("@") == 1 and "#" not in shape[:boundary.start()]:
        shape = shape[:boundary.end()] + strip_context(shape[boundary.end():])
    return shape


def _measurement_kind(cue, unit_kind):
    if unit_kind in _MARKED_ITEM and _MARKED_ITEM[unit_kind].fullmatch(cue):
        return unit_kind
    # An activity may describe distance, elapsed time or speed. Only the
    # dimensions explicitly supported for that relation are interchangeable.
    for kinds, pattern in _MEASUREMENTS:
        if pattern.fullmatch(cue):
            if _BLOCKED_SUBJECT.search(cue):
                return None
            return unit_kind if unit_kind in kinds else kinds[0]
    if unit_kind in ("mass", "volume") and _CONTENTS.fullmatch(cue):
        return unit_kind
    # "I covered" can describe distance or an explicitly stated rate.
    if unit_kind == "speed" and _MOTION_RATE.fullmatch(cue):
        return "speed"
    return next((k for k, p in _CUES if p.fullmatch(cue)), None) or observation(cue, unit_kind)


_CONVERT_ONLY = re.compile(
    r"(?:(?:can|could|would) you (?:please )?|please )?convert (?:it|that|this|this measurement)"
    r"(?: for me|,? please)?|(?:请|麻烦)?(?:帮我)?(?:换算|转换)(?:一下|下)?(?:单位)?(?:可以吗|好吗)?", re.I)


def wants_conversion(shape, kind):
    """Keep a single asserted measurement only for an explicit conversion request."""
    parts = _JOIN.split(shape)
    if len(parts) != 2 or _CONFLICT.search(shape) or not _CONVERT_ONLY.fullmatch(parts[1]):
        return False
    measured = _AMOUNT.fullmatch(qualifiers(parts[0].strip(),kind))
    if not measured:
        return False
    cue = measured[1].strip()
    return not cue or _measurement_kind(cue,kind) in ("neutral",kind)


def compose(shape, unit_kind, *, rate_question=False) -> Optional[Clauses]:
    """Bind a measured source and an explicit request or a form requirement."""
    if _CONFLICT.search(shape):
        return None
    if explicit_relation(shape, unit_kind):
        return Clauses(0,unit_kind,False)
    if fronted_measurement(shape,unit_kind):
        return Clauses(1,unit_kind,False)
    # A typed measurement and a direct imperative supply the full request
    # even when the client delegates tool selection without model fields.
    if unit_kind in TERMS and shape.count("@")==2:
        slots = reading_parts(shape,unit_kind)
        if (slots and TERMS[unit_kind]["directive"].fullmatch(slots[1])
                and component_subject(slots[0],unit_kind)):
            return Clauses(0,unit_kind,False)
    if unit_kind in _ITEM_QUESTION and _ITEM_QUESTION[unit_kind].fullmatch(shape):
        return Clauses(1,unit_kind,False)
    parts = [s.strip() for s in _JOIN.split(shape)]
    if len(parts) == 1:
        head, _, tail = shape.partition("@")
        if "#" not in head:
            return None
        parts = [head + "@", tail.strip()]
    explicit = len(parts) == 3 and _SUFFIX.fullmatch(parts[-1])
    if (explicit and _COLUMN.fullmatch(parts[1]) and _BLOCKED_SUBJECT.search(parts[1])):
        return None
    if explicit:
        parts.pop()
    if len(parts) != 2:
        return None
    for i in (0, 1):
        amount = _AMOUNT.fullmatch(parts[i])
        if unit_kind in _MEASURED and _MEASURED[unit_kind].fullmatch(parts[i]):
            kind = unit_kind
        elif unit_kind in _ITEM_MEASUREMENT and _ITEM_MEASUREMENT[unit_kind].fullmatch(parts[i]):
            kind = unit_kind
        elif _MOTION.fullmatch(parts[i]):
            kind = "speed"
        elif amount:
            cue = amount[1].strip()
            kind = _measurement_kind(cue,unit_kind) if cue else None
            if cue and kind is None:
                continue
        else:
            continue
        target = parts[1-i]
        if i == 0 and rate_question and _RATE_QUESTION.fullmatch(target):
            return Clauses(i, kind if kind not in (None, "neutral") else "speed", False)
        if unit_kind == "temperature" and _THERMAL_REQUEST.fullmatch(target) and kind in (None, "neutral", "temperature"):
            return Clauses(i, "temperature", False)
        constrained = bool(_CONSTRAINT.fullmatch(target))
        link, _, tail = target.partition("@")
        if (_SPEED_REQUEST.fullmatch(target) or _SPEED_COLUMN.fullmatch(target)) and kind in (None, "neutral", "speed"):
            return Clauses(i, "speed", False)
        direct = i == 0 and direct_link(link.strip(), tail.strip())
        if (constrained or direct or _REQUEST.fullmatch(target) or field_request(target,unit_kind)
                or (explicit and _COLUMN.fullmatch(target))):
            return Clauses(i, None if kind == "neutral" else kind, constrained and not explicit)
    return None


def identity(text):
    return _ID_END.sub("", _ID.sub("", text, count=1))


def requested_direction(shape, *, paired):
    """Return a source position only when both fields have positive support."""
    if shape.count("@") != 2 or shape.count("#") != 1 or _CONFLICT.search(shape):
        return None, None
    condition = _CONDITION.fullmatch(shape)
    if condition:
        # Only this finite, affirmative question may use conditional syntax.
        return (1, "mass" if "tips the scale" in shape.lower() else None) if paired else (None, None)
    implied = {kind for kind, cue in _KINDS if cue.search(shape)}
    if len(implied) > 1:
        return None, None
    kind = next(iter(implied), None)
    parts = _JOIN.split(shape)
    if len(parts) == 3 and _ASIDE.fullmatch(parts[-1]):
        parts.pop()
    if len(parts) == 2:
        if _LEAD.fullmatch(parts[0]) and parts[1].count("@") == 1:
            head, tail = parts[1].split("@")
            source = _BRIDGE.sub("", head + "@", count=1)
            if _SOURCE.fullmatch(source) and (not tail or _QUESTION_END.fullmatch(tail.strip())):
                return 1, kind
        for i in (0, 1):
            if _SOURCE.fullmatch(parts[i]) and _TARGET.fullmatch(parts[1-i]):
                # Declarative form requirements need corroboration from a
                # structured candidate. A direct question/command can stand alone.
                if paired or _DIRECT.match(parts[1-i]):
                    return i, kind
    if len(parts) != 1:
        return None, None
    first, between, tail = shape.split("@")
    middle = between.lstrip() + "@"
    if "#" in first:
        if _SOURCE.fullmatch(first + "@") and _TARGET.fullmatch(middle + tail):
            return 0, kind
    elif "#" in between and _LEAD.fullmatch(first + "@"):
        source = _BRIDGE.sub("", middle, count=1)
        if _SOURCE.fullmatch(source) and (not tail or _QUESTION_END.fullmatch(tail.strip())):
            return 1, kind
    return None, None
