"""Immutable, application-owned measurement fields. No execution permission here."""
from dataclasses import dataclass, replace
from uuce_agent.numbers import amount
from uuce_agent.catalog import _directory
from typing import Optional

from .units import _AMBIGUOUS
from .mentions import Mention, mentions

KINDS = {uid:kind for uid,(kind,_) in _directory()[2].items()}
_KIND_ROLES = _directory()[0]
NAMES = ("value", "source", "target", "kind", "role")
FAMILIES = tuple(tuple("cx:"+uid for uid in ids) for _,_,ids in _AMBIGUOUS)
_EDITS = {"reverse": ("source","target","value"), "convention": ("source",), "identity": ("target",),
          "value": ("value",), "target": ("target",), "role": ("role",)}


def valid_amount(value):
    return amount(value) is not None


@dataclass(frozen=True)
class Fields:
    """An unknown unit stays empty. Choices belong to one side only."""
    value: Optional[str]
    source: Optional[str]
    target: Optional[str]
    kind: str
    role: Optional[str]
    choices: tuple = ()
    work_expression: tuple = ()

    @property
    def question(self):
        if self.choices:
            return "UNIT_CONVENTION"
        if self.work_expression and (not self.source or not self.target):
            return "WORK_OR_TORQUE"
        if not self.target or not self.source:
            return "UNIT_PAIR"
        if self.value is None:
            return "AMOUNT"
        if self.role is None:
            return "TEMPERATURE_ROLE"
        return ""

    @property
    def unresolved(self):
        return tuple(k for k in NAMES if getattr(self,k) is None)

    def fill(self, field, value):
        """A clarification fills a single gap and cannot overwrite known evidence."""
        if field not in self.unresolved or value is None:
            raise ValueError("Field is already set or unsupported")
        if self.choices and field in ("source","target"):
            if field != ("source" if self.source is None else "target") or value not in self.choices:
                raise ValueError("Definition outside the pending choice set")
            return replace(self, choices=(), **{field:value})
        return replace(self, **{field:value})

    @property
    def quantity(self):
        if self.question:
            raise ValueError("Incomplete measurement")
        return self.value, self.source, self.target, self.kind, self.role

    def consistent(self):
        if self.value is not None and (amount(self.value) != self.value or (self.value.startswith("-") and self.kind != "temperature")):
            return False
        allowed = (None,"point","interval") if self.kind=="temperature" else _KIND_ROLES.get(self.kind, ())
        if self.role not in allowed:
            return False
        if self.choices and self.source and self.target:
            return False
        if self.choices and self.choices not in FAMILIES:
            return False
        if self.work_expression:
            if self.kind!="energy" or self.choices or len(self.work_expression)!=1:
                return False
            product = self.source if self.work_expression==("from",) else self.target
            if self.work_expression not in (("from",),("to",)) or product not in (None,"cx:J"):
                return False
        return all(KINDS.get(uid)==self.kind for uid in (self.source,self.target,*self.choices) if uid is not None)

    def permits(self, after, method):
        """Independently enforce which fields a parsed change may write."""
        if not after.consistent() or self.work_expression != after.work_expression:
            return False
        changed = {k for k in NAMES if getattr(self,k) != getattr(after,k)}
        if method == "clarification":
            if not self.question or not changed.issubset(self.unresolved):
                return False
            if not changed:
                return self.question=="UNIT_PAIR" and bool(after.choices)
            if len(changed) != 1:
                return False
            name, = changed
            if self.choices and name in ("source", "target"):
                side = "source" if self.source is None else "target"
                return name==side and getattr(after,name) in self.choices and not after.choices
            return self.choices == after.choices
        if method in ("clear_value", "clear_target"):
            field = method[6:]
            return (not self.question and not self.work_expression and not after.choices
                    and changed == {field} and after.unresolved == (field,))
        if self.question or method not in _EDITS or not changed.issubset(_EDITS[method]):
            return False
        if self.work_expression and method != "target":
            return False
        if after.question:
            return method=="target" and after.target is None and bool(after.choices)
        if method == "reverse":
            return (self.source,self.target) == (after.target,after.source)
        if method == "identity":
            return after.target == self.source
        if method == "convention":
            return any(self.source in ids and after.source in ids for ids in FAMILIES)
        return method != "role" or self.kind == "temperature"


@dataclass(frozen=True)
class Evidence:
    """Keep only the last source turn for each slot, not an unbounded transcript."""
    turn: int
    text: str
    method: str
    basis: Optional["Evidence"] = None
    literal: Optional[Mention] = None

    def audit(self):
        row = dict(turn=self.turn, method=self.method, user_text=self.text)
        if self.literal:
            row["span"] = self.literal.audit(self.text)
        if self.basis:
            row["basis"] = self.basis.audit()
        return row


@dataclass(frozen=True)
class TracedFields:
    fields: Fields
    evidence: tuple
    # A unit family may have been named before the exact definition was chosen.
    pending_unit: Optional[Evidence] = None

    @classmethod
    def start(cls, fields, turn, text, literals=()):
        initial = Evidence(turn,text,"request")
        slots = {item.field:item for item in literals}
        return cls(fields,tuple(None if name in fields.unresolved else replace(initial, literal=slots.get(name))
                                for name in NAMES),
                   replace(initial,literal=slots.get("basis"))
                   if fields.choices or fields.question=="WORK_OR_TORQUE" else None)

    def advance(self, fields, turn, text, method):
        slots = {item.field:item for item in mentions(text,fields)}
        change = Evidence(turn,text,method)
        provenance = []
        if not self.fields.permits(fields,method):
            raise ValueError("Invalid field transition")
        if self.fields.value != fields.value and fields.value is not None and "value" not in slots:
            raise ValueError("Changed amount is not a literal in this turn")
        if method=="convention" and "source" not in slots:
            raise ValueError("Changed convention has no matching unit")
        if method=="target" and fields.target is not None and "target" not in slots:
            raise ValueError("Changed target has no matching unit")
        updated = _EDITS.get(method,())
        if method == "reverse" and "value" not in slots:
            updated = ("source","target")
        resolves_unit = self.pending_unit and not fields.choices and fields.question!="WORK_OR_TORQUE"
        if self.fields.question=="WORK_OR_TORQUE" and resolves_unit:
            updated = ("kind",)
        for name,old in zip(NAMES,self.evidence):
            if name in fields.unresolved:
                provenance.append(None)
            elif getattr(self.fields,name)!=getattr(fields,name) or name in updated:
                literal = slots.get(name)
                if method=="reverse" and name=="target" and "source" not in slots:
                    literal = None
                current = replace(change, literal=literal)
                if method == "identity" and name == "target":
                    provenance.append(replace(current, basis=self.evidence[NAMES.index("source")]))
                elif method=="reverse" and name in ("source","target"):
                    # Keep the basis of the original unit across repeated swaps.
                    other = "target" if name=="source" else "source"
                    origin = self.evidence[NAMES.index(other)]
                    provenance.append(replace(current, basis=origin.basis if origin.method=="reverse" else origin))
                elif resolves_unit and name in ("source","target","kind"):
                    provenance.append(replace(current, basis=self.pending_unit))
                else:
                    provenance.append(current)
            else:
                provenance.append(old)
        pending = None
        if fields.choices or fields.question=="WORK_OR_TORQUE":
            pending = self.pending_unit or replace(change,literal=slots.get("basis"))
        return TracedFields(fields,tuple(provenance),pending)

    def audit(self):
        return {name:dict(value=getattr(self.fields,name), **source.audit())
                for name,source in zip(NAMES,self.evidence) if source is not None}
