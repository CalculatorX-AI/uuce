"""Conditional measurements with independent subject, amount and output slots.

This parser sees only user text and a verified binding. It never reads model
suggestions. It runs only for paired requests and cannot authorize a tool.
"""
from decimal import Decimal
import re

from .components import TERMS, _compile, component_subject, component_tail, fronted_measurement
from .fields import Fields
from .evidence import _CONFLICT, _JOIN, conflicting_property, reading_goal, reading_subject
from .intent import _DECLARED, _DELTA, _FALL, _NEGATIVE, _POINT, _RISE
from .mentions import mentions
from .referents import OPENER
from .scenario import _DIMENSIONS, _measurement, _transition


_QUESTION = re.compile(
    r"^(?:what (?:would|will|do|should|could) (?:i|we) (?:get|enter|write|put|record|report|use)|"
    r"what (?:would|will) (?:that|this|it) be|how (?:would|will) (?:that|this|it) (?:look|read|change)) if ", re.I)
_SWITCH = _compile(
    r"(?:换(?:成|到|用)?|改用|改成|改走|再换|改为|移到|挪到|搬到|放到)"
    r"(?:一|另?一?个|另?一?只|一?条|一?根|一?块|一?支|一?台|一?袋|一?包|一?段)?"
    r"(?P<object>[^#@，,]{1,8})")
_CONDITION = re.compile(r"^(?:那|那么)?(?:如果|要是|若是|若|假如|假设) *")
_ITEMS = {
    "mass": r"(?:陶瓷?|瓷|纸|玻璃|金属|木|塑料|大|小)?(?:杯子?|碗|瓶子|水壶|罐子|盒子|盘子|背包|包裹|袋子|箱子|石头|样品|面粉|豆子|面团|花瓶|茶叶|苹果)",
    "volume": r"{zhVessel}|杯|碗|壶|罐|瓶|花瓶|玻璃瓶|油桶|茶壶|茶杯|盆|量杯|水杯|烧杯",
    "length": r"{route}|步道|小路|路线|路段|山路|赛道|跑道|木板|纸条|布料|绳子|丝带|电线|绳|线段|桌子",
    "pressure": r"{station}|气压计|胎压表|压力表|传感器",
    "temperature": r"{station}|传感器|温度计|温度表|气温计",
    "speed": r"{route}|码表|跑步机|汽车|自行车|电动车|小路|赛道|高速公路",
    "duration": r"{activity}|{clip}|片段|片头|片尾|赛道|动画|视频|录音|镜头|休息|热身|冲刺",
    "energy": r"台灯|风扇|电脑|冰箱|空调|电池|电表|设备|烤箱|电器",
}
_OBJECT = {kind: _compile(pattern) for kind, pattern in _ITEMS.items()}
_PROPERTY = {
    "mass": "重量|质量|净重", "volume": "容量|体积|容积", "length": "长度|距离|路程|宽度|高度",
    "pressure": "压力|气压|读数", "temperature": "温度|读数|气温|温差",
    "speed": "速度|车速|时速", "duration": "时长|时间|用时", "energy": "电量|能耗|耗电量",
}
_ZH_READING = {
    "mass": r"(?:称(?:出来|出|了|一下)?|称重|净重|重量|质量|重|秤上显示)(?:有|是|为|达)?",
    "volume": r"(?:里面|里边|其中|壶里|瓶里|杯里|里)?(?:只)?(?:装了?|装有|装着|装的是|倒了|倒入|容量是|能装|有|盛了|盛有|放了)",
    "temperature": r"(?:温度计|气温|温度|室温)?(?:读数|显示|调到|设为|设成|调成|设置为|设定为|升至|降至)(?:是|为|的是|变成|改成)?",
    "pressure": r"(?:气压计|仪表|压力表|胎压表)?(?:显示|读数|气压|压力|胎压)(?:为|是|变成|改为|显示)?",
    "speed": r"(?:码表|仪表|速度计|时速表)?(?:车速|时速|速度|读数|显示|记录|开到)(?:是|为|变成|达到|只有|显示)?",
    "length": r"(?:长度|宽度|距离|路程|厚度|高度|全长|长|宽|量出来|量出)(?:是|为|有|达)?",
    "duration": r"(?:耗时|用时|用了|花了|持续了?|时长|播放了?|需要|只用)(?:为|是|有)?",
    "energy": r"(?:消耗了?|用了?|耗电量|用电量|电量|耗电|显示)(?:是|为|有|了)?",
}
_ZH_MEASURED = {k: _compile(r"(?:(?:这|那)?(?:个|只|条|根|块|支|台|段|次)?(?:" + _ITEMS[k] +
                            r")(?:的|里|上)?|它的?|现在|实际|这次|只)?(?:" + verb + ")")
                for k, verb in _ZH_READING.items()}
_ZH_PROPERTY = {k: _compile(v) for k,v in _PROPERTY.items()}
_ROUTE = _compile(r"(?:我|我们)?(?:改走|走|跑|骑|选|换成|换|走完|改跑|改骑)(?:{route})?(?:的)?(?:那|这|另一|一)?(?:条|段|圈)?")
_ROUTE_TAIL = re.compile(r"的(?:路|路线|赛道|跑道|路段|小路|山路|步道|公路)")
_LOCATION = _compile(r"(?P<place>{station})(?:的)?(?:那|这)(?:支|个|台)(?:温度计|传感器|气压计)?(?:显示|读数)(?:为|是|的是)?")
_DEVICE = re.compile(r"温度计|温度表|气温计|气压计|气压表|压力表|传感器")
_DELTA_CUE = re.compile(r"(?:温度|室温|气温)?(?:变化幅度|变化量|温差|温度差|温升|温降|升温|降温|升高|降低|上升|下降|相差)(?:为|是|了|有)?")
_IMPLICIT = re.compile(
    r"(?:what (?:would|will|should|do|could) (?:i|we) (?:enter|put|write|note|record|report|use|get|log)"
    r"(?: down)?(?: for (?:that|it|this))?|what (?:would|will) (?:that|this|it) be|"
    r"(?:那|这)?(?:又|该|要|应该)?(?:怎么|如何)(?:算|换算|写|记|填)|该填多少)", re.I)
_ATTRIBUTE = {
    "length": re.compile(r"(?:long|wide|high|deep|tall|thick)", re.I),
    "duration": re.compile(r"(?:long|in length|in duration)", re.I),
}
_COMPARATIVE = re.compile(r"\b(larger|smaller|shorter|longer|lighter|heavier|wider|narrower)\b", re.I)


def embedded_question(text):
    return bool(_QUESTION.match(text.lstrip()))


def _condition(shape, kind):
    """Read a condition, optionally preceded or followed by a typed switch."""
    opener = OPENER.match(shape) or _QUESTION.match(shape)
    rest = shape[opener.end():] if opener else shape
    halves = _JOIN.split(rest, maxsplit=1)
    if len(halves)==2 and kind in _OBJECT:
        switch = _SWITCH.fullmatch(halves[0])
        if switch and _OBJECT[kind].fullmatch(switch["object"]):
            if opener:
                return halves[1], switch["object"]
            inner = _CONDITION.match(halves[1])
            if inner:
                return halves[1][inner.end():], switch["object"]
    return (rest, "") if opener else (None, "")


def _role(previous, subject, goal, explicit_pair):
    if previous.kind!="temperature":
        return "scalar"
    interval = bool(_DELTA.search(subject) or _DELTA_CUE.fullmatch(subject))
    point = bool(_POINT.search(subject) or _ZH_MEASURED["temperature"].fullmatch(subject))
    if point and interval:
        return None
    role = "interval" if interval else "point" if point else previous.role
    if ((role=="point" and _DELTA.search(goal)) or (role=="interval" and _POINT.search(goal))):
        return None
    if role!=previous.role and (not explicit_pair or not (interval and _DELTA.search(goal)
                                                        or point and _POINT.search(goal))):
        return None
    return role


def _compatible(subject, previous, last, switched):
    """Require a complete, kind-specific measurement, never just a noun."""
    kind = previous.kind
    if kind=="temperature" and _DELTA_CUE.fullmatch(subject):
        return True
    if kind in ("pressure","temperature"):
        loc = _LOCATION.fullmatch(subject)
        if loc:
            return loc["place"] in last
    if kind=="volume":
        into = re.fullmatch(r"(?:往|向|在)(壶|瓶|杯|桶|罐|碗|容器)(?:里|中|内)(?:倒入|加了|装了?|放入|盛了)",subject)
        if into:
            return into[1] in last
    if re.match(r"(?:it|this|that|the same one)\b|它",subject,re.I):
        return bool(_measurement(subject,last,kind,previous.role))
    if _ZH_MEASURED[kind].fullmatch(subject):
        return True
    if component_subject(subject,kind) or reading_subject(subject,kind):
        if switched or kind in ("duration","speed","temperature","pressure"):
            return True
        # Without an explicit change, a new named object must share the
        # current subject. Numeric compatibility alone is insufficient.
        if re.search(r"[a-z]",subject,re.I):
            return any(TERMS[kind]["item"].fullmatch(word)
                       and re.search(r"\b"+re.escape(word)+r"\b",last,re.I)
                       for word in subject.split())
        return bool(re.search(r"(?:跑|骑|走|开|步行|行驶)",subject) and kind=="length")
    if kind=="duration":
        timed = re.fullmatch(r"(?:i|we) (?:gave|give|set) (.+?) (?:an? )?(?:fade|duration|delay|pause|time|runtime) of",subject,re.I)
        return bool(timed and TERMS[kind]["subject"].fullmatch(timed[1]))
    return False


def _subject(subject, tail, previous, last, switched):
    kind = previous.kind
    if kind=="length" and _ROUTE_TAIL.fullmatch(tail):
        return bool(_ROUTE.fullmatch(subject))
    if tail and not (component_tail(tail,kind) or kind in _ATTRIBUTE and _ATTRIBUTE[kind].fullmatch(tail)):
        return False
    # A choice still needs an explicit measurement predicate. A comparative
    # without a quantity cannot change the subject of a prior measurement.
    choice = re.fullmatch(r"(?:i|we) (?:use|used|took|take|try|tried|switch to|switched to|chose) (.+)",subject,re.I)
    if choice:
        if kind=="speed" and re.fullmatch(
                r"(?:the |a )?(?:(?:lakeside|riverside|coastal|mountain|forest|park|scenic|main|side|country|highway) )?"
                r"(?:road|route|path|highway|trail|track) at",choice[1],re.I):
            return True
        return bool(TERMS[kind]["predicate"].fullmatch(choice[1]))
    description = re.fullmatch(
        r"(.+) (?:i|we) (?:frame|print|cut|weigh|measure|make|pack|use|try|test|pick) next (.+)",subject,re.I)
    if description:
        return bool(TERMS[kind]["subject"].fullmatch(description[1]) and
                    TERMS[kind]["verb"].fullmatch(description[2]))
    return _compatible(subject,previous,last,switched)


def _order_ok(subject, previous, value, source):
    markers = _COMPARATIVE.findall(subject.lower())
    if not markers:
        return True
    if len(markers)!=1 or source!=previous.source:
        return False
    before, after = Decimal(previous.value), Decimal(value)
    return after < before if markers[0] in ("smaller","shorter","lighter","narrower") else after > before


def _checked(previous, text, units, value, role):
    """Both the role of each unit and its occurrence must be independently proven."""
    if role is None or len(units)==1 and units[0][1]!=previous.source:
        return None
    change = _transition(previous,value,units,role)
    if not change or change[0].status!="READY":
        return None
    fields = Fields(*change[0].quantity)
    required = {"source","value"}
    if len(units)==2:
        required.add("target")
    if not required.issubset(m.field for m in mentions(text,fields)):
        return None
    return change


def measurement(previous, text, last, reverse, shape, units, numbers):
    kind = previous.kind
    if kind not in _OBJECT or not text.rstrip().endswith(("?","？","呢")):
        return None
    if (len(numbers)!=1 or len(units) not in (1,2) or any(u[0]!=kind for u in units)
            or (len(units)==2 and units[0]==units[1])):
        return None
    value = numbers[0]
    marker = reverse.match(shape)
    if marker:
        body, switch = shape[marker.end():], ""
    else:
        body, switch = _condition(shape,kind)
    if not body:
        return None
    body, instead = re.subn(r"(?<=# @) instead(?=$|[.,;])", "", body.removesuffix("呢").strip(), flags=re.I)
    if (_NEGATIVE.search(body) or _CONFLICT.search(body) or conflicting_property(body,kind)
            or any(k!=kind and p.search(body) for k,p in _DECLARED.items())):
        return None
    if kind=="temperature" and _RISE.search(body) and _FALL.search(body):
        return None
    if kind=="length" and any(p.search(body) and not p.search(last) for p in _DIMENSIONS):
        return None
    if len(units)==2 and fronted_measurement(body,kind):
        units = units[::-1]
        if kind=="temperature":
            return None
        if marker and [u[1] for u in units]!=[previous.target,previous.source]:
            return None
        return _checked(previous,text,units,value,previous.role)
    if marker and [u[1] for u in units]!=[previous.target,previous.source]:
        return None
    match = re.fullmatch(r"([^#@]*)# *@(.*)",body)
    if not match:
        return None
    subject = match[1].strip()
    parts = _JOIN.split(match[2].strip())
    if len(parts)>2:
        return None
    tail, goal = parts[0], parts[1] if len(parts)==2 else ""
    if not goal and "@" in tail:
        goal, tail = tail, ""
    if len(units)==2:
        if not reading_goal(goal,kind):
            return None
    elif goal and not _IMPLICIT.fullmatch(goal):
        return None
    if switch and kind in ("temperature","pressure") and not _DEVICE.search(last):
        return None
    if subject in ("是","为","有","it is","it were","it was"):
        if switch or len(units)!=2 or tail:
            return None
    elif not _subject(subject,tail,previous,last,bool(switch or instead)):
        return None
    if not _order_ok(subject,previous,value,units[0][1]):
        return None
    role = _role(previous,subject,goal,len(units)==2)
    return _checked(previous,text,units,value,role)


_EN_OUTPUT = re.compile(
    r"(?:give me|show me|express|write|record|convert|how (?:would|does|will)|can i get) "
    r"(?:that|this|the) ([a-z]+(?:['’]s)?(?: [a-z]+){0,3}?)(?: look| read| be)? (?:in|as|to) @"
    r"(?: too| as well| instead)?", re.I)
_ZH_OUTPUT = re.compile(
    r"(?:那|那么)?(?:这|那)(?:个|条|只|次|段|支)"
    r"([^#@的]{1,8})(?:的([^#@]{1,4}))?(?:用|换成|按|写成|改用) *@"
    r"(?:怎么算|怎么写|怎么记|是多少|写是多少|是多少呢|呢)?")


def _named(phrase, kind, last):
    phrase = re.sub(r"['’]s\b","",phrase.lower())
    words = phrase.split()
    if len(words)>1 and TERMS[kind]["property"].fullmatch(words[-1]):
        # A reading is itself an object, as in "afternoon reading".
        if not TERMS[kind]["subject"].fullmatch(phrase):
            words.pop()
    label = " ".join(words)
    return bool(TERMS[kind]["subject"].fullmatch(label)
                and re.search(r"\b"+re.escape(label)+r"\b",last,re.I))


def output(previous, shape, units, last):
    """A new target cannot recover a name from an abandoned scenario."""
    kind = previous.kind
    if (kind not in _OBJECT or len(units)!=1 or units[0][0]!=kind
            or units[0][1] in (previous.source,previous.target) or _CONFLICT.search(shape)):
        return None
    if kind=="length" and any(p.search(shape) and not p.search(last) for p in _DIMENSIONS):
        return None
    en, zh = _EN_OUTPUT.fullmatch(shape), _ZH_OUTPUT.fullmatch(shape)
    if zh:
        if not _OBJECT[kind].fullmatch(zh[1]) or zh[1] not in last:
            return None
        if zh[2] and not _ZH_PROPERTY[kind].fullmatch(zh[2]):
            return None
    elif not en or not _named(en[1],kind,last):
        return None
    if _role(previous,"",shape,False) is None or conflicting_property(shape,kind):
        return None
    return _transition(previous,previous.value,[(kind,previous.source),units[0]],previous.role)
