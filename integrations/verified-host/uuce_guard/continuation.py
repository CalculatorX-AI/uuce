"""Bounded edits of one authenticated measurement. No access to assistant text."""
import re
from dataclasses import replace

from .fields import FAMILIES, KINDS
from .evidence import field_request, qualifiers, same_observation, _FIELD_NAMES
from uuce_agent.numbers import amount
from .intent import bind_fields, _BYPASS, _NONCURRENT, _UNASSERTED, _normalize, _NUM, _DECLARED, _inspect_request
from .units import context_pattern, scan
from .mentions import edit_pattern, directory_edit
from .phrases import polite, target_clause
from .referents import named_target

_END = " .?!。！？"
# Preservation clauses qualify a change to the opposite field only.
# Neither a unit nor an amount can be hidden in a modifier.
_OUTPUT = r"(?:output|target) unit"
_INPUT = r"(?:input|amount|value|number|measurement)"
_REGIONAL = frozenset(uid for options in FAMILIES for uid in options)
_KEEP = {
    "value": (
        r"(?:(?:原来|之前|刚才)的?)?(?:换算)?方向(?:照旧|保持不变|不变)|"
        r"(?:keep (?:the )?(?:same |original )?direction|same direction)|"
        rf"(?:(?:same|keep(?:ing)? (?:the )?(?:same|current|previous)) {_OUTPUT}|"
        rf"(?:keep(?:ing)? )?(?:the )?{_OUTPUT} unchanged|"
        r"(?:保持|保留|沿用)?(?:输出|目标|结果)单位(?:照旧|不变|保持不变|沿用上次|和之前一样))"),
    "target": (
        r"(?:数值|数字|输入值)(?:就)?按(?:修正|更正|修改)后的|"
        r"(?:请)?(?:只|仅)(?:改|换|调整|更改)(?:目标|输出)单位|"
        r"(?:please )?(?:only|just) change (?:the )?(?:target|output) unit|"
        r"keep(?:ing)? (?:the )?source(?: unit)?|"
        rf"(?:leave (?:the )?(?:original |previous )?{_INPUT} (?:alone|unchanged)|keep(?:ing)? (?:the )?(?:original |previous )?{_INPUT} unchanged)|"
        r"(?:其余|其他|别的)(?:都)?(?:照旧|不变|保持不变)|"
        rf"(?:(?:keep(?:ing)? |with )?(?:the )?(?:same|original) {_INPUT}|"
        rf"keep(?:ing)? (?:the )?{_INPUT}|(?:keep(?:ing)? )?(?:the )?(?:original )?{_INPUT} unchanged|"
        r"(?:保持|保留)?(?:(?:原|原始|原来|最初|输入)的?)?(?:数值|输入值|数字|输入|输入单位)(?:照旧|不变|保持不变|沿用上次)|"
        r"(?:保持|保留|别改)(?:最初|原来|原始)的?(?:量|数值|输入|输入单位))"),
}
_BEFORE = {k: re.compile("^(?:" + pattern + r")(?:[，,；;] *| +)(?:but |and )?", re.I)
           for k, pattern in _KEEP.items()}
_AFTER = {k: re.compile(r"(?:[，,；;] *| +)(?:" + pattern + r")\Z", re.I)
          for k, pattern in _KEEP.items()}
_MODIFIER = re.compile(r"^(?:(?:请)?(?:只需|只|仅)|(?:please )?(?:just|only) )", re.I)
_QUANTITY_EDIT = {
    kind: re.compile(
        rf"(?:(?:(?:correction[,:]|actually,?|sorry,?) )?(?:the |my |that |this |actual |corrected |original )?(?:{names})(?: reading| value)? "
        r"(?:(?:is|was|should be|needs to be)(?: actually| now| really)?|actually (?:is|was)) |"
        rf"(?:请)?(?:把|将)?(?:实际|原始|原来|现在|刚才的|这个)?(?:{names})(?:读数|数值)?"
        r"(?:其实|实际|再|现在)?(?:是|为|应该是|应为|改为|改成|更改为|改到|调整为|更正为|更新为|更新成) *)#(?: @)?", re.I)
    for kind, names in _FIELD_NAMES.items()
}
_ROLE_WORDS = {"point": re.compile(r"温度读数|读数|\b(?:point|reading)\b", re.I),
               "interval": re.compile(r"温差|温度差|\b(?:difference|interval)\b", re.I)}
# These modifiers assert facts about the previous turn. They are never
# instructions to infer or change an unresolved convention or role.
_PRESERVE = re.compile(
    r"^(?:(?P<convention>(?:沿用|保持|保留)(?:这个|该|同一|原来的|之前的)(?:制式|定义)|"
    r"(?:keep|use) (?:the same|that|this) convention)|"
    r"keep (?:it |that )?as (?:an? )?(?:temperature )?(?P<interval>difference|interval)|"
    r"(?P<point>keep (?:it |that )?as a (?:temperature )?reading))"
    r"(?:[，,] *| +)(?:and |but )?", re.I)
_MISSING_EDIT = re.compile(
    r"(?:(?:请)?(?:只|仅)(?:改|换|调整|更改)(?P<zh>目标单位|输出单位|数值|数字|输入值)"
    r"(?:[，,] *(?:其余|其他)(?:都)?(?:不变|照旧))?|"
    r"(?:please )?(?:only|just) change (?:the )?(?P<en>target unit|output unit|value|amount)"
    r"(?:,? keep everything else unchanged)?)", re.I)
_EDIT_AMOUNT = re.compile(r"(?:(?:请)?(?:改为|改成|换成|更正为) *)?#(?: *@)?")
_REVISE = re.compile(
    r"(?:the |that |my )?(?:original |corrected |new |actual )?(?:amount|value|number|measurement|reading|figure) "
    r"(?:should (?:actually )?be|is|was|needs to be)(?: actually| really| now)? #(?: @)?(?: instead)?|"
    r"(?:把|将)?(?:显示值|读数|测量值|记录值|输入量|原数|原值)(?:再)?(?:改成|改为|换成|更正为|应为|应该是) *#(?: @)?|"
    r"(?:请)?(?:把|将)?(?:原来|之前|刚才)的(?:数值|数字|输入值)(?:改成|改为|换成|更正为) *#|"
    r"(?:(?:不是|不对)[，,] *)?(?:改成|改为|更正为) *# @(?:呢)?|"
    r"(?:now |please )?use #(?: @)?,? same (?:units|direction|conversion)|"
    r"(?:刚才|前面|之前)(?:的)?@数(?:再)?(?:改为|改成|换成|更正为) *#|"
    r"(?:原来)?(?:单位|方向|其他|其余)(?:不用动|保持不变|照旧|不变)[，,] *(?:数字|数值|数量)(?:再)?(?:改成|改为|换成|更正为) *#|"
    r"(?:温度计的?)?读数(?:改成|改为|是|为) *#(?:[，,] *(?:其他|其余|单位|方向)(?:都一样|照旧|不变))?|"
    r"(?:现在|刚才)?(?:实际|实际数值|实际输入)(?:为|是) *#(?: @)?|"
    r"(?:改成|换成|改为) *#(?: @)?[，,] *(?:输出单位|方向|单位|其他|其余)(?:不变|照旧)|"
    r"(?:correction[,:] |actually,? |sorry,? )(?:use|make it|make that) #(?: @)?(?: instead)?|"
    r"(?:只改|只换|仅调整|请把|把|将)?(?:原始|输入|原)?(?:数值|输入值|数字|数量)(?:改成|改为|换成|调整为|更改为|更正为|设为) *#(?: *@)?"
    r"(?:[，,] *(?:其余|其他|单位|方向|换算方向|输出单位)(?:不变|照旧|保持不变))?|"
    r"(?:please |now )?(?:replace|update|correct|change|set) (?:the )?(?:original |input )?(?:amount|number|value) "
    r"(?:with|to) #(?: @)?(?:,? (?:same (?:units|direction)|keeping the (?:units|direction) unchanged))?|"
    r"(?:(?:下一件|下一个|另一件|另一个)(?:样品|包裹|物品|物件)(?:重|是|为|测得)? *# @"
    r"[，,] *(?:还是|仍然|继续)?按(?:前面|刚才|之前)的单位换算|"
    r"(?:只改|只换|仅更改)(?:数值|数字)[，,] *(?:改成|改为|换成|用) *#|"
    r"for the (?:next|second|other) (?:entry|row|record|sample) use #(?: @)?(?: instead)?|"
    r"(?:what|how) about #(?: @)?|(?:那么|那) *(?:换成)?# *(?:@)?(?:呢|怎么样)?|"
    r"(?:correction[,:] |actually,? |sorry,? |i meant |use |make (?:it|that) |change (?:it|the amount) to )"
    r"(?:(?:the )?(?:label|sticker|record|display) (?:actually )?(?:says|reads|shows) )?#(?: @)?(?: instead)?(?:,? same units)?|"
    r"(?:keep (?:that|the) (?:interpretation|direction|pair|units) but use |"
    r"(?:leave the units in that last request intact and )?replace the (?:amount|value) with )#(?: instead)?|"
    r"(?:the (?:larger|other|smaller|second|next) [a-z]+ (?:says|reads|shows|holds|weighs) )# @, same (?:edition and output|units|pair|conversion)(?: please)?|"
    r"use the same (?:pair|units|conversion) for the (?:next|other|second) [a-z]+, (?:which is|weighing|measuring) # @|"
    r"keep the reversed direction\. the (?:replacement|next|second) [a-z]+ (?:measures|weighs|is) # @|"
    r"(?:再核对一次[，,]|请再核对[，,])?(?:读数抄漏了开头的数字[，,]|更正(?:一下)?[，,]?|刚才(?:写|说|抄)错了[，,]?|数值|原数值|实际)(?:实际)?(?:应为|是|为|改为|换成|改成)?"
    r" *# *@?(?:[，,](?:输出单位照旧|其他不变|单位不变|目标单位不变|照旧|仍用(?:刚才)?相同的输入和输出单位))?)", re.I)
_TARGET = re.compile(
    r"(?:改成|改为|改用|重新)?(?:换算为|转换为|换为|转为|改成换算成) *@(?:表示|输出|呢)?|"
    r"(?:那|请|再|那请)?(?:这个量|这个数值|这个结果|这个数|这次的数值|这一数值)?"
    r"(?:换成|换算成|换算为|转成|转为|改为|转换成|改成) *@ *(?:又|则|会)?(?:是多少|有多少)(?:呢)?|"
    r"(?:please )?(?:give|show|put|tell|express|report|convert)(?: me)? (?:the |this |that )?"
    r"(?:amount|value|result|answer|quantity|figure|number|measurement) (?:in|as|to) @(?: this time| instead| too)?|"
    r"(?:(?:and |then )?(?:what|how) about (?:giving (?:me )?(?:it|that) )?in |"
    r"(?:could|can|would) you (?:please )?(?:also )?(?:give|show|report|express|put) "
    r"(?:me )?(?:it|that|the result|the answer|the same (?:value|amount)) in )@(?: instead| too)?|"
    r"(?:那|那么|现在|再|然后)?(?:请|麻烦|能不能|能否|可以)?(?:帮我)?(?:再|也)?"
    r"(?:换算成|转换成|转成|换成|改成|转为|用|以) *@ *(?:表示|换算|算|为单位)?(?:是多少|多少|怎么样|呢|可以吗|行吗|吗)|"
    r"(?:请)?(?:把|将)?(?:目标|输出|结果)(?:的)?单位(?:改为|改成|换成|调为|设为|换算成|改用) *@|"
    r"(?:这次|现在|那|然后)?(?:请|麻烦)?(?:仍旧|仍然|仍|继续)?(?:改用|用|以) *@ *(?:来)?(?:表示|输出|标注|记录|写出|填写)|"
    r"(?:now |please |instead )?use @ (?:as|for) (?:the |my )?(?:target|output|destination)(?: unit)?(?: instead)?|"
    r"(?:改成|改为)(?:换算成|换成|转成) *@|"
    r"(?:请)?(?:换算成|换成|改成|改为|改用|转成) *@[，,] *(?:其余|其他|输入|原数值)(?:都)?(?:不变|照旧|保持不变)|"
    r"(?:(?:请|再)?(?:把)?(?:目标单位|输出单位|目标|结果)?改回 *@(?:呢)?)|"
    r"(?:now |please )?(?:change|switch|set) (?:the )?(?:target|output)(?: unit)? to @|"
    r"(?:(?:请|麻烦|再|现在|然后)?(?:再)?(?:帮我)?(?:把|将)?(?:输出|结果|目标|输出单位|目标单位|答案)"
    r"(?:改用|改成|改为|换成|换算成|转成|用|以|更改为|设为) *@(?:来)?(?:表示|输出|填写|为单位)?"
    r"(?:[，,] *(?:(?:别改|保持|保留)(?:最初|原来|原始)的?(?:量|数值|输入|输入单位)|(?:原始|原来)?(?:数值|输入|输入单位)不变))?|"
    r"(?:now |please )?(?:give|express|show|report|write|convert|display|return)(?: me)? (?:that|it|(?:the |this |that )?(?:answer|result|output|same amount)) "
    r"(?:in|as|to|using) @(?: instead|,? (?:keeping|with) the (?:same|original) (?:value|input|amount))?|"
    r"(?:now |please )?(?:use|switch to) @ (?:for|as) (?:the )?(?:result|output|target|answer)(?: unit)?)|"
    r"(?:(?:leave the original (?:length|amount|measurement) alone\. )?(?:now )?"
    r"(?:(?:i |we )?(?:want|need) |(?:please )?(?:give|express|report|show|convert|put|write)(?: me)? "
    r"(?:it|that|the result|that corrected amount|the original amount|the same amount) (?:in|to) |"
    r"(?:change|switch) (?:the )?(?:output|target|output unit|target unit) to |(?:now |and )?in )"
    r"@(?: as the (?:output|target)(?: now)?|, keeping the input unit| instead|,? please)?|"
    r"(?:(?:同一个|同一|刚才的|刚才那笔|这个)(?:压力|数值|重量|长度|功|面积|体积|读数)[，,]?)?"
    r"(?:现在|那就|请|再|那)?(?:目标单位|输出单位|结果)?(?:改成以|换算成|改成|改用|换成|转为|用|以|改为) *@"
    r"(?:为单位(?:输出)?|表示|来写|呢)?(?:[，,]做功数值沿用原记录)?|"
    r"如果表头要求填@[，,]最初那笔(?:延迟|时间|长度|重量)该填多少)", re.I)
_WITH_INPUT = re.compile(
    r"(?:show|display|give|tell|report|use|return)(?: me)?(?: (?:it|the result|the answer))? "
    r"(?:in |as )?@(?: this time| instead)?", re.I)
_COMPLETE = re.compile(
    r"(?:(?:please )?use @ as (?:the )?(?:target|output)(?: unit)?|"
    r"(?:(?:use|in|to|i need|i want|the (?:target|output) is) )?@(?:,? please)?|"
    r"(?:选好了[，,])?(?:结果|目标单位|输出单位|目标|输出)?(?:是|为|用|以|选|填|选用|请用|换成)? *@(?:给我|表示|就行|为单位)?)", re.I)


def _parts(text):
    if (_BYPASS.search(text) or _NONCURRENT.search(text) or _UNASSERTED.search(text)
            or any(c in text for c in "#@")):
        return "", [], []
    if re.search(r"[0-9]\.\.", text):
        return "", [], []
    text = polite(_normalize(text)).rstrip(_END)
    units, start, parts = [], 0, []
    for i,j,unit in scan(text):
        parts.extend((text[start:i], "@"))
        units.append(unit)
        start = j
    masked = "".join(parts+[text[start:]])
    values = [amount(n) for n in _NUM.findall(masked)]
    if len(values) > 1 or None in values:
        return "", [], []
    shape = re.sub(r"#(?=@)", "# ", _NUM.sub("#", masked))
    return shape, units, values


_SOURCE = re.compile(r"(?:(?:(?:the )?(?:source|input)(?: unit)? is |from )?@|(?:原单位|输入单位)(?:为|是)?@)", re.I)


def single_unit(text, side):
    shape, units, _ = _parts(text)
    pattern = _COMPLETE if side == "target" else _SOURCE
    if len(units)==1 and (pattern.fullmatch(shape) or (side=="target" and target_clause(shape))):
        return units[0]
    return None


def _matches(unit, source, kind):
    if unit[0] is None:
        return source[3:] in unit[2]
    return unit == (kind,source)


def _field_edit(shape, field):
    # Parse exactly one edit with at most one preservation clause. Retain
    # legacy complete corrections (e.g. "Actually, ...") as single clauses.
    core = _BEFORE[field].sub("", shape)
    if core == shape:
        core = _AFTER[field].sub("", shape).rstrip()
    preserved = core != shape
    edit = _MODIFIER.sub("", core)
    if field == "value":
        return (_REVISE.fullmatch(edit) or _REVISE.fullmatch(core)
                or (preserved and _EDIT_AMOUNT.fullmatch(edit)))
    return _TARGET.fullmatch(edit) or target_clause(edit) or (preserved and _WITH_INPUT.fullmatch(edit))


_KEEP_AMOUNT = r"keep (?:that |the )?(?:same )?(?:number|amount|value)(?: at)?(?: #)?"
_SWAP = r"(?:flip|reverse|swap) (?:the |that )?(?:conversion direction|direction|units|conversion)"
_CONNECT = r"(?:[,;] *(?:(?:but|and) )?| (?:but|and) )"
_REVERSE_SAME = re.compile(
    rf"(?:{_KEEP_AMOUNT}{_CONNECT}{_SWAP}|{_SWAP}{_CONNECT}{_KEEP_AMOUNT}|"
    r"(?:数字|数值)(?:保持)?不变[，,] *(?:把)?(?:换算)?方向(?:反过来|对调))", re.I)
_STATED_PAIR = re.compile(r"[:,;] *(?:from )?@ (?:into|to) @$", re.I)
_STATED_SOURCE = re.compile(
    r"^(?:for|using|with|keep(?:ing)?) (?:that |this |those |the )?(?:same|original) # @[;,] *", re.I)
_PRESERVED_NUMBER = re.compile(r"(?:数值|数字|数量|输入值)(?:仍是|仍然是|还是|保持|依旧是) *#")
_USE_SYSTEM = re.compile(r"(?:请)?(?:改用|改成|改为|改按|换成|换为|输入单位是|原单位是) *@")
_KEEP_TARGET = re.compile(r"(?:仍|还是|仍然)?(?:换算成|换成|转为|求多少|是多少|输出|用) *@(?:表示)?")
_AS_ROLE = re.compile(
    r"(?:treat|interpret|use|take) (?:it|that|this|the value|#(?: @)?) as (?:a |an )?(?:temperature )?"
    r"(?P<role>difference|interval|reading|point)(?: instead)?"
    r"(?:[.,;] *(?:what is |give me |show |report |express )?(?:the )?(?:temperature )?"
    r"(?P<output>difference|interval|reading|point) in @)?", re.I)
_SAME_UNIT = re.compile(
    rf"(?:keep (?:that|the) (?:input|source) unit and (?:number|value|amount){_CONNECT})?"
    r"(?:make|set) (?:the )?(?:destination|output|target) unit (?:to )?the same as (?:the )?"
    r"(?:source|input)(?: unit)?(?: this time)?", re.I)
_SWITCH_SYSTEM = re.compile(
    rf"{_KEEP_AMOUNT}{_CONNECT}(?:use|switch to) @(?: instead)?"
    rf"(?:{_CONNECT}(?:still )?(?:give me|convert to|report in) @)?", re.I)
_CORRECTION = re.compile(r"^(?:(?:我|刚才|之前)?(?:看错了|说错了|说岔了|记错了|少报了(?:一截)?)|更正一下)[，,] *")
_KEEP_DEST = re.compile(r"[，,] *(?:仍然|还是|继续)(?:换成|换算成|转成|用) *@(的温差|的读数)?$")
_ROLE_CHANGE = re.compile(
    r"(?:(?:我指的|我说的|这个数|#)是)?(温差|温度差|升温幅度|温升|温度读数|读数)"
    r"[，,] *(?:而)?不是(温差|温度差|升温幅度|温升|温度读数|读数)")
_DELTA_EDIT = re.compile(
    r"(?:这个|刚才的)?(?:温差|温度差|变化幅度|幅度)(?:再|其实)?(?:改成|改为|是|为) *#(?: @)?"
    r"(?:[，,] *(?:其他|其余)(?:照旧|不变|沿用刚才的))?")


_NEW_MEASURE = re.compile(
    r"(?:(?:现在|这次|请)?(?:改成|改为|换成|用|输入|读数是|读数为)|"
    r"(?:now )?(?:use|take|the reading is|the input is)) *# @", re.I)
_DIRECTION = re.compile(
    r"(?:仍然|还是|仍|请|继续)?(?:求|求多少|换成|换算为|用|改用|相当于多少) *@(?:表示)?|"
    r"(?:how many @(?: is (?:this|that|it))?|(?:express|give|show) (?:it|that|this) in @)", re.I)
_UNIT_CHANGE = re.compile(r"(?:现在|这次)?(?:读数|输入|原始|源)单位(?:改为|换成|改成) *@")
_NEW_ROLE = re.compile(
    r"(?:我说的|我指的|这次的|这个)? *# *@ *(?:表示|指的是|指|是)(温度读数|读数|温度差|温差)")
_ASK_ROLE = re.compile(
    r"(?:对应|相当于|换算成|换成)?(?:多少|几) *@ *(温度读数|读数|温度差|温差)")
_SYSTEM = re.compile(r"(?:(?:those|these) are|i meant|use) @(?: instead)?", re.I)
_STILL = re.compile(r"(?:the )?(?:amount|value|number) is (?:still )?# @", re.I)
_PREVIOUS_UNIT = re.compile(r"(?:刚才|之前)(?:说|提到|用)的 *@")
_CORRECT_FIELD = re.compile(
    r"(?:我)?把(桶|瓶|杯子|水箱|油箱|箱子|包裹|绳子|木板|电缆|桌子|架子)的"
    r"(容量|容积|体积|重量|质量|长度|宽度|高度)(?:记|写|看|报)(?:小|大|错)了")
_NEW_VALUE = re.compile(r"(?:那就|请)?(?:按|用|改成|改为) *# *(?:算|计算|换算)?(?:吧)?")


def unclear_unit(previous, text):
    """A specified family member could be either a corrected source or a target."""
    shape, units, _ = _parts(text)
    if (previous.question or previous.work_expression or len(units)!=1
            or units[0][0]!=previous.kind or units[0][1] in (previous.source,previous.target)
            or not any(previous.source in f and units[0][1] in f for f in FAMILIES)):
        return None
    labels = _FIELD_NAMES.get(previous.kind,"")
    if re.fullmatch(rf"(?:(?:刚才|之前|前面)?(?:那个|这个|的)?(?:{labels}|数值|量))?"
                    r"(?:改)?按 *@ *(?:来)?算(?:是多少|呢)?|(?:please )?(?:use|try) @(?: this time| instead)?",shape,re.I):
        return units[0][1]
    return None


def resolve_unit(previous, text, uid):
    """Require a fresh unambiguous unit label and its purpose on the user channel."""
    shape,units,_ = _parts(text)
    if units != [(previous.kind,uid)]:
        return None
    if re.fullmatch(r"(?:原|来源|输入|源)单位(?:是|用|改为|换成|改成) *@|"
                    r"(?:use @ as (?:the )?(?:source|input)(?: unit)?|(?:the )?(?:source|input)(?: unit)? is @)",shape,re.I):
        return bind_fields(replace(previous,source=uid),validate=True),"convention"
    if re.fullmatch(r"(?:目标|输出|结果)单位(?:是|用|改为|换成|改成) *@|"
                    r"(?:换算成|转换成|换成) *@|(?:use @ as (?:the )?(?:target|output)(?: unit)?|"
                    r"(?:the )?(?:target|output)(?: unit)? is @|convert (?:that|it) to @)",shape,re.I):
        return bind_fields(replace(previous,target=uid),validate=True),"target"
    return None


# The amount to reuse must come from the active verified request. A
# physical quantity (volume, time, ...) can be rendered in another unit.
# Only a numeric reference may reinterpret the input convention or role.
_QUANTITY = {
    "length": r"length|distance|长度|距离|路程|里程",
    "mass": r"mass|weight|质量|重量",
    "volume": r"volume|capacity|体积|容量|容积",
    "duration": r"time|duration|时间|时长|用时",
    "speed": r"speed|速度|车速",
    "energy": r"energy|能量|电量|耗电量",
    "pressure": r"pressure|压力|气压",
    "temperature": r"temperature|温度",
}
_NUMERIC = r"(?:input )?(?:number|numeric value|value|amount)|输入值|数值|数字|输入数值"
_EN_ECHO = r"(?:this|that|the) (?:(?:same|current|latest) )?{property}"
_ZH_ECHO = r"(?:那|那么|再|请)?(?:就|把|将)?(?:这次的?|这个|那个|刚才的?|当前的?|上面的?|相同的?|同一个|同一|该){property}"
_PROPERTY_GOAL = (
    r"(?:(?:now|please|instead),? )?(?:(?:could|can|would) you )?"
    r"(?:express|report|show|write|give|put|state|convert|tell)(?: me)? "+_EN_ECHO+
    r" (?:in|as|to|into) @(?: instead| now| this time| please| too)?",
    r"(?:and )?how (?:many|much) @ (?:is|was|would) "+_EN_ECHO+r"(?: be)?(?: instead| now| this time)?",
    r"(?:and )?what(?:['’]s| is| was| would) "+_EN_ECHO+r"(?: be)? in @(?: instead| this time| now)?",
    _ZH_ECHO+r"(?:再|改用|改为|改成)?(?:换算成|改算成|换成|转为|用|按|写成|折合成|改成|改用) *@"
             r"(?:算|表示|写|计|来表示)?(?:是多少|是多少呢|多少|有多少|怎么写|呢|吗)?",
)
_ECHO_GOALS = {
    k:re.compile("|".join(_PROPERTY_GOAL).replace("{property}","(?:"+word+"|"+_NUMERIC+")"),re.I)
    for k,word in _QUANTITY.items()
}
_ROLE_EDIT = re.compile(
    r"(?:(?:now|instead),? )?(?:use|read|take|treat|interpret|reinterpret) "
    r"(?:that|the|this) (?:same |current |latest )?(?:number|value|input|amount) as "
    r"(?:an? )?(?:temperature )?(reading|point|difference|interval|change)(?: instead| this time)?",re.I)
_CONVENTION_EDIT = re.compile(
    r"(?:那|这次)?(?:用|沿用|保持|保留)?(?:同样的|相同的|刚才的|原来的|同一个|这个)(?:数字|数值|输入值)"
    r"(?:不变)?[，,] *(?:改用|改成|改为|按|改按|当作|算作|视为|理解为) *@(?:来算|计算|呢|制)?|"
    r"(?:same (?:number|value)|keep (?:the|that) (?:same )?(?:number|value)(?: unchanged)?),? "
    r"(?:(?:but|and) )?(?:use|assume|switch to|treat it as) @(?: instead| this time)?",re.I)
_REFERENCE = re.compile(
    r"(?:(?:please )?(?:keep(?:ing)?|retain|reuse|use) (?:that|this|the|my) (?:same |current )?"
    r"(?P<en>[a-z]+(?: [a-z]+)?)(?: unchanged| the same)?|"
    r"(?:same|with the same|for the same) (?P<same>[a-z]+(?: [a-z]+)?)|"
    r"(?:那么?|请)?(?:保持|保留|沿用|仍用|还是用|就用|还是)(?:这个|这次的?|刚才的?|当前的?|上面的?|相同的?|同一个|同一)?"
    r"(?P<zh>[\u4e00-\u9fff]{2,5}?)(?:不变|照旧)?|"
    r"(?P<fixed>[\u4e00-\u9fff]{2,5}?)(?:保持不变|不变|照旧))",re.I)
_KEPT_LITERAL = re.compile(
    r"(?:那|这次)?(?:仍|还|继续)(?:按|用) *# *@(?:来算|算|计算)|"
    r"(?:(?:keep|retain|use|keeping|for|with) (?:(?:the |that |this )?same |that |this )?# @(?: unchanged)?|"
    r"(?:请|那)?(?:保持|保留|沿用|仍用|还是|同样的|就用刚才的) *# *@(?:不变|照旧)?)",re.I)
_REUSE_SEPARATOR = re.compile(r"\s*[,，;；]\s*(?:(?:but|and|then) )?| (?:but|and|then) ",re.I)
_QUESTION_END = re.compile(r"(?:是|有|等于|相当于|该填|该写)?多少(?:呢|呀|啊)?$")
_DESTINATION = re.compile(
    r"(?:请)?(?:目标|输出)单位(?:改成|改为|设为) *@|"
    r"how (?:many|much) @(?: (?:is|are|would) (?:that|this|it)(?: be)?)?|"
    r"(?:please )?(?:(?:convert|express|show|display|give|report|write|put|return) "
    r"(?:(?:it|that|this|the result|the answer|that amount|the value) )?(?:in|as|to|into)|"
    r"(?:change|set|switch) (?:the )?(?:output|target)(?: unit)? to) @(?: instead| this time)?|"
    r"(?:请|再|那就)?(?:把)?(?:目标单位|输出单位|结果|输出)?(?:改成|改为|改用|改)?"
    r"(?:换算为|换算成|改算成|换成|转成|转为|用|以|写成|表示为) *@(?:为单位)?(?:表示(?:结果)?|显示|输出|作答|回答|写|呢)?",re.I)
_SOURCE_CONVENTION = re.compile(
    r"(?:use|take|treat) @ as (?:the |my )?(?:source|input)(?: unit)?(?: instead)?|"
    r"(?:change|set|switch) (?:the )?(?:source|input)(?: unit)? to @|"
    r"(?:把|将)?(?:来源|源|输入|原)(?:单位)?(?:改用|改成|改为|换成|换为|设为|按) *@(?:来算|计算)?",re.I)
_REINTERPRET = re.compile(
    r"(?:reinterpret|treat|interpret|take|use) (?:that|this|the) (?:latest |current |same )?"
    r"(?:input )?(?:number|numeric value|value) as @",re.I)
_TEMP_LABEL = r"温度读数|温度点|读数|温度差|温差|温升"
_TEMP_REFERENCE = re.compile(
    rf"(?:把|将)(?:这个|刚才的?|同一个|该|上述|当前的?)?(?:数值|输入值|数字)"
    rf"(?:视为|当作|按|改为|改成|看作|理解为) *(?P<source>@)? *(?P<label>{_TEMP_LABEL})"
    rf"(?:[，,] *(?:再|仍然|还是)?(?:换算成|换算为|转成|换成|用) *@ *(?P<output>{_TEMP_LABEL})?(?:表示)?)?")
_TEMP_REUSE = re.compile(
    rf"(?:把|将)?(?:它|这个数值|这个数)?(?:按|改按|作为|当作|视为|改为|改作) *(?:@ *)?(?P<label>{_TEMP_LABEL})(?:计算|换算|来算)?|"
    r"(?:treat|interpret|take|use) (?:it|this|that|the input) as (?:an? )?"
    r"(?:temperature )?(?P<en>reading|point|difference|interval)(?: instead| this time)?",re.I)


def _temperature_role(label):
    return "point" if label.lower() in ("reading","point","温度读数","读数","温度点") else "interval"


_REPEAT_NUMBER = re.compile(
    r"(?:数字|数值|输入值)(?:仍是|仍为|还是|保持为|保持在|保持) *#|"
    r"(?:保持|保留|沿用) *# *(?:这个|该)?(?:数字|数值|输入值)|"
    r"keep (?:the |that )?(?:amount|value|number) (?:at )?#",re.I)
_OUTPUT_ROLE = re.compile(
    rf"(?:等于|相当于|对应|换算成|换成|转为) *(?:多少)? *@ *(?P<label>{_TEMP_LABEL})")
_EN_ROLE = r"(?:a |the )?temperature (reading|point|difference|interval|change) of # @"
_ROLE_QUESTIONS = (
    (0, re.compile(r"instead,? (?:please )?(?:convert|express|show) "+_EN_ROLE+r" (?:in|as|to) @", re.I)),
    (1, re.compile(r"instead,? how (?:many|much) @ (?:are|is) (?:there )?in "+_EN_ROLE, re.I)),
)
_FAMILY_QUESTION = re.compile(
    r"(?:what if|suppose) (?:those|these|the) # @ (?:are|were|mean) @ instead", re.I)
_EXPLICIT_REVERSE = re.compile(
    r"^(?:(?:now |please )?(?:reverse (?:the )?(?:direction|conversion)|go(?:ing)? the other way|"
    r"in reverse|the other way (?:around|round))|(?:现在|再|那)?(?:反过来|反向|倒过来)(?:算|换算)?)"
    r"\s*[,，:：.。;；]\s*", re.I)


def _restated_number(previous, shape, units):
    """Reinterpreting a number may restate, but cannot replace, the goal."""
    clauses = _REUSE_SEPARATOR.split(shape,maxsplit=1)
    repeated = len(clauses)==2 and _REPEAT_NUMBER.fullmatch(clauses[0])
    kind = previous.kind
    source,target = (kind,previous.source),(kind,previous.target)
    if (repeated and len(units)==2 and units[0]==source and units[1][0]==kind
            and units[1][1]!=previous.source and any(previous.source in f and units[1][1] in f for f in FAMILIES)
            and re.fullmatch(r"(?:把|将) *@ *(?:改为|换成|换作|改成) *@(?:再算|重算|重新计算)?",clauses[1])):
        return replace(previous,source=units[1][1]),"convention"
    if repeated and len(units)==2 and units[0][0]==kind and units[1]==target:
        pair = _REUSE_SEPARATOR.split(clauses[1])
        uid = units[0][1]
        if (len(pair)==2 and re.fullmatch(r"(?:改成|改为|改用|改按|当作|算作) *@",pair[0])
                and _DESTINATION.fullmatch(pair[1]) and uid!=previous.source
                and any(previous.source in f and uid in f for f in FAMILIES)):
            return replace(previous,source=uid),"convention"
    if repeated and len(units)==1 and units[0][0]==kind:
        uid = units[0][1]
        if (uid!=previous.source and any(previous.source in f and uid in f for f in FAMILIES)
                and re.fullmatch(r"(?:use|assume|take|switch to|change the source to) @"
                                 r"(?: instead| this time| as the source)?",clauses[1],re.I)):
            return replace(previous,source=uid),"convention"
    if kind=="temperature":
        if len(clauses)==2 and units==[source] and _KEPT_LITERAL.fullmatch(clauses[0]):
            role = _TEMP_REUSE.fullmatch(clauses[1])
            if role and role["en"] and _temperature_role(role["en"])!=previous.role:
                return replace(previous,role=_temperature_role(role["en"])),"role"
            cue = re.fullmatch(rf"(?:改为|改成|改按|改作|当作|按)(?:表示|计算|按)?(?P<role>{_TEMP_LABEL})(?:来算|换算|呢)?",
                               clauses[1])
            if cue and _temperature_role(cue["role"])!=previous.role:
                return replace(previous,role=_temperature_role(cue["role"])),"role"
        for index, pattern in _ROLE_QUESTIONS:
            match = pattern.fullmatch(shape)
            expected = [target,source] if index else [source,target]
            if match and units==expected:
                role = _temperature_role(match[1])
                if role!=previous.role:
                    return replace(previous,role=role),"role"
    if repeated and kind=="temperature" and units==[source,target]:
        pair = _REUSE_SEPARATOR.split(clauses[1])
        if len(pair)==2:
            reference = re.fullmatch(r"(.+) in @",pair[0],re.I)
            output = re.fullmatch(r"what(?:['’]s| is) (?:that|the) (?:temperature )?"
                                  r"(difference|change|interval|reading|point) in @",pair[1],re.I)
            cue = reference and _TEMP_REUSE.fullmatch(reference[1])
            if cue and cue["en"] and output:
                role = _temperature_role(cue["en"].lower())
                if role!=previous.role and role==_temperature_role(output[1].lower()):
                    return replace(previous,role=role),"role"
            a,b = _TEMP_REUSE.fullmatch(pair[0]),_OUTPUT_ROLE.fullmatch(pair[1])
            if a and a["label"] and b:
                role = _temperature_role(a["label"])
                if role!=previous.role and role==_temperature_role(b["label"]):
                    return replace(previous,role=role),"role"
    # The family word is the object of the reinterpretation. Only an
    # explicit member of that same family can supply the new convention.
    if len(units) in (2,3) and units[0][0] is None and units[1][0]==kind:
        family = tuple("cx:"+uid for uid in units[0][2])
        if (family not in FAMILIES or previous.source not in family or units[1][1] not in family
                or units[1][1]==previous.source):
            return None
        if len(units)==2 and _FAMILY_QUESTION.fullmatch(shape):
            return replace(previous,source=units[1][1]),"convention"
        if not repeated or len(units)!=3 or units[2]!=target:
            return None
        pair = re.split(r"[.,] +",clauses[1])
        if (len(pair)==2
                and re.fullmatch(r"(?:interpret|reinterpret|take|treat) @ as @",pair[0],re.I)
                and _DESTINATION.fullmatch(pair[1])):
            return replace(previous,source=units[1][1]),"convention"
    return None


def _preserved_edit(previous, shape, units, values):
    """Verify a single named edit. A repeated input must equal the active one."""
    kind, source, target = previous.kind, previous.source, previous.target
    if values==[previous.value]:
        restated = _restated_number(previous,shape,units)
        if restated:
            return restated
    if any(u[0]!=kind or not u[1] for u in units):
        return None
    if not values and not units and kind=="temperature":
        prompt = _ROLE_EDIT.fullmatch(shape)
        if prompt and _temperature_role(prompt[1])!=previous.role:
            return replace(previous,role=_temperature_role(prompt[1])),"role"
    if not values and len(units)==1:
        uid = units[0][1]
        if (uid!=source and _CONVENTION_EDIT.fullmatch(shape)
                and any(source in family and uid in family for family in FAMILIES)):
            return replace(previous,source=uid),"convention"
        if (uid not in (source,target) and kind in _ECHO_GOALS and
                _ECHO_GOALS[kind].fullmatch(shape)):
            return replace(previous,target=uid),"target"
    # The question ending adds no evidence. Only strip it from a unit
    # request, before matching the entire remaining command.
    if "@" in shape:
        shape = _QUESTION_END.sub("",shape)
    if (not values and len(units)==1 and units[0][1] not in (source,target)
            and _DESTINATION.fullmatch(shape) and not re.fullmatch(r"(?:用|以) *@",shape)):
        return replace(previous,target=units[0][1]),"target"
    if kind=="temperature" and not values:
        temp = _TEMP_REFERENCE.fullmatch(shape)
        if temp:
            role = _temperature_role(temp["label"])
            expected = [(kind,source)] if temp["source"] else []
            if shape.count("@")>len(expected):
                expected.append((kind,target))
            if (units==expected and role!=previous.role
                    and (not temp["output"] or _temperature_role(temp["output"])==role)):
                return replace(previous,role=role), "role"
            return None
    clauses = _REUSE_SEPARATOR.split(shape)
    if not values and len(clauses)<=2 and _REINTERPRET.fullmatch(clauses[0]):
        if len(clauses)==2:
            if (len(units)!=2 or units[1]!=(kind,target) or
                    not _DESTINATION.fullmatch(clauses[1])):
                return None
        elif len(units)!=1:
            return None
        uid = units[0][1]
        if uid!=source and any(source in f and uid in f for f in FAMILIES):
            return replace(previous,source=uid), "convention"
        return None
    if len(clauses)!=2:
        return None
    if values:
        if (values!=[previous.value] or units[:1]!=[(kind,source)] or
                not _KEPT_LITERAL.fullmatch(clauses[0])):
            return None
        units = units[1:]
        # Preserving a physical input disallows reinterpreting its scale or role.
        numeric = False
    else:
        keep = _REFERENCE.fullmatch(clauses[0])
        if not keep:
            return None
        item = next(s for s in keep.groups() if s)
        # 原长度 can name the measured property. 原来的数值 is a
        # number, not a physical quantity, for a temperature role change.
        item = re.sub(r"^原(?:来的?)?(?=长度|重量|时长|数值|数字)", "", item)
        numeric = re.fullmatch(_NUMERIC,item,re.I)
        if not numeric and not re.fullmatch(_QUANTITY.get(kind,"(?!)"),item,re.I):
            return None
    edit = _MODIFIER.sub("",clauses[1])
    if kind=="temperature" and numeric and len(units)==2:
        # The stated output confirms the current direction. Both roles
        # must independently describe the same change.
        pair = re.fullmatch(rf"(.+?) *(?:换算成|换算为|换成|转为|转成) *@ *(?P<label>{_TEMP_LABEL})",edit)
        temp = pair and _TEMP_REUSE.fullmatch(pair[1])
        if temp and units==[(kind,source),(kind,target)] and temp["label"]:
            role = _temperature_role(temp["label"])
            if role!=previous.role and role==_temperature_role(pair["label"]):
                return replace(previous,role=role), "role"
        return None
    if len(units)==1:
        uid = units[0][1]
        if _SOURCE_CONVENTION.fullmatch(edit):
            if numeric and uid!=source and any(uid in f and source in f for f in FAMILIES):
                return replace(previous,source=uid), "convention"
            return None
        if uid not in (source,target) and (_DESTINATION.fullmatch(edit) or target_clause(edit)):
            return replace(previous,target=uid), "target"
    if kind=="temperature" and numeric and units in ([],[(kind,source)]):
        temp = _TEMP_REUSE.fullmatch(edit)
        if temp:
            role = _temperature_role(temp["label"] or temp["en"])
            if role!=previous.role:
                return replace(previous,role=role), "role"
    return None


_CLASSIFIED = re.compile(
    r"^(?:这|那|一)?(?P<class>根|条|段|卷|块|张)(?P<name>[\u4e00-\u9fff]{1,6}?)"
    r"(?:的)?(?P<axis>长度|宽度|厚度|高度|长|宽|厚|高)(?:是|为)? *# *@")
_OTHER = re.compile(
    r"(?:那)?(?:如果|要是|若|假如)(?:另|另外)一?(根|条|段|卷|块|张)(长度|宽度|厚度|高度|长|宽|厚|高)"
    r"(?:为|是)? *# *@(?:呢|吗)?")
_THIS = re.compile(r"(?:还是|仍用|沿用)?(?:这|那)(根|条|段|卷|块|张) *# *@ *的([\u4e00-\u9fff]{1,6})")


def _classified_length(previous, text, shape, units, values, origin, last):
    """A classifier can refer back only to a measured noun with the same axis."""
    fresh = _OTHER.fullmatch(shape)
    if fresh:
        if not text.strip().endswith(("?","？","呢")) or units!=[("length",previous.source)]:
            return None
    elif (values!=[previous.value] or len(units)!=2 or units[0]!=("length",previous.source)
          or units[1][0]!="length" or units[1][1] in (previous.source,previous.target)):
        return None
    base = _CLASSIFIED.match(_parts(origin)[0])
    if not base:
        return None
    prior = _OTHER.fullmatch(_parts(last)[0])
    if last!=origin and not prior:
        return None
    expected = base["class"],base["axis"].removesuffix("度")
    if prior and (prior[1],prior[2].removesuffix("度"))!=expected:
        return None
    if fresh:
        if len(values)==1 and (fresh[1],fresh[2].removesuffix("度"))==expected:
            return replace(previous,value=values[0]),"value"
        return None
    clauses = _REUSE_SEPARATOR.split(shape)
    if len(clauses)==2:
        reference = _THIS.fullmatch(clauses[0])
        if (reference and reference.groups()==(base["class"],base["name"])
                and _DESTINATION.fullmatch(_QUESTION_END.sub("",clauses[1]))):
            return replace(previous,target=units[1][1]),"target"
    return None


_VALUE_FIELD = edit_pattern("value", "# @")
_TARGET_FIELD = edit_pattern("target", "@")
_CORRECTED_TARGET = {
    kind: re.compile(
        rf"(?:(?:please )?(?:give|show|express|report|write|convert) (?:the )?(?:corrected|updated|revised) "
        rf"(?:{names}|value|measurement|amount) (?:in|as|to) @|"
        rf"(?:请)?(?:用|改用) *@ *表示(?:更正|修正|修改)后的(?:{names}|数值|输入值)|"
        rf"(?:保留|沿用)(?:更正|修正|修改)后的(?:{names}|数值|输入值)[，,] *(?:改用|用|换算成|换成) *@(?:表示)?)", re.I)
    for kind, names in _QUANTITY.items() if kind != "temperature"
}


def _explicit_edit(previous, shape, units, values, value_edited):
    """Only one field may change. Repeated units describe the input or an explicit new target."""
    source = (previous.kind, previous.source)
    if units == [source] and len(values) == 1 and _VALUE_FIELD.fullmatch(shape):
        return replace(previous, value=values[0]), "value"
    if not values and len(units) == 1 and units[0][0] == previous.kind:
        result_noun = re.fullmatch(
            r"(?:please )?(?:give|report|express|show) (?:that|this) ([a-z]+) in @(?: instead)?",
            shape, re.I)
        if (result_noun and previous.kind != "temperature"
                and re.fullmatch(_QUANTITY.get(previous.kind, "(?!)"), result_noun[1], re.I)):
            return replace(previous, target=units[0][1]), "target"
        corrected = _CORRECTED_TARGET.get(previous.kind)
        if (_TARGET_FIELD.fullmatch(shape)
                or (value_edited and corrected and corrected.fullmatch(shape))):
            return replace(previous, target=units[0][1]), "target"
        same_reading = re.fullmatch(
            r"(?:give|show|express|report) (?:the )?same (reading|measurement|value) in @(?: instead)?",
            shape, re.I)
        # A temperature difference must not silently become a reading.
        names = _FIELD_NAMES.get(previous.kind)
        named = (names and previous.kind != "temperature" and re.fullmatch(
            rf"(?:再|请|改)?用 *@ *(?:表示|记录|填写)(?:这个|该|这项|刚才的)(?:{names})", shape))
        if (named or (same_reading and not
                (same_reading[1].lower() == "reading" and previous.role == "interval"))):
            return replace(previous, target=units[0][1]), "target"
    # 'Use X instead of Y' orders the two definitions new, old. Require
    # the old unit verbatim and the same convention family in Fields.permits.
    if (not values and len(units) == 2 and units[1] == source and units[0][0] == previous.kind
            and units[0] != source and re.fullmatch(
                rf"use @ instead of @[.,;] keep (?:the )?(?:number|value|amount) and (?:the )?{_OUTPUT}",
                shape, re.I)):
        return replace(previous, source=units[0][1]), "convention"
    if previous.kind == "duration":
        if (not values and len(units) == 1 and units[0][0] == previous.kind
                and re.fullmatch(r"(?:改用|换成|改成|改为|换算成) *@[，,] *(?:别动|别改|保留|保持)"
                                 r"(?:原来的|原始的|之前的)?(?:时长|时间|持续时间)", shape)):
            return replace(previous, target=units[0][1]), "target"
    # A unit followed by 数 refers to the previous input only when it
    # repeats its exact scale. Never reinterpret the last output as input.
    if (previous.kind in ("duration", "length", "mass", "volume") and units == [source]
            and len(values) == 1 and re.fullmatch(
                r"(?:原来的|原先的|之前的|输入的)?@数(?:改成|改为|更新为|更正为|应该是|应为) *#"
                r"(?:[，,] *(?:其余|其他|别的)(?:保持)?不变)?", shape)):
        return replace(previous, value=values[0]), "value"
    if (previous.kind == "pressure" and units == [source] and len(values) == 1
            and re.fullmatch(r"(?:correction[,:]|actually,) (?:the|my) (?:pressure )?"
                             r"(?:gauge|sensor|meter|display) (?:now )?(?:reads|shows|says) # @", shape, re.I)):
        return replace(previous, value=values[0]), "value"
    if not units and len(values)==1 and previous.source in _REGIONAL:
        keep = re.fullmatch(r"(?:use|try|make it) #(?: instead)?(?:, | and )(?:keep (?:the )?)?"
                            r"(same|US|imperial|UK) (?:convention|definition|system)", shape, re.I)
        if keep:
            system = keep[1].lower()
            if system == "same" or previous.source == ("cx:gal_us" if system=="us" else "cx:gal_imp"):
                return replace(previous, value=values[0]), "value"
    if previous.kind == "temperature":
        switch = re.fullmatch(r"(?:(?:原|刚才的|之前的|原来的)?(?:数值|数字)(?:保持不变|不变|保持原样)[，,] *)?"
                              r"(?:改按|改成|改为|改用|这次按|现在按|按)(温差|温度差|温度读数|读数|温度点)(?:来算|算|计算)?", shape)
        if switch and not values and not units and _temperature_role(switch[1]) != previous.role:
            return replace(previous, role=_temperature_role(switch[1])), "role"
        reading = re.fullmatch(r"(?:(?:更正|修正)(?:一下)?[，,] *(温差|温度差|温度读数|读数)(?:其实|实际|应该)?(?:是|为)|"
                               r"(?:把|将)?(温差|温度差|温度读数|读数)(?:改成|改为|更正为|更新为)) *# @", shape)
        if (reading and units == [source] and len(values) == 1
                and _temperature_role(reading[1] or reading[2]) == previous.role):
            return replace(previous, value=values[0]), "value"
    return None


_WEIGHT_READING = context_pattern(r"(?:the|my|our|this) ({weighedItem}) (?:now )?(?:weighs|weighed) # @"
                                  r"(?: including (?:(?:the|its) )?(?P<packing>packaging|wrapper|container|lid|batteries))?")
_CORRECTION_LEAD = r"(?:correction[,:]|actually,) "
_WEIGHT_SUBJECT = re.compile(r"(?:"+_CORRECTION_LEAD+r")?"+_WEIGHT_READING+r"(?= |[.,!?]|$)", re.I)
_WEIGHT_CORRECTION = re.compile(_CORRECTION_LEAD+_WEIGHT_READING, re.I)
_GAUGE = r"(?:the|my) (?:pressure )?(gauge|sensor|meter|display) "
_GAUGE_READING = re.compile(_GAUGE+r"(?:is reading|reads|shows|reading (?:is|was|should be)) # @(?=[ .,?!]|$)", re.I)
_GAUGE_FIX = re.compile(_GAUGE+r"reading (?:should be|is actually|is now) # @(?: instead)?", re.I)


_ZH_FIX = r"(?:更正|修正)(?:一下)?[，,] *"
_NAMED_MEASURE = {
    "length": context_pattern(r"({zhLinearItem})(?:的)?(?:实际)?(?:长度|长)(?:应为|应该是|是|为|有)? *# @"),
    "duration": r"(视频|音频|录音|短片|影片|动画|音乐|片段|镜头|素材)(?:的)?(?:实际)?(?:时长|长|持续)(?:应为|应该是|为|是|有)? *# @",
}
_NAMED_FIX = {kind: re.compile(_ZH_FIX + reading) for kind, reading in _NAMED_MEASURE.items()}
_NAMED_START = {kind: re.compile(r"(?:" + _ZH_FIX + r")?(?:这|那|一)?(?:根|段|条|张|块|个|部)?"
                                 + reading + r"(?=[，,。？！ ]|$)")
                for kind, reading in _NAMED_MEASURE.items()}
_KEEP_INPUT_END = re.compile(r" (?:and keep the (?:input|amount|value) unchanged|"
                             r"without changing the (?:input|amount|value))[.?!]?\s*$", re.I)


def _kept_target(previous, text):
    """Check a complete destination clause and a single positive preservation clause."""
    suffix = _KEEP_INPUT_END.search(text)
    if suffix:
        command = text[:suffix.start()]
    elif prefix := re.match(r"keep the (?:input|amount|value) unchanged(?:,? and |, )", text, re.I):
        command = text[prefix.end():]
    elif previous.kind=="pressure" and (prefix := re.match(r"keep the same reading(?:,? and |, )",text,re.I)):
        command = text[prefix.end():]
    else:
        return None
    shape, units, values = _parts(command)
    # The preserved input can be paired with an explicitly named result
    # only if it denotes the previously verified physical quantity.
    noun = re.fullmatch(r"(?:please )?(?:give|report|express|show) (?:the|that) ([a-z]+) in @",shape,re.I)
    if (not values and len(units)==1 and units[0][0]==previous.kind
            and (_DESTINATION.fullmatch(shape) or
                 (noun and re.fullmatch(_QUANTITY.get(previous.kind,"(?!)"),noun[1],re.I)))):
        return replace(previous,target=units[0][1])


def revise(previous, text, *, origin="", paired=False, last_value="", value_edited=False):
    """Only affirmative complete edit clauses may inherit an earlier checked field."""
    if not previous.work_expression:
        literal = directory_edit(text)
        if literal:
            method, uid, match = literal
            if method == "value":
                if uid != previous.source:
                    return None
                after = replace(previous, value=amount(match["amount"]))
            else:
                after = replace(previous, target=uid)
            if previous.permits(after,method):
                return bind_fields(after,validate=True), method
            return None
        kept = _kept_target(previous,text)
        if kept and previous.permits(kept,"target"):
            return bind_fields(kept, validate=True), "target"
    shape, units, values = _parts(text)
    if not shape:
        return None
    value,source,target,kind,role = previous.quantity

    def update(method, **patch):
        fields = replace(previous, **patch)
        return bind_fields(fields, validate=True), method

    notation = previous.work_expression
    # A normalized N·m product must never become a general torque alias.
    if notation:
        if (notation == ("from",) and re.search(r"那笔功|做功数值",shape) and _TARGET.fullmatch(shape)
                and len(units)==1 and units[0][0]=="energy"):
            return update("target", target=units[0][1])
        return None
    if re.search(r"那笔功|做功数值", shape):
        return None
    if paired:
        # A fully stated reciprocal conversion can also start with a new
        # observation. Require the standalone parser to verify both ends.
        if (len(values)==1 and len(units)==2 and
                set(u[1] for u in units)=={source,target} and source!=target):
            body = _EXPLICIT_REVERSE.sub("", text.strip(), count=1)
            if kind=="energy" and units==[(kind,target),(kind,source)]:
                # Separate consumption by a named appliance. Keep 另外
                # blocked for a second amount or an additional operation.
                body = re.sub(r"^(灯具|灯光|照明|设备|加热器|电器|音响|音箱|空调|冰箱|电机)"
                              r"另外(?=用了|消耗了|耗电|用电)",r"\1",body,count=1)
            parsed = _inspect_request(body,paired=True)
            if parsed.status=="READY" and not parsed.work_expression and (
                    parsed.quantity==(values[0],target,source,kind,role)):
                return update("reverse",value=values[0],source=target,target=source)
        retained = _preserved_edit(previous,shape,units,values)
        if not retained and kind=="length" and values and origin and last_value:
            retained = _classified_length(previous,text,shape,units,values,origin,last_value)
        if retained:
            fields, method = retained
            if previous.permits(fields,method):
                return bind_fields(fields,validate=True), method
            return None
    if kind in _NAMED_FIX and (fix := _NAMED_FIX[kind].fullmatch(shape)):
        last, prior_units, prior_values = _parts(last_value)
        subject = _NAMED_START[kind].match(last)
        if (subject and subject[1]==fix[1] and units==[(kind,source)]
                and prior_units[:1]==units and prior_values==[value] and len(values)==1):
            return update("value",value=values[0])
        return None
    # Require the same weighed object and scale in the last verified amount.
    # An object named only in a packaging clause cannot become the subject.
    if kind=="mass" and len(values)==1 and units==[(kind,source)] and last_value:
        correction = _WEIGHT_CORRECTION.fullmatch(shape)
        if correction:
            prior, prior_units, prior_values = _parts(last_value)
            subject = _WEIGHT_SUBJECT.match(prior or "")
            if (subject and subject[1].lower()==correction[1].lower()
                    and (not correction["packing"] or
                         (subject["packing"] or "").lower()==correction["packing"].lower())
                    and prior_units[:1]==units and prior_values==[value]):
                return update("value", value=values[0])
            return None
    if kind=="pressure" and (fix := _GAUGE_FIX.fullmatch(shape)):
        prior, prior_units, prior_values = _parts(last_value)
        device = _GAUGE_READING.match(prior)
        if (device and device[1].lower()==fix[1].lower() and units==[(kind,source)]
                and prior_units[:1]==units and prior_values==[value] and len(values)==1):
            return update("value",value=values[0])
        return None
    # Keep the same verified input only for an explicit edit of its kind.
    if paired and len(values)==1 and units==[(kind,source)]:
        if (kind=="volume" and re.fullmatch(r"(?:水量|体积|容量|容积)(?:重新测过|已复测|重新量过)[，,] *(?:修正|更正)为 *# @", shape)
                or kind=="speed" and re.fullmatch(r"(?:修正|更正)(?:车速|风速|速度)为 *# @[，,] *(?:目标|输出)单位不变", shape)):
            return update("value",value=values[0])
    if paired and last_value and not values and len(units)==1 and units[0][0]==kind:
        device = re.fullmatch(r"use @ for the same (dial|gauge|meter|sensor) reading(?: instead)?",shape,re.I)
        if device and re.search(r"\b"+device[1]+r"\b",last_value,re.I):
            return update("target",target=units[0][1])
    explicit = _explicit_edit(previous, shape, units, values, value_edited)
    if explicit and previous.permits(*explicit):
        fields, method = explicit
        return bind_fields(fields, validate=True), method
    if (paired and last_value and not values and len(units)==1 and units[0][0]==kind
            and named_target(shape,kind,_parts(last_value)[0])):
        return update("target",target=units[0][1])
    if paired and units==[(kind,source)] and len(values)==1 and kind!="temperature":
        if (kind=="speed" and re.fullmatch(r"(?:and |now )?(?:what about )?at # @",shape,re.I)
                or re.fullmatch(r"(?:please )?(?:try|use|take) # @ (?:for|on) (?:the )?"
                                r"(?:next|new|second) (?:reading|entry|sample|item|record)",shape,re.I)):
            return update("value",value=values[0])
    clauses = re.split(r"[，,；;。.] *", shape)
    if paired and len(clauses)==3 and _PREVIOUS_UNIT.fullmatch(clauses[0]):
        corrected = _CORRECT_FIELD.fullmatch(clauses[1])
        if (not corrected or not _NEW_VALUE.fullmatch(clauses[2]) or units != [(kind,source)]
                or corrected[1] not in re.split("[0-9]",origin,maxsplit=1)[0]
                or not re.fullmatch(_FIELD_NAMES.get(kind,""), corrected[2])):
            return None
        return update("value", value=values[0])
    if paired and kind=="temperature" and role=="interval" and units==[(kind,source)] and re.fullmatch(
            r"(?:and |what about |how about )(?:for )?(?:a |an )?(?:temperature )?"
            r"(?:rise|drop|increase|decrease|change|interval|difference) of # @",shape,re.I):
        return update("value", value=values[0])
    if len(clauses) == 3 and _SYSTEM.fullmatch(clauses[0]) and _STILL.fullmatch(clauses[1]):
        # An ambiguous family name may only repeat an explicit convention.
        if (not _DIRECTION.fullmatch(clauses[2]) or values != [value] or len(units) != 3
                or units[0][0] != kind or units[2] != (kind,target)
                or not _matches(units[1],units[0][1],kind)
                or not any(source in family and units[0][1] in family for family in FAMILIES)):
            return None
        return update("convention", source=units[0][1])
    if len(clauses) == 2 and kind == "temperature":
        definition, question = _NEW_ROLE.fullmatch(clauses[0]), _ASK_ROLE.fullmatch(clauses[1])
        if definition and question:
            point = definition[1].endswith("读数")
            if (point != question[1].endswith("读数") or values != [value]
                    or units != [(kind,source),(kind,target)]):
                return None
            return update("role", role="point" if point else "interval")
    if kind != "temperature" and len(clauses) in (2,3) and _DIRECTION.fullmatch(clauses[-1]):
        if len(clauses) == 3 and _UNIT_CHANGE.fullmatch(clauses[0]):
            if (units == [(kind,target),(kind,target),(kind,source)]
                    and re.fullmatch(r"(?:也就是|即|也即|也就是说) *# @", clauses[1])):
                return update("reverse", value=values[0], source=target, target=source)
            return None
        if (len(clauses) == 2 and _NEW_MEASURE.fullmatch(clauses[0])
                and units == [(kind,target),(kind,source)]):
            return update("reverse", value=values[0], source=target, target=source)
    swap = _STATED_PAIR.sub("", shape)
    if _REVERSE_SAME.fullmatch(swap):
        if values and values != [value]:
            return None
        if swap != shape and units != [(kind,target), (kind,source)]:
            return None
        return update("reverse", source=target, target=source)
    keep_source = _STATED_SOURCE.match(shape)
    if keep_source:
        if (values != [value] or len(units) != 2 or units[0] != (kind,source)
                or units[1][0] != kind or not _field_edit(shape[keep_source.end():], "target")):
            return None
        return update("target", target=units[1][1])
    # Order-independent assertions of a preserved amount and destination.
    parts = re.split(r"[，,；;] *", shape)
    if len(parts) in (2,3) and _USE_SYSTEM.fullmatch(parts[0]) and any(
            _PRESERVED_NUMBER.fullmatch(part) for part in parts[1:]):
        if (values != [value] or units[0][0] != kind
                or not any(source in family and units[0][1] in family for family in FAMILIES)):
            return None
        if len(parts) == 3 and (not any(_KEEP_TARGET.fullmatch(part) for part in parts[1:])
                               or units[1] != (kind,target)):
            return None
        return update("convention", source=units[0][1])
    if _SAME_UNIT.fullmatch(shape):
        return update("identity", target=source)
    if _SWITCH_SYSTEM.fullmatch(shape):
        if ((values and values != [value]) or units[0][0] != kind
                or (len(units) == 2 and units[1] != (kind, target))
                or not any(source in family and units[0][1] in family for family in FAMILIES)):
            return None
        return update("convention", source=units[0][1])
    # Consume an explicit target assertion only after checking it against the
    # verified pair. No other unit in the body can serve as that evidence.
    body = _CORRECTION.sub("", shape)
    kept = _KEEP_DEST.search(body)
    if kept:
        if units[-1] != (kind, target):
            return None
        body = body[:kept.start()]
    stated = units[:-1] if kept else units
    if kind == "temperature":
        definition = re.fullmatch(
            r"(?:把|将)?(?:刚才的|前面的|这个|这次的)? *# @ *(?:当作|看作|理解为|作为|视为)"
            r"(温差|温度差|温度读数|读数)(?:[，,] *(?:换成|转成|换算成|换算为) *@ *(?:是多少|多少)?)?",shape)
        if definition:
            if values!=[value] or units not in ([(kind,source)],[(kind,source),(kind,target)]):
                return None
            return update("role",role="point" if definition[1].endswith("读数") else "interval")
        role_edit = _AS_ROLE.fullmatch(body) if not kept else None
        if role_edit:
            point_terms = ("point", "reading")
            point = role_edit["role"].lower() in point_terms
            output = role_edit["output"]
            expected = ([(kind,source)] if "# @" in body else []) + ([(kind,target)] if output else [])
            if ((values and values != [value]) or units != expected
                    or (output and point != (output.lower() in point_terms))):
                return None
            return update("role", role="point" if point else "interval")
        roles = _ROLE_CHANGE.fullmatch(body)
        if roles:
            point = roles[1].endswith("读数")
            if (point == roles[2].endswith("读数") or (values and values != [value])
                    or (kept and kept[1] and point != (kept[1] == "的读数"))):
                return None
            return update("role", role="point" if point else "interval")
        if not kept and role == "interval" and _DELTA_EDIT.fullmatch(body):
            if not stated or stated == [(kind, source)]:
                return update("value", value=values[0])
            return None
    if kept or body != shape:
        if kept and kept[1]:
            return None
        if (re.fullmatch(r"(?:实际|正确的|应该)(?:数值)?(?:是|为) *#(?: @)?", body)
                or (body != shape and re.fullmatch(r"(?:是|为) *#(?: @)?", body))):
            if not stated or stated == [(kind, source)]:
                return update("value", value=values[0])
            return None
        if kept:
            return None
    # A complete instruction to replace one field may omit its new literal.
    # Erase that field. Never guess it from a candidate or reuse its old value.
    missing = _MISSING_EDIT.fullmatch(shape)
    if missing:
        if (missing["zh"] or missing["en"]).lower().endswith(("单位", "unit")):
            return update("clear_target", target=None)
        return update("clear_value", value=None)
    if kind=="temperature":
        if role=="interval" and len(values)==1 and not units and re.fullmatch(
                r"(?:保持|保留)(?:温差|温度差)(?:的意思|不变)?[，,] *(?:把|将)?(?:数值|数字)(?:改成|改为|换成) *#", shape):
            return update("value", value=values[0])
        correction = re.fullmatch(
            r"(?:i meant|correction[:,]) (?:a |an )?(?:(?:temperature|thermometer|sensor) (?=reading)|temperature )?"
            r"(reading|difference|interval), same value|"
            r"(?:更正[，,]|我指的是)(温差|温度读数)[，,] *(?:原)?数值不变", shape, re.I)
        if correction:
            cue = (correction[1] or correction[2]).lower()
            return update("role", role="point" if cue in ("reading","温度读数") else "interval")
    if any(k != kind and p.search(shape) for k,p in _DECLARED.items() if k != "temperature"):
        return None
    if re.search(r"延迟|时间", shape) and kind != "duration":
        return None
    # Reuse the request vocabulary for explicit follow-ups. Neither the
    # new amount nor the new target can override a claimed quantity kind.
    edit_body = qualifiers(shape, kind)
    if (paired and origin and kind != "temperature" and units == [(kind,source)]
            and len(values) == 1 and shape.endswith("# @")
            and same_observation(origin, shape[:-3].strip(), kind)):
        return update("value", value=values[0])
    if kind == "temperature" and any(r != role and word.search(shape) for r, word in _ROLE_WORDS.items()):
        return None
    if len(values) == 1 and any(pattern.fullmatch(edit_body) for name, pattern in _QUANTITY_EDIT.items()
                                if name in (kind,"neutral")):
        if units and (len(units)!=1 or not _matches(units[0],source,kind)):
            return None
        return update("value", value=values[0])
    if not values and len(units) == 1 and field_request(edit_body, kind) and not re.match(
            r"how (?:many|much) ", edit_body, re.I):
        if units[0][0] != kind:
            return None
        return update("target", target=units[0][1])
    if re.fullmatch(r"(?:保持|沿用)?(?:同样的|同一|原来的)(?:制式|定义)[，,] *(?:改成|改为|换成|用) *# @", shape):
        # An ambiguous family is safe only after a specific member was verified.
        if len(units) != 1 or units[0][0] is not None or not _matches(units[0], source, kind):
            return None
        return update("value", value=values[0])
    # Restrict the suffix to complete value edits. All unit, kind, role
    # and provenance checks below still apply to the original message.
    preserve = _PRESERVE.match(shape)
    if preserve:
        if preserve["convention"]:
            if source not in _REGIONAL and target not in _REGIONAL:
                return None
        elif kind != "temperature" or role != preserve.lastgroup:
            return None
        edit = _REVISE.fullmatch(_MODIFIER.sub("", shape[preserve.end():]))
    else:
        edit = _field_edit(shape, "value") or _field_edit(edit_body, "value")
    if len(values) == 1 and edit:
        if units and (len(units)!=1 or not _matches(units[0],source,kind)):
            return None
        if ("读数" in shape or "reading" in shape.lower()) and kind=="temperature" and role!="point":
            return None
        if "温度计" in shape and kind!="temperature":
            return None
        return update("value", value=values[0])
    elif re.fullmatch(r"what if (?:that|the) (rise|drop|change|reading) (?:had been|was|were) (?:just )?# degrees on the @ scale", shape, re.I):
        if (kind!="temperature" or units[0]!=(kind,source)
                or ("reading" in shape.lower()) != (role=="point")):
            return None
        return update("value", value=values[0])
    elif len(units)==2 and re.fullmatch(
            r"keep (?:the )?(?:input|source) in @ and (?:give|express|report|show) (?:the )?(?:answer|result|output) in @",
            shape, re.I):
        if units[0] != (kind,source) or units[1][0] != kind or not units[1][1]:
            return None
        return update("target", target=units[1][1])
    elif not values and len(units)==1 and _field_edit(shape, "target"):
        if re.search(r"(?:仍旧|仍然|仍|继续)(?:用|以)", shape) and units[0] != (kind,source):
            return None
        if units[0][0] is None and "keeping the input unit" not in shape.lower():
            options = tuple("cx:"+uid for uid in units[0][2])
            if options and all(KINDS.get(uid)==kind for uid in options):
                return update("target", target=None, choices=options)
            return None
        if units[0][0]!=kind:
            return None
        target = units[0][1]
        if "keeping the input unit" in shape.lower() and source!=target:
            return None
        return update("target", target=target)
    elif re.fullmatch(r"(?:the (?:size|amount|value) was right, but )?(?:the (?:receiving )?form wants|use|i need) @ instead of @",shape,re.I):
        if units[1] != (kind,target) or units[0][0]!=kind:
            return None
        return update("target", target=units[0][1])
    elif re.fullmatch(r"(?:宽度|长度|重量|数值|体积)还是上面的原始数值[，,]输入和输出都保留@[，,]也请走验证",shape):
        if units[0] != (kind,source):
            return None
        return update("target", target=source)
    elif re.fullmatch(r"(?:(?:(?:can|could|would) you )?(?:please )?reverse (?:that|the|this) (?:same )?(?:conversion|direction) (?:for|with) (?:a (?:separate|new) [a-z]+ of )?# @(?:,? please)?|"
                      r"(?:now )?go (?:the )?other way (?:for|with) # @|"
                      r"(?:现在|请|再)?(?:反过来|反向|换个方向)[，, ]*(?:用|换算|换算一下)?[，, ]*# @(?:呢)?|"
                      r"(?:now |please )?(?:reverse|swap) (?:the |that )?(?:units|direction|conversion)[,:] (?:use |with )?# @)",shape,re.I):
        if units[0] != (kind,target):
            return None
        return update("reverse", value=values[0], source=target, target=source)
    elif re.fullmatch(r"(?:更正(?:一下)?[，,]?(?:原来|实际)?是@[。.]数值没变[，,]还是换成@|"
                      r"correction[,:] (?:use|it was) @[.,] (?:same|unchanged) (?:amount|value) (?:in|to) @|"
                      r"(?:the )?(?:source|input) (?:unit )?(?:is|was) @[,.] same (?:amount|value) and (?:output|target)|"
                      r"(?:原单位|输入单位)(?:应为|改为|是)@[，,]数值和目标单位不变)",shape,re.I):
        if units[0][0]!=kind or (len(units)>1 and units[1]!=(kind,target)):
            return None
        revised = units[0][1]
        return update("convention", source=revised)
    return None
