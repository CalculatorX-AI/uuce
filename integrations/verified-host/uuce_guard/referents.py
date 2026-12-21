"""Positive subject references for alternate measurements in one verified session."""
from decimal import Decimal
import re

from .evidence import ITEMS, _FIELD_NAMES, field_request
from .units import context_pattern

OPENER = re.compile(r"^(?:(?:and )?what if |(?:and )?if |suppose (?:that )?|(?:let['’]s )?say (?:that )?|"
                    r"(?:那|那么)?(?:如果|要是|若是|若|假如|假设) *)", re.I)

_CHOICE = r"(?:i|we) (?:take|use|try|choose|pick|buy|order|select|switch to|took|used|chose|picked)"
_NAMED = {}
_INDIRECT = {}
for _kind,_noun in ITEMS.items():
    _NAMED[_kind] = re.compile(
        rf"{_CHOICE} (?:a|an|the|this|that) "
        rf"(?:(?P<size>smaller|larger|bigger|shorter|longer|lighter|heavier|other|new|second) )?"
        rf"(?:(?P<item>{_noun}) (?:marked|labelled|labeled|rated|measuring|holding|weighing|containing)"
        rf"(?: at| as)? # @|#(?: |-)@ (?P<suffix>{_noun}))", re.I)
    _INDIRECT[_kind] = re.compile(
        rf"(?:(?:could|can|would) you (?:please )?|please )?(?:give|show|put|express|report|convert|write|tell)"
        rf"(?: me)? (?:this|that|the) "
        rf"(?P<name>(?:smaller|larger|bigger|shorter|longer|lighter|heavier|other|new|second) "
        rf"(?:{_noun}))(?:['’]s (?:{_FIELD_NAMES[_kind]}))? (?:in|to|as) @(?: instead)?", re.I)

_ZH_OBJECTS = {
    "volume": r"花盆|箱子|水箱|油箱|杯子|瓶子|水壶|水桶|容器|杯|瓶|桶|罐|壶|水池",
    "length": context_pattern(r"路段|跑道|路径|线路|{zhLinearItem}"),
    "duration": r"音频|视频|节目|动画|影片|电影|录音|片段|定时器|计时器|课程|字幕|镜头|短片",
    "mass": r"袋子|包裹|包装|行李|箱子|砝码|样品|商品|面粉|货物",
}
_ZH_CHOICE = re.compile(
    r"(?:我|我们)?(?:改选|改用|选|选择|选用|挑|挑选|换成|换用|买|拿)"
    r"(?:(?P<field>容量|容积|长度|时长|重量|质量)(?:是|为))? *# @ *(?P<long>长)?的?"
    r"(?:(?:这|那|另一个)(?:个|款|种|件|段|条|只|袋|瓶)?|款|版本)")
_BOOK = re.compile(r"\b(?:book|notebook|sketchbook|textbook|journal|dictionary|novel|paperback|hardcover)\b",re.I)
_EDITION = re.compile(rf"{_CHOICE} (?:the|a|this|that) (hardcover|paperback|hardback)"
                      r"(?: edition)? (?:that |which )?(?:weighs|weighing|marked) # @",re.I)
_SAME_ITEM = re.compile(r"for (?:the |that |this )?(?:same )?([a-z]+)(?: edition)?, (.+)",re.I)
_SIZE = {"volume":("smaller","larger","bigger"),"mass":("lighter","heavier"),
         "duration":("shorter","longer"),"length":("shorter","longer")}

# Bind the operation, measured property and the preceding subject separately.
# Each expression must account for the whole source clause, including a
# single # @ pair. In particular, 'instead and get' cannot hide another value.
_SWITCH = r"(?:我|我们)?(?:改用|换成|换用|改成|选择|选用|选|换作|用|换)"
_DIMENSION = re.compile(_SWITCH + r" *# @ *(宽|长|高|厚|深)的(?:这|那)(?:块|张|件|条|幅|个|根|片|种|款)")
_SEGMENT = re.compile(_SWITCH + r" *# @ *的?(?:片头|片尾|开场|结尾|转场|间隔|字幕|旁白|片段|配音|视频|音频|录音)")
_BOTTLE = re.compile(_SWITCH + r" *# @ *的?(?:果汁|饮料|塑料|玻璃|牛奶|茶|咖啡|水|油|酒)?(?:瓶子|瓶|壶|罐子|罐|容器)")
_SCALE_ITEM = re.compile(
    r"(?:i|we) (?:weigh|weighed) (?:the|a|this|that|my) "
    r"(?:(?:striped|blue|red|green|new|other|second|next|small|large|ceramic|glass) ){0,2}"
    r"(?:bowl|jug|vase|pot|mug|plate|cup|bottle|package|parcel|box|bag|sample|item|suitcase)"
    r"(?: instead)? and (?:get|got|read|record|recorded) # @",re.I)
_USAGE = re.compile(
    rf"{_CHOICE} (?:a|the|this|that) (?:(?:smaller|larger|small|large|new|other|next|second) )?"
    r"(wheel|machine|device|lamp|charger|printer|heater|motor|fan|pump|oven|laptop) and "
    r"(?:it|its (?:session|cycle|run)) (?:uses|used|consumes|consumed) # @",re.I)
_SITE = r"(?:porch|desk|garden|outdoor|indoor|office|kitchen|hall|garage|roof|wall|room|basement|balcony)"
_LOCATION = re.compile(rf"(?:my|the|this|our) ({_SITE}) (barometer|thermometer|gauge|scale|timer|monitor) "
                       r"(?:reads|shows|displays|registers|indicates) # @",re.I)
_RECALL = re.compile(rf"(?:(?:could|can|may) i have|please (?:give|show) me|give me|show me) "
                     rf"(?:that|the|this) ({_SITE}) reading in @"
                     r"(?: for (?:the|my|a) (?:photo |image |chart )?(?:caption|record|log|report|label))?",re.I)


def alternate(clause, kind, original):
    if kind=="length":
        dim = _DIMENSION.fullmatch(clause)
        return bool(dim and dim[1] in original)
    if kind=="duration":
        return bool(_SEGMENT.fullmatch(clause) and re.search(r"播客|镜头|片头|片尾|字幕|视频|音频|录音|影片|动画",original))
    if kind=="volume":
        return bool(_BOTTLE.fullmatch(clause) and re.search(r"瓶|罐|壶|容器",original))
    if kind=="mass" and _SCALE_ITEM.fullmatch(clause):
        return bool(re.search(r"\b(?:weighs?|weighed|weight|mass|scale)\b",original,re.I))
    usage = _USAGE.fullmatch(clause)
    if usage and kind=="energy":
        return bool(re.search(r"\b"+usage[1]+r"\b",original,re.I))
    location = _LOCATION.fullmatch(clause)
    return bool(location and re.search(r"\b"+location[2]+r"\b",original,re.I))


def selected_location(shape, active):
    request = _RECALL.fullmatch(shape)
    if not request:
        return False
    head = re.split(r"[?,;] *",OPENER.sub("",active,count=1),1)[0]
    selected = _LOCATION.fullmatch(head)
    return bool(selected and selected[1].lower()==request[1].lower())


def selection(clause, previous, number, original):
    """Bind an explicitly selected item only in the verified input unit."""
    kind=previous.kind
    choice = _ZH_CHOICE.fullmatch(clause)
    if choice and kind in _ZH_OBJECTS:
        if choice["field"] and not re.fullmatch(_FIELD_NAMES[kind],choice["field"]):
            return False
        if choice["long"] and (kind != "length" or not re.search("长", original)):
            return False
        return bool(re.search(_ZH_OBJECTS[kind], re.split(r"[，。？！,;]",original,1)[0]))
    if kind == "mass" and _EDITION.fullmatch(clause):
        return bool(_BOOK.search(re.split(r"[0-9]",original,1)[0]))
    selected = _NAMED[kind].fullmatch(clause) if kind in _NAMED else None
    if not selected:
        return False
    item = selected["item"] or selected["suffix"]
    if not re.search(r"\b"+re.escape(item)+r"\b",re.split(r"[?？。;,，；]|\.\s",original,1)[0],re.I):
        return False
    size = (selected["size"] or "").lower()
    if size in ("","new","other","second"):
        return True
    allowed = _SIZE.get(kind,())
    if size not in allowed:
        return False
    old, new = Decimal(previous.value), Decimal(number)
    return new < old if size == allowed[0] else new > old


def named_target(shape, kind, active):
    """A comparative label must come from the last authenticated input edit."""
    if selected_location(shape, active):
        return True
    item = _SAME_ITEM.fullmatch(shape)
    if item and kind == "mass":
        clause = re.split(r"[?;,] *", OPENER.sub("",active,count=1),1)[0]
        prior = _EDITION.fullmatch(clause)
        return bool(prior and prior[1].lower()==item[1].lower() and field_request(item[2],kind))
    request = _INDIRECT[kind].fullmatch(shape) if kind in _INDIRECT else None
    clause = re.split(r"[?;,] *", OPENER.sub("",active,count=1),1)[0]
    prior = _NAMED[kind].fullmatch(clause) if request else None
    if not prior or not prior["size"]:
        return False
    label = prior["size"]+" "+(prior["item"] or prior["suffix"])
    return request["name"].casefold()==label.casefold()
