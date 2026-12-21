"""Literal evidence in a single trusted turn. Offsets index the original Python string."""
from dataclasses import dataclass
import re

from .units import scan, SPLIT_UNITS, _RULES, _VOCAB
from uuce_agent import lookup_unit
from uuce_agent.catalog import _labels
from .numerals import written
from .specifications import repeated_display
from uuce_agent.numbers import NUMBER, amount


@dataclass(frozen=True)
class Mention:
    field: str
    start: int
    end: int

    def audit(self, text):
        return dict(start=self.start, end=self.end, text=text[self.start:self.end])


def edit_pattern(method, field):
    rules = _RULES["fieldEdits"]
    keep = "(?:" + rules[method]["keep"] + "|" + rules["other"] + ")"
    edit = rules[method]["edit"].replace("{field}", field)
    sep = rules["separator"]
    return re.compile(f"(?:{keep}{sep})?{edit}(?:{sep}{keep})?", re.I)


_NAMED = frozenset("cx:"+uid for group in _VOCAB.values() for uid,*_ in group if uid)
_WORD = r"(?P<unit>\S(?:.{0,190}?\S)??)"
_LITERAL_EDIT = {
    "value": edit_pattern("value", rf"(?P<amount>{NUMBER})(?![0-9.,+−-]) *{_WORD}"),
    "target": edit_pattern("target", _WORD),
}
_EDIT_STOP = re.compile("|".join((_RULES["unsafe"],_RULES["evidence"]["unreliable"],
                                   *_RULES["evidence"]["unasserted"])), re.I)


def directory_edit(text):
    """One exact preferred label, including parentheses and embedded digits."""
    body = text.rstrip(" 。.?!？！")
    for method, pattern in _LITERAL_EDIT.items():
        match = pattern.fullmatch(body)
        if not match:
            continue
        word = match["unit"]
        rows = lookup_unit(word)
        if len(rows) != 1 or rows[0]["usage_status"] != "current":
            return None
        uid = rows[0]["unit_id"]
        if uid in _NAMED or word != _labels()[uid][0] or _EDIT_STOP.search(text):
            return None
        if method == "value" and amount(match["amount"]) is None:
            return None
        return method, uid, match
    return None


def mentions(text, fields):
    """Resolve only unique literals. A derived or implicit field has no invented span."""
    literal = directory_edit(text)
    if literal:
        method, uid, match = literal
        if method == "target" and fields.target == uid:
            return (Mention("target",*match.span("unit")),)
        if method == "value" and fields.source == uid and fields.value == amount(match["amount"]):
            return (Mention("value",*match.span("amount")), Mention("source",*match.span("unit")))
        return ()
    numeral = written(text)
    if numeral:
        return tuple(Mention(item.field, *numeral.span(item.start,item.end))
                     for item in _literals(numeral.plain(text),fields))
    return _literals(text, fields)


def _literals(text, fields):
    hits = list(scan(text))
    found = []
    # Exclude digits within identifiers, such as m2 or cm3.
    numbers = [m for m in re.finditer(NUMBER,text)
               if not any(i <= m.start() < j for i,j,_ in hits)]
    number = numbers[0] if len(numbers)==1 and amount(numbers[0][0])==fields.value else None
    if number:
        found.append(Mention("value",*number.span()))
    if fields.choices or fields.question=="WORK_OR_TORQUE":
        unresolved = [(i,j) for i,j,u in hits
                      if (u[0] is None and tuple("cx:"+key for key in u[2])==fields.choices)
                      or (fields.work_expression and u[0]=="product")]
        if len(unresolved)==1:
            found.append(Mention("basis",*unresolved[0]))
    # A split source such as 每小时 27 公里 has no contiguous unit-only
    # substring. Quote the entire measurement and also keep its number span.
    if number:
        for pattern, spelling in SPLIT_UNITS:
            match = pattern.search(text)
            if match and match.span(1) == number.span() and next(scan(spelling))[2][1] == fields.source:
                found.append(Mention("source", *match.span()))
                break
    for side in ("source","target"):
        uid = getattr(fields,side)
        if uid is None or any(item.field == side for item in found):
            continue
        work = ("from" if side=="source" else "to") in fields.work_expression
        candidates = [(a,b) for a,b,u in hits if (u[0]=="product" if work else u[1]==uid)]
        if (side == "source" and fields.source != fields.target and number and len(hits) == 3
                and [u[1] for _,_,u in hits] == [fields.source, fields.source, fields.target]
                and number.end() <= hits[1][0] and not text[number.end():hits[1][0]].strip()):
            # A preceding unit declaration is corroboration. Quote the unit
            # attached to the new reading, including for a direction change.
            candidates = candidates[1:]
        if (side == "target" and fields.source != fields.target and len(hits) == 3
                and [u[1] for _,_,u in hits] == [fields.source, fields.target, fields.target]):
            # A repeated column label precedes the explicit target question.
            candidates = candidates[-1:]
        if side=="target" and len(hits)==len(candidates)==2 and not numbers:
            (a,b),(c,d) = candidates
            shape = (text[:a]+"@"+text[b:c]+"@"+text[d:]).strip().rstrip("。！!？?.")
            if repeated_display(shape,fields.kind):
                candidates = candidates[-1:]
        if fields.source==fields.target and not fields.work_expression and len(candidates)>1:
            # In a same-unit request, the unit attached to the amount is the
            # source, also when the destination was asked for first.
            if not number:
                continue
            adjacent = [p for p in candidates if p[0]>=number.end() and not text[number.end():p[0]].strip()]
            if len(adjacent)!=1:
                continue
            if side=="source":
                candidates = adjacent
            else:
                candidates = [p for p in candidates if p!=adjacent[0]]
                if len(candidates)==2 and candidates[-1][0]>number.end():
                    # The first occurrence can be an identity declaration.
                    candidates = candidates[-1:]
        if len(candidates)==1:
            found.append(Mention(side,*candidates[0]))
    return tuple(found)
