"""Small bilingual vocabulary for binding *one* request. No arithmetic here."""
import json
import re
from importlib.resources import files
from .families import context_unit


def load_rules(name):
    return json.loads(files(__package__).joinpath(name).read_bytes())


# Shared with the MCP discovery adapter. Rows carry ID, case-sensitive
# symbols and case-insensitive labels. Only reviewed prefixes are listed.
_vocab = json.loads(files("uuce_agent").joinpath("phrases.json").read_bytes())
_VOCAB, _AMBIGUOUS = _vocab["units"], _vocab["ambiguous"]
_RULES = load_rules("semantics.json")
# Both parsers insert whitespace before the captured amount. Otherwise
# moving the number ahead of its unit could concatenate two numeric tokens.
SPLIT_UNITS = tuple((re.compile(pattern), unit) for pattern, unit in _RULES["splitUnits"])
_SPEED_CUE = re.compile(_RULES["speedTargetCue"])
_SPEED_TARGETS = [(re.compile(pattern), "cx:" + uid)
                  for uid, pattern in _RULES["speedTargets"].items()]


def context_pattern(pattern):
    """Expand named, noncapturing fragments shared with MCP. Leave counts like {1,6} intact."""
    fragments = _RULES["context"]["fragments"]
    return re.sub(r"\{([a-zA-Z]+)\}", lambda m: fragments[m[1]], pattern)


_nonunit = re.compile(context_pattern(_RULES["nonunit"]), re.I)

def is_speed_question(text):
    return any(pattern.search(text) for pattern, _ in _SPEED_TARGETS)


# At each offset match the longest whole token. Symbols retain case (mK != MK).
def _compile():
    for kind, uid, pattern in _RULES["spoken"]["contextUnits"]:
        yield re.compile(pattern), (kind, "cx:"+uid)
    for uid, pattern in _RULES["context"]["thermalScales"].items():
        yield re.compile(pattern), ("temperature", "cx:"+uid)
    for uid, pattern in _RULES["compoundUnits"]:
        yield re.compile(r"(?<![A-Za-z_])(?:" + pattern + r")(?![A-Za-z_])"), ("speed", "cx:"+uid)
    for kind, units in _VOCAB.items():
        for uid, symbols, names in units:
            pattern = (symbols + "|" if symbols else "") + "(?i:" + names + ")"
            yield re.compile(r"(?<![A-Za-z_])(?:" + pattern + r")(?![A-Za-z_])"), (kind, "cx:"+uid if uid else None)
    for label, names, ids in _AMBIGUOUS:
        yield re.compile(r"(?<![A-Za-z_])(?i:" + names + r")(?![A-Za-z_])"), (None, label, ids)


_PATTERNS = tuple(_compile())

# "in" and "are" also serve as grammar words. Accept them as units only
# immediately after the magnitude or in the final target position.
_DUAL = re.compile(r"(?<![A-Za-z_])(?:in|are)(?![A-Za-z_])")
_END = re.compile(r"(?:[,，] (?:how much|what) is .+|[,，] .+ is|(?: is)?[?.!]*)$", re.I)
_THERMAL = re.compile(r"温升|升温")
_ARTICLE = re.compile(r"A (?=[a-z])")


# Contractions are kept in the clause for negation checks, but their
# apostrophe suffix is never a standalone unit symbol such as t or s.
_CLITIC = re.compile(r"(?<=[a-z])['’](?:t|ll|re|ve|m|s|d)(?![a-z])", re.I)
_INSTRUMENT = re.compile(_RULES["instrument"], re.I)
_CAPACITANCE = re.compile(_RULES["faradContext"], re.I)
_FARAD = re.compile(r"(?<![A-Za-z_°])F(?![A-Za-z_])")


def scan(text):
    at = previous_end = 0
    while at < len(text):
        # Keep original positions (also used by clarify_request).
        if _ARTICLE.match(text, at) and (not at or text[:at].rstrip().endswith((".", "?", "!"))):
            at += 1
            continue
        if _THERMAL.match(text, at) and not re.search(r"[0-9]\s*$", text[previous_end:at]):
            at += 2
            continue
        skip = _CLITIC.match(text, at) or _nonunit.match(text, at)
        if not skip and _INSTRUMENT.match(text, at):
            if not re.search(r"[0-9]\s*$", text[:at]):
                skip = _INSTRUMENT.match(text, at)
        if skip:
            at = skip.end()
            continue
        matches = [(m.end(), item) for regex, item in _PATTERNS if (m := regex.match(text, at))]
        if family := context_unit(text, at):
            matches.append(family)
        if text[at]=="F" and _FARAD.match(text,at) and _CAPACITANCE.search(text):
            matches.append((at+1, ("capacitance","cx:F")))
        # Only a terminal question with a preceding connector names the
        # target. Keep the whole original span, including the denominator.
        if text[at] in "每时" and _SPEED_CUE.search(text[:at]):
            for pattern, uid in _SPEED_TARGETS:
                target = pattern.match(text, at)
                if target:
                    matches.append((target.end(), ("speed", uid)))
        dual = _DUAL.match(text, at)
        if dual and (re.search(r"[0-9] *$", text[previous_end:at]) or _END.fullmatch(text[dual.end():])):
            item = ("length", "cx:in_i") if dual.group() == "in" else ("area", "cx:are")
            matches.append((dual.end(), item))
        if not matches:
            at += 1
            continue
        end, entry = max(matches, key=lambda pair: pair[0])
        yield at, end, entry
        at = previous_end = end
