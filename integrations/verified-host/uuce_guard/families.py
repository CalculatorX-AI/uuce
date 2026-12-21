"""Finite spellings shared by the contextual scanner and the localized grammars."""
from collections import defaultdict
from importlib.resources import files
import json
import re

KINDS = {}
NAMES = defaultdict(dict)
SYMBOLS = {}
_CONTEXT = {}
_LENGTHS = set()
_CANONICAL = {}


def _build():
    # This table is generated against the exact SDK directory. Never
    # construct a new ID or scale from a prefix supplied by the user.
    rows = json.loads(files(__package__).joinpath("families.json").read_bytes())
    for uid, kind, symbols, translations in rows:
        KINDS[uid] = kind
        _CANONICAL[uid] = translations["en"][0]
        for symbol in symbols:
            if SYMBOLS.setdefault(symbol, uid) != uid:
                raise ValueError("Ambiguous prefix symbol")
            _LENGTHS.add(len(symbol))
        for lang, words in translations.items():
            for word in words:
                if NAMES[lang].setdefault(word, uid) != uid:
                    raise ValueError("Ambiguous localized spelling")
                if lang in ("zh", "en") and len(word) > 1:
                    _CONTEXT[word] = uid
                    _LENGTHS.add(len(word))


_build()
_LENGTHS = sorted(_LENGTHS, reverse=True)
_LETTER = re.compile("[A-Za-z_]")


def context_unit(text, at):
    if at and _LETTER.match(text, at-1):
        return None
    for length in _LENGTHS:
        end = at+length
        if end > len(text) or _LETTER.match(text, end):
            continue
        token = text[at:end]
        uid = SYMBOLS.get(token) or _CONTEXT.get(token.lower())
        if uid:
            return end, (KINDS[uid], "cx:"+uid)
    return None


def canonical(uid):
    return _CANONICAL.get(uid, uid)
