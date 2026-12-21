"""Resolve a spoken continuation from the active verified value's own evidence."""
from dataclasses import replace
import re

from .components import TERMS, _compile, component_subject
from .continuation import _parts
from .evidence import _CONFLICT, conflicting_property, reading_goal, reading_parts
from .fields import Fields
from .intent import _DECLARED, _NEGATIVE, _UNRELIABLE, bind_fields
from .mentions import mentions
from .referents import OPENER
from .scenario import _transition, capacity_trial
from .subjects import matches_location
from . import trials


# Reuse the authenticated value slot. A target-only edit leaves it untouched,
# a new measurement replaces it, and discarding a trial restores its old basis.
_EN_LABELS = {
    "length": r"{wood}|{color}|{size}|board|plank|strip|roll|wire|tape|rope|route|trip",
    "volume": r"{color}|{size}|can|jug|bottle|flask|tank|cup|mug|bucket|jar|batch",
    "mass": r"{color}|{size}|{wood}|bag|box|jar|parcel|pack|bundle|scale",
    "duration": r"{size}|{task}",
    "speed": r"{size}|{movingObject}|speedometer|display",
    "temperature": r"{size}|thermometer|sensor|reading",
    "pressure": r"{size}|gauge|barometer|sensor|meter",
    "energy": r"{size}|{appliance}|wheel|meter|display",
}
_PLACES = r"window|desk|door|table|kitchen|balcony|garden|wall|porch|garage|counter|shelf|room"
_LABELS = {kind:_compile(r"\b(?:"+expr+"|"+_PLACES+r")\b") for kind,expr in _EN_LABELS.items()}
_ZH_LABELS = {
    "length": r"{route}|步道|路线|跑道|公路|赛道|纸带|木板|绳子|布料",
    "duration": r"{activity}|{clip}|热身|快走|休息|等待|比赛|训练",
    "speed": r"{route}|{activity}|{screen}",
    "temperature": r"{station}|温度计|温度表|传感器",
    "mass": r"(?:蓝|红|黄|绿|黑|白|紫|棉|毛|纱)线|毛线|线团|(?:大|小)袋|香料|面团|面粉|豆子|茶叶|水果",
    "volume": r"(?:大|小|中|备用)?(?:量杯|杯子|杯|罐|瓶|桶|水壶)|{liquid}",
    "pressure": r"{station}|气压计|压力表",
    "energy": r"{station}|电表|电量计",
}
_ZH_REFERENT = {kind:_compile("(?:"+expr+")") for kind,expr in _ZH_LABELS.items()}
_CLASSIFIER = re.compile(r"(?:一|这|那|每|小|大)(袋|包|团|瓶|桶|罐|块|卷|盒|份|支|杯|条|段|根)")
_ZH_TARGET = re.compile(
    r"(?:还是|刚才|前面|用)?(?P<label>[\u4e00-\u9fff]{1,8}?)(?:里|的)?"
    r"(?:(?:这|那)(?:一)?(?:个|段|份|条|支|次|团|杯))?(?:水|重量|质量|长度|速度|时间|读数|数值|容量)?"
    r"[，,]? *(?:要是|如果)?(?:再|要|改|还是|也)?(?:在(?:图|表|标签|记录|地图)上)?"
    r"(?:换成|改用|用|按|标成|写成|换算成|转成|记成) *@ *(?:算|标|写|记|表示|标注|来写)?(?:呢|是多少)?")
_EN_TARGET = re.compile(
    r"(?:(?:can|could|may) i (?:get|label|write|record|have|see|enter)|"
    r"(?:please )?(?:give me|show me|express|convert|put|record|write|label)) "
    r"(?:that|the|this|its) ([a-z]+(?: [a-z]+){0,3}) (?:in|as|to) @"
    r"(?: instead| for (?:my|the) (?:notebook|notes|log|table|form|journal|chart|spreadsheet|records))?",re.I)
_REVERSE = re.compile(
    r"^(?:(?:那|再|现在)?(?:反过来|倒过来|换个方向|反向|反着)(?:算|换算)?|"
    r"(?:going|go) the other (?:way|direction)|(?:flipping|flip|turning|turn) (?:that|it) (?:around|round)|"
    r"(?:now )?(?:in reverse|reverse (?:it|that)|the other way round)) *[，,:：] *",re.I)
_CONDITION = re.compile(r"如果|要是|假如|若是|假设")
_SUBJECT_SWITCH = _compile(r"(?:换成|改用|用|换|改成|换到)(?:(?:那|这)(?:一)?(?:个|只|团|袋|块|条|支|杯))?(?P<label>[^，,]+)")
_LOCATION = _compile(r"(?P<label>{station})(?:的)?(?:那|这)(?:支|个|台)")
_ROUTE = _compile(r"(?P<label>{route})(?:那|这)?(?:一)?(?:段|程|趟)?")
_ZH_TRIP = _compile(r"(?:骑|骑行|走|开|跑|改走|改骑|改跑)(?:到|在)?{route}(?:那|这)?(?:一)?(?:条路|段路|段|条|线)?[，,] *(?:只)?(?:记了|跑了|走了|骑了|开了|记录了|显示)")
_ALTERNATIVE = _compile(r"(?:i|we) (?:go with|went with|use|used|try|tried|pick|choose|swap to|switch to|take|took) (.+) (?:at|of|measuring|weighing|holding)")
_DELTA = re.compile(r"(?:(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|today|yesterday)['’]s |the )?"
                    r"(?:temperature )?(?:rise|drop|change|difference|increase|decrease) (?:is|was|were)(?: only| just)?",re.I)
_SENSOR = _compile(r"{det}(?:one|gauge|sensor|barometer|thermometer) {place} (?:reads?|shows?|says|said)")
_SWITCH_VERBS = {
    "volume":r"(?:只)?(?:装了|装有|倒了|有|容量为|装着)",
    "mass":r"(?:只)?(?:重|净重|重量为|称出|有)",
    "temperature":r"(?:温度计)?(?:现在)?(?:显示|读数为|读数是|读到)",
    "speed":r"(?:车速|时速|仪表|速度)?(?:显示|是|为|记录了)",
    "length":r"(?:长|长度为|跑了|走了|骑了|开了|记录了)",
    "duration":r"(?:长|用了|持续|录了|播放了|走了|跑了)",
}


def embedded_condition(text):
    return (trials.embedded_question(text) or capacity_trial(text)
            or bool(_CONDITION.search(text) and not OPENER.match(text)))


def _labels(kind, last):
    # A named compound can be shortened to its head, e.g. pottery wheel
    # becomes wheel. A shared adjective alone never establishes the object.
    words = {m[0].lower().split()[-1] for m in _LABELS[kind].finditer(last)}
    return words | {m[0] for m in _ZH_REFERENT[kind].finditer(last)}


_DESCRIPTOR = _compile("{wood}|{color}|{size}")


def _shared_object(kind, subject, last):
    common = _labels(kind,subject) & _labels(kind,last)
    return any(not _DESCRIPTOR.fullmatch(item) for item in common)


def _target(previous, shape, units, last):
    kind = previous.kind
    if len(units)!=1 or units[0][0]!=kind or units[0][1] in (previous.source,previous.target):
        return None
    if any(k!=kind and p.search(shape) for k,p in _DECLARED.items()):
        return None
    names = _labels(kind,last)
    zh = _ZH_TARGET.fullmatch(shape)
    en = _EN_TARGET.fullmatch(shape)
    if zh:
        if zh["label"] not in names or conflicting_property(shape,kind):
            return None
    elif en:
        phrase = en[1].lower()
        # A head such as "length" can qualify a known material. Every other
        # word must refer to the current measurement, never an older trial.
        prop = TERMS[kind]["property"]
        words = phrase.split()
        if prop.fullmatch(words[-1]):
            words.pop()
        if not words or not all(w in names for w in words):
            return None
    else:
        return None
    return _transition(previous,previous.value,[(kind,previous.source),units[0]],previous.role)


def _switch(prefix, kind, last):
    alt = _SUBJECT_SWITCH.fullmatch(prefix)
    if alt and _ZH_REFERENT[kind].fullmatch(alt["label"]):
        return True
    location = _LOCATION.fullmatch(prefix)
    if location and kind in ("temperature","pressure"):
        return location["label"] in _labels(kind,last)
    return bool(kind in ("duration","length","speed") and _ROUTE.fullmatch(prefix))


def _reading(subject, previous, last):
    kind = previous.kind
    if kind=="temperature":
        if previous.role=="interval":
            return bool(_DELTA.fullmatch(subject) or re.fullmatch(r"(?:温度差|温差|温升|温降)(?:是|为|有)",subject))
        if re.fullmatch(r"(?:挪到|移到|搬到|换到|放到)(?:窗边|阳台|桌上|门口|室外|室内)(?:的温度计)?(?:显示|读数为|读数是)",subject):
            return bool(re.search(r"温度计|温度表|传感器",last))
        if re.search(r"读数相差|温差|温升|温降|rose by|fell by",subject,re.I):
            return False
    if kind in ("pressure","temperature") and _SENSOR.fullmatch(subject):
        return bool(re.search(r"\b(?:barometer|gauge|sensor|thermometer)\b",last,re.I))
    if kind=="length" and _ZH_TRIP.fullmatch(subject):
        return True
    option = _ALTERNATIVE.fullmatch(subject)
    if option:
        return bool(TERMS[kind]["subject"].fullmatch(option[1]) and
                    _shared_object(kind,option[1],last))
    if kind=="mass":
        short = re.fullmatch(r"(?:这|那)(袋|包|团|瓶|桶|罐|块|卷|盒|份)(?:的)?(?:净重|重量|重)(?:是|为|有)?",subject)
        if short:
            return short[1] in _CLASSIFIER.findall(last)
        # Existing material, package and scale handlers check subject identity.
        return False
    if not component_subject(subject,kind):
        return False
    if kind in ("duration","speed","length","temperature"):
        return True
    if re.fullmatch(r"its display (?:says|said|shows?|reads?)",subject,re.I):
        return bool(_labels(kind,last))
    return _shared_object(kind,subject,last)


def _fresh(text, value, units, role):
    kind, source = units[0]
    after = bind_fields(Fields(value,source,units[1][1],kind,role),validate=True)
    if after.status!="READY":
        return None
    fields = Fields(*after.quantity)
    spans = mentions(text, fields)
    if {"source","target","value"} <= {x.field for x in spans}:
        return replace(after,literals=spans),"request"
    return None


def continuation(previous, text, last):
    """One verified referent, one quantity, one operation. No model fields."""
    kind = previous.kind
    if (previous.question or previous.work_expression or kind not in _LABELS or
            not last or _UNRELIABLE.search(text)):
        return None
    text = text.strip()
    shape, units, numbers = _parts(text)
    if not numbers:
        prior = _parts(OPENER.sub("",last,count=1))[0]
        if not matches_location(shape,prior,kind):
            return None
        return _target(previous,shape,units,last) or trials.output(previous,shape,units,last)
    measurement = trials.measurement(previous,text,last,_REVERSE,shape,units,numbers)
    if measurement:
        return measurement
    if len(numbers)!=1 or len(units) not in (1,2) or any(u[0]!=kind for u in units):
        return None
    value = numbers[0]
    reverse = _REVERSE.match(shape)
    if reverse:
        if [u[1] for u in units]!=[previous.target,previous.source]:
            return None
        shape = shape[reverse.end():]
    opener = OPENER.match(shape)
    switch = False
    condition = _CONDITION.search(shape)
    if opener:
        shape = shape[opener.end():]
    elif condition:
        prefix = shape[:condition.start()].rstrip("，, ")
        if not _switch(prefix,kind,last):
            return None
        switch = True
        shape = shape[condition.end():].strip()
    trial = opener or switch
    if trial and not text.endswith(("?", "？", "呢")):
        return None
    if not (trial or reverse):
        # Fully explicit, new inputs are independent of the previous quantity.
        if (len(units)==2 and kind!="temperature" and
                re.fullmatch(r"那(?:么)? *# @ *(?:又|现在)?(?:是|等于|合)多少 *@",shape)):
            return _fresh(text,value,units,"scalar")
        if (kind=="temperature" and len(units)==2 and
                re.fullmatch(r"那(?:么)? *@ *(?:温度)?读数 *# *度 *(?:对应|换成|是) *@(?:是多少)?",shape)):
            return _fresh(text,value,units,"point")
        return None
    body = shape.removesuffix("呢").strip()
    body = re.sub(r"(?<=# @) instead(?=[,;.]|$)","",body,flags=re.I)
    parts = reading_parts(body,kind)
    if not parts or _CONFLICT.search(body):
        return None
    subject, goal = parts
    # "The one by the window" denotes a previously mentioned instrument.
    # This narrow subject is checked again against the verified device below.
    sensor = kind in ("temperature","pressure") and _SENSOR.fullmatch(subject)
    if _NEGATIVE.search(goal if sensor else body):
        return None
    if len(units)==1:
        if not trial or units[0][1]!=previous.source or goal:
            return None
    elif not reading_goal(goal,kind):
        if not re.fullmatch(r"(?:be in @|是几 *@|对应 *@)",goal,re.I):
            return None
    if switch:
        if kind not in _SWITCH_VERBS or not re.fullmatch(_SWITCH_VERBS[kind],subject):
            return None
    elif reverse:
        if not _reverse_subject(subject,previous):
            return None
    elif not _reading(subject,previous,last):
        return None
    return _transition(previous,value,units,previous.role)


def _reverse_subject(subject,previous):
    if previous.kind=="temperature":
        if previous.role=="interval":
            return bool(re.fullmatch(r"(?:how (?:large|big) is )?(?:a |an )?(?:temperature )?(?:rise|drop|change|difference) of",subject,re.I))
        return bool(re.fullmatch(r"(?:温度计)?(?:读数为|显示|读数是)",subject))
    if not subject or re.fullmatch(r"what (?:would|will|is)",subject,re.I):
        return True
    return component_subject(subject,previous.kind)
