"""Typed measurement components shared with discovery. No free-text slots."""
import re
from .units import _RULES, context_pattern

_RULES = _RULES["context"]["components"]


def _compile(pattern, **terms):
    # Only controlled vocabulary enters the regex. User text is never a pattern.
    def expand(match):
        return "(?:" + terms[match[1]] + ")"
    pattern = context_pattern(context_pattern(re.sub(r"\$([a-zA-Z]+)", expand, pattern)))
    if re.search(r"\$[a-zA-Z]|\{[a-zA-Z]+\}", pattern):
        raise ValueError("Unexpanded measurement component")
    return re.compile(pattern, re.I)


def _patterns(kind, values):
    thing, verb, prop = values
    subject = _RULES["subject"].replace("$modifier", _RULES["modifier"]).replace("$thing", thing)
    return {
        "property": _compile(prop),
        "subject": _compile(subject),
        "predicate": _compile(_RULES["measured"], subject=subject, verb=verb),
        "verb": _compile(verb),
        "item": _compile(thing),
        "fronted": _compile(_RULES["fronted"], property=prop,
                            event=_RULES["timedEvent"] if kind=="duration" else "(?!)"),
        "directive": _compile(_RULES["directOutput"], property=prop),
        "relation": _compile(_RULES["relation"], property=prop),
        "question": _compile(_RULES["question"], property=prop, destination=_RULES["destination"]),
    }


TERMS = {kind:_patterns(kind, words) for kind,words in _RULES["vocabulary"].items()}
_MEDIA_LEAD = _compile(_RULES["mediaLead"])
_TIMED_ACTION = _compile(_RULES["timedAction"])
_BEFORE = {kind:_compile(expr) for kind,expr in _RULES["zhBefore"].items()}
_ACTIVITY = _compile(_RULES["activityLead"])
_SETTING = _compile(_RULES["activitySetting"])
_WHEN = _compile(_RULES["timePrefix"])
_ACTIVITY_PROPERTY = {k:_compile(v) for k,v in _RULES["activityProperty"].items()}
_RECORD = _compile(_RULES["recordLead"])
_DEVICE = _compile(_RULES["deviceRead"])
_TOPIC = _compile("{topic}")
_PROJECT = _compile("^{project} and ")
_TIME = _compile(_RULES["time"])
_GOAL = _compile(_RULES["zhGoal"])
_ROLE = _compile(_RULES["zhRoleGoal"])
_MOTION = ("speed","length","duration")
_BOUNDARY = re.compile(r"[，,。；;] *|\. +")


def project_measurement(text):
    # A conjunction between two measurements is never a project introduction.
    return _PROJECT.sub("", text, count=1)


def comparison_text(shape, kind):
    # "Fades in over 5 s" denotes duration. Keep "lasts over 5 s" as a bound.
    if kind == "duration":
        return _TIMED_ACTION.sub(r"\1 \2 in ", shape)
    if kind == "speed":
        return re.sub(r"平均(?=(?:速度|车速|时速)(?:为|是|有)? *#)", "", shape)
    return shape


def fronted_measurement(shape, kind):
    if kind not in TERMS:
        return False
    parts = _BOUNDARY.split(shape, maxsplit=1)
    if len(parts)==2 and (kind!="length" or not _MEDIA_LEAD.fullmatch(parts[0])):
        return False
    return bool(TERMS[kind]["fronted"].fullmatch(parts[-1]))


def component_subject(text, kind):
    terms = TERMS.get(kind)
    if not terms or not text:
        return False
    text = _WHEN.sub("", text, count=1)
    pieces = _BOUNDARY.split(text, maxsplit=1)
    if len(pieces)==2:
        lead = pieces[0].strip()
        if (_TOPIC.fullmatch(lead) or _RECORD.fullmatch(lead)
                or (kind in _MOTION and (_ACTIVITY.fullmatch(lead) or _SETTING.fullmatch(lead)))):
            if kind in _MOTION and _SETTING.fullmatch(lead) and _ACTIVITY_PROPERTY[kind].fullmatch(pieces[1]):
                return True
            text = pieces[1].strip()
    if kind in _MOTION:
        # Chinese may run the activity and instrument clauses together.
        if _DEVICE.fullmatch(text):
            return True
        for lead in (_SETTING, _ACTIVITY):
            activity = lead.match(text)
            if activity and (_DEVICE.fullmatch(text[activity.end():])
                             or _ACTIVITY_PROPERTY[kind].fullmatch(text[activity.end():])):
                return True
    if kind in _BEFORE and _BEFORE[kind].fullmatch(text):
        return True
    if terms["predicate"].fullmatch(text):
        return True
    return bool(terms["relation"].fullmatch(re.sub(r"^(?:convert|express) ", "", text, flags=re.I)))


def component_tail(text, kind):
    return kind in ("duration","energy","speed","length") and bool(_TIME.fullmatch(text))


def component_goal(text, kind):
    if "@" not in text or kind not in TERMS:
        return False
    record = _RECORD.match(text)
    if record:
        text = text[record.end():].strip()
    return bool(TERMS[kind]["question"].fullmatch(text) or _GOAL.fullmatch(text)
                or (kind=="temperature" and _ROLE.fullmatch(text)))


def explicit_relation(shape, kind):
    """A complete conversion directive names the property and both units."""
    if kind not in TERMS:
        return False
    match = re.fullmatch(r"(?:convert|express) ([^#@]+) # *@ (?:to|into|in|as) @", shape, re.I)
    return bool(match and TERMS[kind]["relation"].fullmatch(match[1]))
