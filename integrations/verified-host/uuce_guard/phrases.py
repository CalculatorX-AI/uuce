"""Small composable clauses. Each must account for its entire input."""
import re
from .units import _RULES

# Strip only fixed courtesy language. A negative or an instruction after it
# stays visible. Do not swallow punctuation that could start a decimal.
_CLOSING = re.compile(_RULES["closingCourtesy"], re.I)
_HELP = re.compile(
    r"^(?:(?:can|could|would) you (?:please )?(?:help me |help us )?|please help (?:me|us) )"
    r"(?=convert |express |report |show |give |verify |check )", re.I)
_REQUEST = r"(?:(?:(?:can|could|would) you )?(?:please )?|(?:请|麻烦|能否|可以|能)?(?:帮我|帮忙)?)"
_REPORT = (r"(?:give|show|express|report|return|provide|display|write|put|convert|state|tell)(?: me| us)? "
           r"(?:(?:it|that|this|the (?:same )?(?:value|result|answer|amount|equivalent|measurement)) )?"
           r"(?:in|to|into|as|using) @")
_CN_OUTPUT = (r"(?:给我)?(?:结果|输出单位|目标单位)?(?:改用|换成|换算成|换算为|以|用|写成|改成|转换成) *@"
              r"(?:为单位)?(?:来)?(?:表示|给我|输出|填写|记录|写出来|写出|显示|标注)?(?:就好|就行|即可|吗|呢)?")
_OUTPUT = re.compile(_REQUEST + r"(?:" + _REPORT + "|" + _CN_OUTPUT +
                     r"|(?:i|we)(?: need| want| would like|['’]d like) (?:it |that |the result )?(?:in )?@"
                     r"|(?:the )?(?:target|output)(?: unit)? (?:is|should be) @|use @ as (?:the )?(?:target|output)(?: unit)?"
                     r"|(?:请)?(?:把|将)?(?:结果|输出单位|目标单位)(?:设为|定为|选为|填成) *@)", re.I)
_QUERY = re.compile(
    r"(?:(?:what(?:['’]s| is)|how much is|how (?:long|fast|far) is) (?:it|that|this|the equivalent) (?:in|as) @|"
    r"how (?:many|much) @ (?:is|would be) (?:that|this|it)|"
    r"(?:这|它)?(?:折合|相当于|等于|换算成|换成)多少 *@(?:呢|呀|啊)?)", re.I)
# A pending target requires an explicit request or an explicit statement of
# omission. Negation is admitted only inside the latter full clause.
_MISSING = re.compile(
    r"(?:(?:i|we) (?:have not|haven['’]t) (?:chosen|picked|selected|decided on) "
    r"(?:an? |the )?(?:target|output|destination) unit(?: yet)?|"
    r"(?:the )?(?:target|output|destination) unit (?:is )?(?:pending|unknown|unspecified|undecided)|"
    r"(?:i|we) left the (?:output|target) unit blank|"
    r"(?:我|我们)?还没(?:选好?|决定)(?:目标|输出)单位|"
    r"(?:目标|输出)单位(?:我)?(?:还没选|还没选好|还没决定|待定|未定|稍后再说))", re.I)
_INPUT = re.compile(
    r"(?:(?:please )?(?:convert|express|change) |(?:请|麻烦)?(?:帮我)?(?:转换|换算)(?:一下)?(?:延迟时间[，,]原始记录是)? *)"
    r"([0-9]+(?:\.[0-9]+)?) *@", re.I)
_BOUNDARY = re.compile(r"(?:[,;.!?](?= )|[。？！；，])\s*")
_IDENTITY = re.compile(_RULES["identityLead"], re.I)
_PAIR = re.compile(r"(?:测量记录|原始记录|记录|表格|表里|表中|纸上)(?:只|就)?(?:写着|标着|写了|记着|标了) *"
                   r"# *@ *(?:到|转|换成|换算成) *@[，,] *(?:请)?(?:帮我)?(?:换算|处理|转换)(?:一下)?")
_EN_LABEL = r"(?:(?:a|an|my|our|the|this|that|its) )?(?:[a-z-]+ ){0,3}[a-z-]+"
_MEASURE = re.compile(
    r"(?:" + _EN_LABEL + r" (?:(?:show|report|display|register|record)(?:s|ed)|reads?|lists|measures|indicate[sd]|logged|"
    r"weighs|holds|contains|lasted|took|is marked|is labeled|is labelled|says)|"
    r"(?:i|we) (?:recorded|measured|read|logged|observed|have)|"
    r"(?:the |my |our )?(?:reading|value|measurement|amount|temperature|pressure|length|weight|volume|mass) (?:is|was))"
    r"(?: (?:a |an |the )?(?:reading|value|measurement|pressure|temperature|length|weight|mass|volume) of)?"
    r"[: ]+# *@|"
    r"[\u4e00-\u9fff]{0,16}(?:显示|读数|记录|写着|标着|标注|标了|净重|重量|质量|宽度|长度|高度|时长|耗时|体积|容量|面积|压力|气压|压强)"
    r"(?:为|是|为：|了|有|达到)? *# *@|# *@", re.I)
_SPEED = re.compile(r"(?:on (?:my|our) (?:last |latest )?(?:ride|run|trip|walk|drive),? )?"
                    r"(?:i|we) (?:maintained|averaged|kept|held) (?:a speed of )?# *@",
                    re.I)
_DURATION = re.compile(r"(?:how long (?:was|is) )?" + _EN_LABEL +
                       r" (?:that |which )?(?:lasted|took|ran for) # *@", re.I)
_CN_VALUE = re.compile(r"(?:我)?(?:该|应该|要|该如何|应该如何|如何|怎么)?(?:填写|填入|记录|表示|写出)"
                       r"[\u4e00-\u9fff]{0,12}(?:容量|长度|宽度|重量|质量|面积|体积|时长|压力)(?:为|是) *# *@"
                       r"(?:的[\u4e00-\u9fff]{1,8})?(?:呢|吗)?")
_FRONT = re.compile(r"(?:in |expressed in |以|用)@(?:为单位|表示)?", re.I)
_THERMAL = re.compile(r"[\u4e00-\u9fff]{0,12}(?:温度|气温|室温)?(?:上升|下降|升高|降低|升温|降温)了? *# *@")
_THERMAL_TARGET = re.compile(r"(?:请)?(?:换成|换算成|用|以) *@(?:表示)?(?:的)?(?:温差|变化量|温度差)(?:是|为)?多少(?:度)?")
_DISALLOW = re.compile(
    r"\b(?:or|nor|approx|estimated|estimate|uncertain|incorrect|wrong|fake|false|error|ignore|round|rounded|"
    r"subtract|invalid|exclude|discount|excluding|not|before|after|add|missing|may|might|nearly)\b|"
    r"错误|无效|虚假|舍去|可能|误差|忽略|估算|保留|或者|不用|减去|合计|上限|下限|最多|最少|若|假设", re.I)


def polite(text):
    return _CLOSING.sub("", _HELP.sub("", text)).strip()


def target_clause(shape):
    return bool(_OUTPUT.fullmatch(shape))


def missing_target(masked):
    post = re.fullmatch(r"(?:请|麻烦)?(?:帮我)?(?:把|将) *([0-9]+(?:\.[0-9]+)?) *@ *(?:换算|转换)(?:一下|下)?", masked)
    if post:
        return post
    # Only the last clause may state that a target is missing. Leave all
    # punctuation inside the source clause for its own full-match check.
    boundaries = list(re.finditer(r"[,;.!?。？！；，]\s*", masked))
    if boundaries:
        last = boundaries[-1]
        if _MISSING.fullmatch(masked[last.end():]):
            masked = masked[:last.start()]
    return _INPUT.fullmatch(masked)


def same_unit_pair(shape):
    parts = _BOUNDARY.split(shape, maxsplit=1)
    if len(parts)==2 and _IDENTITY.fullmatch(parts[0]):
        return re.sub(r"^(?:please )?(?:verify|check|confirm) ", "", parts[1], flags=re.I)
    return None


def components(shape):
    """Compose source and destination only when every segment has a role."""
    if _DISALLOW.search(shape):
        return None, None
    if _PAIR.fullmatch(shape):
        return 0, None
    parts = _BOUNDARY.split(shape)
    if len(parts)!=2:
        return None, None
    left, right = parts
    if _FRONT.fullmatch(left):
        if _DURATION.fullmatch(right):
            return 1, "duration"
        if _CN_VALUE.fullmatch(right) or _MEASURE.fullmatch(right):
            return 1, None
    if _THERMAL.fullmatch(left) and _THERMAL_TARGET.fullmatch(right):
        return 0, "temperature"
    if target_clause(right) or _QUERY.fullmatch(right):
        if _SPEED.fullmatch(left):
            return 0, "speed"
        if _MEASURE.fullmatch(left):
            if re.search(r"\b(?:took|lasted)\b", left, re.I):
                return 0, "duration"
            if re.search(r"\b(?:holds|contains)\b", left, re.I):
                return 0, "volume"
            return 0, None
    return None, None
