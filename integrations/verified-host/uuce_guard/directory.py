"""Lookup and literal extraction. Suggestions never enter the conversion path."""
from collections import defaultdict
from functools import lru_cache
import re
from unicodedata import normalize
from uuce_agent import lookup_unit
from uuce_agent.numbers import NUMBER
from uuce_agent.catalog import _directory, _labels, _name_key as _key, _terms
from .families import NAMES, SYMBOLS
from .mentions import Mention
from .localized import localized_ids
from .units import scan, _RULES
from .numerals import chinese_value

@lru_cache(maxsize=1)
def _catalog():
    index = defaultdict(list)
    labels = {}
    records = _directory()[2]
    for uid, (chinese, _, aliases) in _labels().items():
        index[_key(records[uid][1][2])].append(uid)
        index[_key(chinese)].append(uid)
        for legacy in aliases:
            index[_key(legacy)].append(uid)
        labels[uid] = chinese
    for terms, choices in _terms()["directoryChoices"].items():
        for term in terms.split("|"):
            index[_key(term)].extend("cx:"+uid for uid in choices)
    return index, labels


@lru_cache(maxsize=1)
def _qualified_names():
    # A head is a discovery key only. Do not put it in the literal index.
    heads = defaultdict(set)
    for term, ids in _catalog()[0].items():
        if not term.endswith(')') or not re.search(r'[\u3400-\u9fff]', term):
            continue
        head = term.partition('(')[0].strip()
        if head.endswith('每'):
            # Parenthesized denominators are part of the unit, not metadata.
            if ')(' not in term:
                continue
            head = term.partition(')(')[0]+')'
        if re.search(r'[\u3400-\u9fff]', head):
            heads[head].update(ids)
    return heads


def _details(uid, kind):
    item, = lookup_unit(uid, quantity_kind=kind)
    return item


def _exact(text, language):
    ids = {r["unit_id"] for r in lookup_unit(text)}
    if text.startswith('cx:'):
        return ids
    key = _key(text)
    ids.update("cx:"+uid for uid in localized_ids(text, language))
    ids.update(_catalog()[0].get(key, ()))
    if text in SYMBOLS:
        ids.add("cx:"+SYMBOLS[text])
    for lang in ('en','zh',language):
        if key in NAMES.get(lang, {}):
            ids.add("cx:"+NAMES[lang][key])
    for i,j,unit in scan(text):
        if i==0 and j==len(text):
            if unit[0] is None:
                ids.update("cx:"+suffix for suffix in unit[2])
            elif unit[1]:
                ids.add(unit[1])
    return ids


def _one_edit(a,b):
    if len(a)>len(b):
        a,b=b,a
    if len(b)-len(a)>1:
        return False
    i=0
    while i<len(a) and a[i]==b[i]:
        i+=1
    if len(b)>len(a):
        return a[i:]==b[i+1:]
    return (a[i+1:]==b[i+1:] or
            (a[i:i+2]==b[i:i+2][::-1] and a[i+2:]==b[i+2:]))


def find_units(text, *, language='en', quantity_kind=None, suggest=False):
    """Return exact entries first, then optional qualified or spelling suggestions."""
    if not isinstance(text,str) or not text.strip() or len(text)>192:
        return []
    if language not in NAMES:
        raise ValueError("Unsupported unit language")
    word = normalize("NFC",text.strip())
    ids = _exact(word,language)
    if quantity_kind:
        ids = {uid for uid in ids if lookup_unit(uid,quantity_kind=quantity_kind)}
    if suggest and not word.startswith('cx:') and re.search(r'[\u3400-\u9fff]', word):
        variants = _qualified_names().get(_key(word), set()) - ids
        if quantity_kind:
            variants = {uid for uid in variants if lookup_unit(uid, quantity_kind=quantity_kind)}
        if variants:
            return ([dict(_details(uid, quantity_kind), match='exact') for uid in sorted(ids)] +
                    [dict(_details(uid, quantity_kind), match='suggestion') for uid in sorted(variants)])
    mode = 'exact'
    if not ids and suggest and not word.startswith("cx:") and len(re.findall(r'[\u3400-\u9fff]',word))>=2:
        # Multi-keyword lookup is for display only. Cap broad queries after
        # kind filtering. No short or partial label enters literal_pairs.
        keys = _key(word).split()
        # Retain keyword access through former descriptions. Rank matching
        # preferred labels first and charge the cap only once per ID.
        index, labels = _catalog()
        ranked = {}
        for normalized, candidates in index.items():
            if not all(k in normalized for k in keys):
                continue
            for uid in candidates:
                if quantity_kind and not lookup_unit(uid,quantity_kind=quantity_kind):
                    continue
                rank = (normalized != _key(labels[uid]), not normalized.startswith(keys[0]),len(normalized),uid)
                if uid not in ranked or rank < ranked[uid]:
                    ranked[uid] = rank
        if ranked:
            return [dict(_details(uid,quantity_kind),match='suggestion')
                    for uid in sorted(ranked,key=ranked.get)[:10]]
    if not ids and suggest and len(word)>=5 and word.isalpha() and not word.startswith("cx:"):
        mode = 'suggestion'
        key = _key(word)
        for name, candidates in _catalog()[0].items():
            if _one_edit(key,name):
                ids.update(candidates)
        for lang in {'en','zh',language}:
            for name,suffix in NAMES[lang].items():
                if _one_edit(key,name):
                    ids.add("cx:"+suffix)
        if quantity_kind:
            ids = {uid for uid in ids if lookup_unit(uid,quantity_kind=quantity_kind)}
    return [dict(_details(uid, quantity_kind), match=mode) for uid in sorted(ids)]


def by_kind(choices, other):
    """A single companion can disambiguate kinds, never regional definitions."""
    if len(choices) <= 1 or len(other) != 1:
        return choices
    kind = lookup_unit(other[0])[0]["quantity_kind"]
    compatible = tuple(uid for uid in choices if lookup_unit(uid, quantity_kind=kind))
    return compatible or choices


# Subject and delimiters must consume the whole request. A connector can
# also occur inside "metre to the fourth power". Try every literal boundary.
_ZH = _RULES["directoryChinese"]
_PREFIX = re.compile(rf"\s*(?:(?:please )?(?:convert|express) |{_ZH['prefix']}|"
                     r"(?:the|this|my) (?:measurement|quantity|reading|result) (?:is|was) |"
                     r"(?:本次|这次)?(?:测量值|读数|测量结果)(?:是|为) *)"
                     rf"(?P<value>{NUMBER}|{_RULES['spoken']['number']})(?:\s+|(?=[^\s\d.,+−-]))", re.I)
_LINK = re.compile(r"\s+(?:to|in|into)\s+|[.;] (?:what(?: is|['’]s) that in|express (?:it|that) in) |"
                   rf"[，,]? *(?:请)?(?:{_ZH['link']}) *", re.I)
_TAIL = re.compile(r"(?:是多少|呢)?[.?!。？！]?\s*$")
# Preserve application questions about conventions, work, or torque.
_RESERVED = re.compile(r"(?i:gal|oz|斤|加仑|英尺|磅|度|牛顿米|newton[ -]met(?:er|re)s?|[a-z]*gallons?|"
                       r"foot|feet|pounds?|pints?|quarts?|tons?|barrels?|ounces?|bbl|N[·* ]m|F|C)")


_NUMERIC_HEAD = re.compile(_ZH["numericHead"])


def _compile_frame(template):
    # The shared grammar only places three literals. Do not ask a language
    # model or a substring match to choose a unit or infer a direction.
    word = r"\S(?:.{0,190}?\S)??"
    fields = dict(_RULES["requestFrames"],
                  measurement=rf"(?P<value>{NUMBER})(?![0-9.,+−-]) *(?P<source>{word})",
                  target=rf"(?P<target>{word})")
    return re.compile(r"\s*" + template.format_map(fields) + r"[.?!。？！]?\s*", re.I)


_FRAMES = tuple(map(_compile_frame, _RULES["requestFrames"]["templates"]))


def _whole_unit(word):
    return (word in _terms()["symbols"] or _key(word) in _catalog()[0]
            or any(a == 0 and b == len(word) for a,b,_ in scan(word)))


def request_frame(text):
    """Resolve a complete request to a plain pair, retaining the original offsets."""
    if not isinstance(text,str) or len(text)>512 or "cx:" in text:
        return None
    for pattern in _FRAMES:
        match = pattern.fullmatch(text)
        if match and _whole_unit(match["source"]) and _whole_unit(match["target"]):
            return match
    return None


def literal_pairs(text):
    start = _PREFIX.match(text)
    if not start:
        return
    raw = start['value']
    written = bool(re.search(r'[\u3400-\u9fff]', raw))
    limit = _TAIL.search(text).start()
    boundaries = [(start.end('value'), start.end())]
    # Number words can begin a catalog label (三 + 一阶超极化率…).
    # Respect explicit spacing. Yield every valid whole-field split so
    # competing amount/unit readings produce a clarification, never a guess.
    if written and start.end('value') == start.end():
        for pos in range(start.start('value')+1, start.end()):
            if _NUMERIC_HEAD.match(text,pos):
                boundaries.append((pos,pos))
    for end, source in boundaries:
        token = text[start.start('value'):end]
        value = chinese_value(token) if written else token
        if value is not None:
            yield from _literal_fields(text, start.start('value'), end, source, limit, written, value)


def _literal_fields(text, begin, end, source, limit, written, value):
    for link in _LINK.finditer(text,source,limit):
        a,b = text[source:link.start()],text[link.end():limit]
        if (not a or not b or len(a)>192 or len(b)>192
                or _RESERVED.fullmatch(a) or _RESERVED.fullmatch(b)):
            continue
        index = _catalog()[0]
        def options(word):
            # Unit symbols are case sensitive. PC is petacoulomb.
            symbols = _terms()["symbols"].get(word)
            return ["cx:"+uid for uid in symbols] if symbols else index.get(_key(word))
        lhs,rhs = options(a),options(b)
        # At least one whole directory name must be present. The companion
        # may also be an explicit symbol or a single reviewed spelling.
        if written and (not lhs or not re.search(r'[\u3400-\u9fff]',a)):
            continue
        if not (lhs or rhs):
            continue
        def companion(token, options):
            if options:
                return tuple(dict.fromkeys(options))
            if token.startswith("cx:"):
                return tuple(r['unit_id'] for r in lookup_unit(token))
            if token in SYMBOLS:
                return ('cx:'+SYMBOLS[token],)
            for i,j,u in scan(token):
                if i==0 and j==len(token) and u[0] and u[1]:
                    return (u[1],)
            return ()
        left,right = companion(a,lhs),companion(b,rhs)
        if not left or not right:
            continue
        spans = (Mention('value',begin,end), Mention('source',source,link.start()),
                 Mention('target',link.end(),limit))
        yield value,by_kind(left,right),by_kind(right,left),spans
