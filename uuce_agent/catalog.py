"""Offline literal directory. Recognition is independent of route authorization."""
import json
from functools import lru_cache
from importlib.resources import files
from unicodedata import normalize
import re


@lru_cache(maxsize=1)
def _terms():
    return json.loads(files(__package__).joinpath("directory-terms.json").read_bytes())


def _name_key(text):
    return " ".join(normalize("NFC", text).split()).replace("（", "(").replace("）", ")").lower()


@lru_cache(maxsize=1)
def _labels():
    data = json.loads(files(__package__).joinpath("directory-names.json").read_bytes())
    labels = {}
    for suffix, _, zh, _, *note in data:
        status = note[0] if note else ("mixed" if re.search("[a-zA-Z]", zh) else "composed")
        labels["cx:"+suffix] = (zh, status, note[1:])
    return labels


@lru_cache(maxsize=1)
def _directory():
    data = json.loads(files(__package__).joinpath("vocabulary.json").read_bytes())
    records = {"cx:"+row[0]:(kind, row) for kind, rows in data["units"].items() for row in rows}
    return data["roles"], data["additional_bindings"], records, data["coefficient_basis"], data["reviewed_aliases"]


@lru_cache(maxsize=1)
def _index():
    exact, names = {}, {}
    for uid, (_, row) in _directory()[2].items():
        for spelling in dict.fromkeys((*row[1:5], *row[7:])):
            key = " ".join(spelling.split())
            exact.setdefault(key, []).append(uid)
        name = " ".join(row[2].split())
        if len(name) >= 4:
            names.setdefault(name.lower(), []).append(uid)
    for uid, (label, _, aliases) in _labels().items():
        for word in (label, *aliases):
            names.setdefault(_name_key(word), []).append(uid)
    for terms, choices in _terms()["directoryChoices"].items():
        for term in terms.split("|"):
            names.setdefault(_name_key(term), []).extend("cx:"+suffix for suffix in choices)
    for word, choices in _directory()[4].items():
        exact.setdefault(word, []).extend([*names.get(word, ()), *choices])
    for symbol, choices in _terms()["symbols"].items():
        exact[symbol] = ["cx:"+suffix for suffix in choices]
    return exact, names


def _ids(token):
    if token.startswith("cx:"):
        return (token,) if token in _directory()[2] else ()
    exact, names = _index()
    return dict.fromkeys(exact.get(token) or names.get(_name_key(token), ()))


def _roles(uid, kind):
    roles, other, records, _, _ = _directory()
    if uid not in records:
        return ()
    if records[uid][0] == kind:
        return tuple(roles[kind])
    return tuple(role for k,role in other.get(uid, ()) if k == kind)


def lookup_unit(text, *, quantity_kind=None):
    """Return every matching directory entry without selecting or executing a conversion."""
    if not isinstance(text, str) or len(text) > 192:
        return []
    _, extra, records, basis, _ = _directory()
    results = []
    for uid in _ids(" ".join(text.split())):
        primary, row = records[uid]
        kind = primary if quantity_kind is None else quantity_kind
        roles = _roles(uid, kind)
        if roles:
            label, status, aliases = _labels()[uid]
            results.append(dict(unit_id=uid, symbol=row[1], name=row[2], code=row[3], slug=row[4],
                                zh=label, zh_status=status, zh_aliases=list(aliases),
                                coefficient_basis=basis.get(uid, "unclassified"),
                                aliases=row[7:], usage_status=row[6], quantity_kind=kind, roles=list(roles),
                                additional_bindings=[list(x) for x in extra.get(uid, ())],
                                reference_unit_id=row[5] or None))
    return results


@lru_cache(maxsize=1)
def _scope():
    # Only published slots. A shared dimension never grants extra routes.
    _, extra, records, _, _ = _directory()
    return {uid:(row[5], [[kind,role] for role in _roles(uid,kind)] + extra.get(uid, []))
            for uid,(kind,row) in records.items() if row[5]}


def covered(source, target, kind, role):
    from .uuce import _reference_plan, _release
    named = _release("uuce-agent-policy-1.2.0.json")["groups"].get(kind, ())
    if source != target and source in named and target in named and role in (
            ("point","interval") if kind == "temperature" else ("scalar",)):
        return True
    scope = _scope()
    for uid, ref in ((source,target), (target,source)):
        if uid in scope and scope[uid][0] == ref and [kind,role] in scope[uid][1]:
            return True
    return _reference_plan(source, target, kind, role, scope) is not None
