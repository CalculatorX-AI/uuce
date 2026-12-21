"""Additional spoken edits. No dialogue values come from the model."""
from dataclasses import replace
from decimal import Decimal
import re

from .continuation import _parts
from .evidence import reading_parts, reading_subject, reading_goal, _CONFLICT
from .fields import FAMILIES
from .intent import _NEGATIVE, _UNRELIABLE, bind_fields
from .mentions import mentions
from .referents import OPENER
from .scenario import _transition
from .units import context_pattern


def pattern(source):
    return re.compile(context_pattern(source), re.I)


# Embedded conditions need the same reversible snapshot as leading 'what if'.
_EMBEDDED = pattern(
    r"^(?:换成(?:小罐|大罐|小瓶|大瓶|小杯|大杯)的{liquid}[，,] *(?:要是|如果)|"
    r"what would (?:go|i (?:put|write)) on {det}(?:{color} )?(?:jar|box|bag|label) if )")
_QUESTION = pattern(r"(?:what|how much) (?:would|does|will) (?:that|it|this) "
                    r"(?:be|come to|work out to|equal)|(?:那|这)?(?:是|有|合)多少")
_WEIGHED = pattern(r"{det}(?:{color} )?(?P<object>{material}) (?:weighs?|weighed)")
_TRIAL = {
    "length": pattern(r"(?:给|为)(?:小|大)?(?:本子|笔记本|相册|礼物)用的(?:那|这)(?:条|段|根)(?:只)?(?:剪|裁|留|用)"),
    "volume": pattern(r"(?:只)?(?:用|放|加|倒|装|装入)|(?:i|we) (?:tried|made|used) {det}(?:{flavor} )?"
                      r"(?:version|recipe|batch) with(?: just)?"),
    "speed": pattern(r"(?:i|we) (?:slowed|sped up|accelerated|set) {det}(?P<object>{movingObject}) to"),
    "mass": pattern(r"(?:i|we) weighed {det}(?:{color} )?(?P<object>{material}) again and got"),
}
_CORRECTION = {
    "volume": pattern(r"(?:刚|刚才)?(?:看清|核对|检查)(?P<object>{liquid})(?:罐|瓶|杯|桶)的刻度[，,] *(?:其实|实际)(?:装了|有|是)"),
    "speed": pattern(r"(?:for {det}(?:replay|recording|shot|scene) )?(?:i|we) set the speed to"),
    "energy": pattern(r"(?:actually, )?{det}meter (?:says|shows|reads|indicates)"),
}
_TARGET = {
    "length": pattern(r"(?P<object>(?:大|小)?(?:本子|笔记本|相册|礼物))(?:这|那)(?:条|段|根)(?:要)?(?:按|用) *@ *(?:记|写|标)"),
    "duration": pattern(r"(?P<object>{clip})(?:这|那)段(?:在(?:剪辑软件|软件|表格|表)里)?(?:要|得|该)?(?:填|用|写) *@"),
    "volume": pattern(r"{det}(?:measuring )?(?:cup|jug|bottle) is marked in @"),
}
_ZH_FIELD = pattern(r"(?:表里|表上|表格里|标签上)?(?:要|该|应该)?(?:填|写|记|标)多少")
_SCALE_QUERY = pattern(r"(?:where would (?:that|the) same amount of (?P<object>{flavor}) juice land on its scale|"
                       r"what would (?:that|the same amount) be)")
_READING = pattern(r"(?:那|那么|这次|现在)(?:温度)?读数(?:是|为) *# *度(?:呢)?")
_SCALE_FIRST = pattern(r"(?:隔天|当天|昨天|今天|明天)?(?:{dayPart})?(?:的)?(?:记录|温度计|仪表)(?:用的是|单位是|单位为) *@"
                       r"[，,] *(?:温度)?读数(?:是|为) *# *[，,] *(.+)")
_SYSTEM_FIRST = pattern(r"(?:这次|现在)?(?:改按|改用|按|用) *@ *(?:计算|算)?[，,] *# @ *(.+)")
_CHANGE = pattern(r"温度(?:上升|升高|下降|降低)了 *# @[，,] *(?:这个|该)?(?:温度差|温差) *(.+)")


def embedded_trial(text):
    return bool(_EMBEDDED.match(text.strip()))


def _refers(match, last):
    item = match.groupdict().get("object")
    if not item:
        return True
    word = re.escape(item)
    if item.isascii():
        word = r"\b"+word+r"\b"
    return bool(re.search(word,last,re.I))


def _target(previous, shape, units, last):
    kind = previous.kind
    if kind not in _TARGET or len(units)!=1 or units[0][0]!=kind:
        return None
    parts = re.split(r"[，,。] *|\.\s+", shape)
    if len(parts)!=2:
        return None
    named = _TARGET[kind].fullmatch(parts[0])
    if not named:
        return None
    if kind=="volume":
        question = _SCALE_QUERY.fullmatch(parts[1])
        if not question or not _refers(question,last):
            return None
    elif not _ZH_FIELD.fullmatch(parts[1]) or not _refers(named,last):
        return None
    if units[0][1] in (previous.source,previous.target):
        return None
    return _transition(previous,previous.value,[(kind,previous.source),units[0]],previous.role)


def observed_edit(previous, text, original, last):
    """Accept one exact quantity with a typed cue and a compatible verified context."""
    if previous.question or previous.work_expression or _UNRELIABLE.search(text):
        return None
    text = text.strip()
    opener = OPENER.match(text) or _EMBEDDED.match(text)
    if opener and not text.endswith(("?", "？", "呢")):
        return None
    shape, units, numbers = _parts(text[opener.end():] if opener else text)
    if not shape:
        return None
    if not numbers and not opener:
        return _target(previous,shape,units,last)
    if len(numbers)!=1:
        return None
    value, source, target, kind, role = previous.quantity
    n = numbers[0]
    if not opener and kind=="temperature" and role=="point":
        if not units and source in ("cx:degC","cx:degF") and _READING.fullmatch(shape):
            return _transition(previous,n,[(kind,source)],role)
        record = _SCALE_FIRST.fullmatch(shape)
        if (record and units==[(kind,target),(kind,source)] and
                reading_goal(record[1],kind) and not _NEGATIVE.search(shape)):
            return _transition(previous,n,units,role)
    if not opener and len(units)==3 and Decimal(n)==Decimal(value):
        # The second occurrence can be an unqualified family name only when
        # the declaration selects one member of that very family.
        m = _SYSTEM_FIRST.fullmatch(shape)
        if (m and units[1][0] is None and units[0][0]==kind and units[2]==(kind,target)
                and units[0][1]!=source and reading_goal(m[1],kind)
                and any(source in f and units[0][1] in f and tuple("cx:"+i for i in units[1][2])==f
                        for f in FAMILIES)):
            return _transition(previous,value,[units[0],units[2]],role)
    if len(units) not in (1,2) or any(u[0]!=kind for u in units):
        return None
    body = shape.removesuffix("呢").strip()
    # A new, wholly stated temperature difference can replace a reading.
    # Establish every field from this turn, never combine an inherited value
    # with a new role. The caller retains the original expiry and trial baseline.
    if opener and kind=="temperature" and role=="point" and units==[(kind,source),(kind,target)]:
        delta = _CHANGE.fullmatch(body)
        if delta and not n.startswith("-") and re.fullmatch(r"(?:是|合|等于)多少 *@|换成 *@是多少",delta[1]):
            after = replace(previous,value=n,role="interval")
            intent = bind_fields(after,validate=True)
            spans = mentions(text,after)
            if intent.status=="READY" and {"source","target","value"} <= {m.field for m in spans}:
                return replace(intent,literals=spans), "request"
        return None
    parts = reading_parts(body,kind)
    if not parts:
        return None
    subject, goal = parts
    cues = _TRIAL if opener else _CORRECTION
    match = cues[kind].fullmatch(subject) if kind in cues else None
    if match:
        if not _refers(match, last if not opener else last + " " + original):
            return None
        if kind=="energy" and not re.search(r"\b(?:energy|electricity|power) meter\b",original,re.I):
            return None
    elif not opener or not reading_subject(subject,kind):
        return None
    elif kind=="mass":
        material = _WEIGHED.fullmatch(subject)
        if not material or not _refers(material,original):
            return None
    # The bounded predicate "weighed ... again and got" consumes its join.
    check = goal if kind=="mass" and match else body
    if _NEGATIVE.search(check) or _CONFLICT.search(check):
        return None
    if kind=="temperature" and role!="point":
        return None
    if len(units)==1:
        if not opener or units[0][1]!=source or (goal and not _QUESTION.fullmatch(goal)):
            return None
    elif not reading_goal(goal,kind):
        return None
    return _transition(previous,n,units,role)
