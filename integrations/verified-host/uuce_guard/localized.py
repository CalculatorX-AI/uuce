"""Whole-request localized scalar grammars with original literal positions."""
import re
from typing import NamedTuple
from unicodedata import normalize
from .units import load_rules, context_pattern, scan, _RULES as SEMANTICS
from .mentions import Mention
from .families import KINDS, NAMES, SYMBOLS, canonical

_RULES = load_rules("localized.json")
_DIGITS = str.maketrans("０１２３４５６７８９．", "0123456789.")
_WORD = _RULES["word"]
_SYMBOLS = {_RULES["symbols"].get(uid, uid): uid for uid in _RULES["units"]}
_HALF_LENGTH = re.compile(context_pattern(_RULES["halfLength"].replace("{amount}", _RULES["halfAmount"])))
_MEDIA_DURATION = re.compile(_RULES["mediaDuration"])
_MEASURES = [(re.compile(cue, re.I), units) for cue, units in _RULES["measures"]]
_HALF_CONFLICT = re.compile("|".join([SEMANTICS["negative"], SEMANTICS["evidence"]["conflict"],
                                      *(p for k, p in SEMANTICS["kinds"].items() if k != "length")]), re.I)
_FORMS = []
_SOURCES = []
_LABELS = {}
for index, (language, forms) in enumerate(_RULES["languages"]):
    labels = [(symbol, re.compile(names[index], re.I)) for symbol, names in _RULES["units"].items()]
    _LABELS[language] = labels
    # Only combine clauses in the same language. Each pair must consume the
    # entire input, with one amount and one source and target span.
    clauses = _RULES["clauses"][language]
    for source in clauses["source"]:
        prefix = source.replace("{from}", _RULES["amount"] + _WORD)
        _SOURCES.append((re.compile(prefix + "(?:$|" + clauses["join"] + ")", re.I), labels, language))
    pairs = [source + clauses["join"] + target
             for source in clauses["source"] for target in clauses["target"]]
    for form in forms + pairs:
        pattern = form.replace("{from}", _RULES["amount"] + _WORD).replace("{to}", _WORD)
        _FORMS.append((re.compile(pattern, re.I), form.index("{from}") > form.index("{to}"), labels, language,
                       form.startswith("{from}")))


def localized_ids(word, language):
    """Include the complete spelling table used by the sentence grammar."""
    return (uid for uid, pattern in _LABELS.get(language, ()) if pattern.fullmatch(word))


def _symbol(word, labels, language):
    # Symbols are exact and case sensitive even in a case-insensitive sentence.
    if word in _SYMBOLS:
        return _SYMBOLS[word]
    return (next((symbol for symbol, name in labels if name.fullmatch(word)), None)
            or SYMBOLS.get(word) or NAMES[language].get(word.lower()))


class Problem(NamedTuple):
    code: str
    detail: str = ""


def _problem(text, number, source, language):
    subject = _MEDIA_DURATION.sub("時間は", text)
    if any(cue.search(subject) and source not in ids and
           not any(KINDS.get(source) and KINDS.get(source) == KINDS.get(uid) for uid in ids)
           for cue, ids in _MEASURES):
        return Problem("KIND_CONFLICT")
    if (not re.fullmatch(r"[0-9]+(?:[.,][0-9]+)?", number)
            or ("," in number if language == "ja" else re.fullmatch(_RULES["ambiguous"], number))):
        return Problem("NUMBER_FORMAT")
    return None


def localized_request(text, *, original=None, evidence=None):
    """Return a canonical scalar request, a clarification, or None."""
    # 半 modifies its preceding unit. A decimal, a bare half or a second
    # quantity cannot match. Keep the whole phrase as the amount evidence.
    half = _HALF_LENGTH.fullmatch(original if original is not None else text)
    if half:
        prefix = half.string[:half.start(1)]
        if _HALF_CONFLICT.search(prefix) or next(scan(prefix), None):
            return None
        if evidence is not None:
            for name,i in (("value",1), ("source",3), ("target",4)):
                evidence.append(Mention(name, *half.span(i)))
        whole = _RULES["halfDigits"].get(half[2], half[2])
        return f"{whole}.5 {half[3]} to {half[4]}"
    text = normalize("NFC", text).translate(_DIGITS).rstrip("?？。.!！").strip()
    text = re.sub(_RULES["please"], "", text, flags=re.I)
    text = re.sub(r", (?:por favor|bitte|s['’]il vous plaît)$", "", text, flags=re.I)
    for pattern, reverse, labels, language, bare in _FORMS:
        match = pattern.fullmatch(text)
        if not match:
            continue
        if reverse:
            target, number, source = match.groups()
        else:
            number, source, target = match.groups()
        a, b = _symbol(source, labels, language), _symbol(target, labels, language)
        if not a or not b:
            continue
        # Bare Latin symbols do not establish a decimal-comma locale.
        if (bare and language != "ja" and (source in _SYMBOLS or source in SYMBOLS)
                and (target in _SYMBOLS or target in SYMBOLS)):
            continue
        issue = _problem(text, number, a, language)
        if issue:
            return issue
        if original is not None and evidence is not None:
            raw = original.translate(_DIGITS)
            # Match each token in order against the original, including
            # decomposed accents, whitespace runs and full-width digits.
            spans = [(m.start(),m.end()) for m in re.finditer(r"\s+|[^\s][\u0300-\u036f]*",raw)]
            pieces = [(" " if raw[a:b].isspace() else normalize("NFC",raw[a:b])) for a,b in spans]
            normalized = "".join(pieces)
            offset = normalized.find(text)
            if offset >= 0 and normalized.count(text)==1:
                mapping = [span for span,piece in zip(spans,pieces) for _ in piece]
                for name,i in zip(("value","source","target"),(2,3,1) if reverse else (1,2,3)):
                    evidence.append(Mention(name,mapping[offset+match.start(i)][0],mapping[offset+match.end(i)-1][1]))
        symbols = _RULES["symbols"]
        return f"{number.replace(',', '.')} {symbols.get(a, canonical(a))} to {symbols.get(b, canonical(b))}"
    # A recognizable measurement followed by an unknown request is not a
    # bad decimal. Never keep a partial session for these diagnostic hints.
    for prefix, labels, lang in _SOURCES:
        match = prefix.match(text)
        if match and (source := _symbol(match[2], labels, lang)):
            issue = _problem(match[0], match[1], source, lang)
            if issue:
                return issue
            if match.end() == len(text):
                return Problem("UNIT_PAIR", "TARGET")
            return Problem("SIMPLE_REQUEST")
    return None
