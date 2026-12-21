"""Whole-clause evidence for one measurement. Never infer direction from dimension."""
import re

# These introduce a fresh request. Nothing from the previous topic is appended.
_TOPIC = re.compile(
    r"^(?:(?:a |an )?(?:new|different|separate|next) (?:item|task|question|topic|measurement)(?: now)?|"
    r"(?:switch|switching) to (?:changes in temperature|temperature readings)|"
    r"forget (?:power|that|the previous request)|换个(?:问题|话题)|另一个问题|(?:重量|长度|体积|时间)填好了)"
    r"[,，.。:：!！]\s*(?:现在)?", re.I)


def fresh_clause(text):
    return _TOPIC.sub("", text, count=1)


# A quantity must directly precede its unit. The second marker must have
# positive target evidence. Full matches keep unrecognized qualifiers visible.
_EN_NOUN = r"(?:(?:a|an|the|my|our|this|that|your) )?(?:[a-z'’\-]+ ){0,4}[a-z'’\-]+"
_ZH_NOUN = r"[\u4e00-\u9fff]{0,18}"
_START = r"(?:(?:can|could|would) you (?:please )?|please )?"
_FORWARD = (
    ("mass", r"(?:let['’]s|let us) (?:stay|stick) with mass[.,] (?:give me|express|convert|report) # ?@ (?:in|as|to) @"),
    ("mass", _ZH_NOUN + r"(?:净重|毛重|重量|质量)(?:标了|写着|标注为|是|为) *# ?@[，, ]*(?:求|请问|给出)(?:对应的)?@(?:数|数值)?"),
    (None, _EN_NOUN + r" (?:measures|weighs|holds|has a length of|is) # ?@[.,] "
           r"what is (?:the|its) (?:length|mass|weight|volume|height|width|distance) in @"),
    ("length", _EN_NOUN + r" (?:is|was|measures) # ?@ (?:long|wide|high|deep|tall)[.,] "
               + _START + r"(?:express|give|show|report) (?:the|its) (?:length|width|height|depth) in @"),
    (None, _EN_NOUN + r" (?:is marked|holds|contains|shows|reads|weighs|measures) # ?@[.,] "
           r"(?:i|we) (?:need|want) (?:a |an |the )?@ (?:label|value|figure|equivalent)"),
    (None, r"# ?@[，, ]*(?:请|帮我|请帮我)?(?:改写成|改成|写成|表示为)@"),
    (None, _START + r"(?:re-?label|express|give|report|show|convert|write|put) (?:a |an |the |those |that |these )?# ?@"
           r"(?: (?:stretch|distance|length|route|reading|measurement|label|weight|package|sample|volume|area|sheet|file|trip))? (?:in|as|into|to) @"),
    (None, _START + r"(?:express|put|give|show|report|convert) (?:the |this |my )?(?:[a-z'’]+ ){0,3}"
           r"(?:reading|value|measurement|distance|length|mass|weight|temperature|duration) (?:of |at |as )?# ?@ (?:on the @ scale|in @|as @)"),
    ("temperature", _EN_NOUN + r" (?:warmed|cooled|changed|dropped|rose|fell) by # ?@[.,] "
                    + _START + r"(?:express|give|report|show|convert) (?:the |this |that )?(?:rise|drop|change|difference|increase|decrease) in @"),
    ("temperature", r"(?:(?:a|an|the) )?(?:rise|drop|change|difference|increase|decrease|reading) of # ?@(?: degrees?)? (?:in|to) @(?: degrees?)?(?:, please)?"),
    ("temperature", _EN_NOUN + r" (?:reads|shows|indicates) # ?@[.,] (?:what is|what's) (?:this|that|the) (?:temperature )?reading in @"),
    (None, r"what is the (?:length|area|volume|mass|weight|duration|size|height|width) of (?:a |an |the )?# ?@ " + _EN_NOUN + r" in @"),
    ("area", _ZH_NOUN + r"(?:占地|面积)(?:为|是)?\s*# ?@[，。 ,]*(?:请)?(?:折成|折合成|改成|换成|换算成|用)@(?:表示|登记|方便(?:我)?(?:登记|填写|记录))?"),
    ("temperature", _ZH_NOUN + r"(?:相差|差了|差值为|温差为?)\s*# ?@[，。 ,]*@下(?:这个|该)?(?:差值|温差)(?:有多大|是多少)"),
    ("temperature", _ZH_NOUN + r"(?:升温|降温|温升|温降|温度变化)(?:了|为|是)?\s*# ?@[，。 ,]*(?:温升|温降|温差|变化量)?(?:换成|折合|用|改用)@(?:表示)?(?:是多少|是多少度)?"),
    ("temperature", r"(?:下一栏|这里|这次)?(?:记录的是|是)温度读数[，,]不是(?:温升|温差|变化量)[。.]数值(?:也)?是\s*# ?@[，,](?:仍然|仍|还是)?(?:填|用|写成)@"),
    ("duration", _ZH_NOUN + r"(?:倒计时|计时|时长|延迟|耗时)[，,:： ]*# ?@[，。 ,]*(?:请|能|可以)?用@(?:表示|告诉我|跟我说)(?:吗)?"),
    ("length", _ZH_NOUN + r"(?:留边|边距|间距|宽度|长度|全长)(?:为|是)?\s*# ?@[，。 ,]*" + _ZH_NOUN +
               r"(?:习惯看|习惯用|要求用)@[，, ]*(?:请|帮忙)?(?:改|换)(?:一下)?单位"),
    ("pressure", r"(?:请)?(?:把|将)?(?:表压|压力|压强|气压)(?:数值|读数)?(?:为|是)?\s*# ?@(?:换算成|换成|转为|改为)@"),
    (None, r"(?:请|能|可以|麻烦)?(?:帮我)?(?:把|将)?" + _ZH_NOUN +
           r"(?:重量|质量|净重|长度|宽度|高度|面积|体积|容量|时长|压力|读数)(?:为|是)?\s*# ?@(?:换算成|改用|用|转换成|换成|改成)@(?:标注|表示|填写|登记|记录)?"),
    (None, r"(?:能|请|可以)?(?:帮我)?(?:把|将)?\s*# ?@(?:仍然|依然|仍旧|继续)(?:用|以)@(?:表示|写出|标注)(?:吗)?"),
    (None, r"(?:use|call) the (?:verified )?converter (?:even though|although) the units (?:match|are identical|are the same)[.,] # ?@ (?:to|in|as) @"),
    (None, r"(?:请)?(?:把|将)?\s*# ?@(?:换算成|写成|改写成|换成|转成)@(?:可以吗|行吗|好吗)"),
)
_REVERSE = (
    (None, _START + r"(?:report|give|show|express|write)(?: it)? in @ (?:the )?(?:pressure|mass|weight|length|distance|duration|value|amount|volume|area|speed)"
           r"(?: (?:printed|stamped|shown|listed|written) (?:on|in) " + _EN_NOUN + r")?[, :]+# ?@"),
    (None, r"how (?:much|many) @ (?:will|do|should) (?:i|we) (?:need to )?(?:enter|write|use|record|put|allow) for "
           + _EN_NOUN + r" (?:measuring|weighing|of|holding|containing) # ?@"),
    (None, _EN_NOUN + r" (?:wants|requires|needs|asks for|expects) @[.,] " + _EN_NOUN +
           r" (?:takes up|weighs|contains|holds|measures|lists|is|reads) # ?@(?:\. what (?:should|would) (?:i enter|go in the [a-z]+))?"),
    ("information", _START + r"(?:give me|show me|report) the @ (?:count|size) for (?:a |an |the )?# ?@ (?:file|attachment|image|recording|archive)"),
    (None, _ZH_NOUN + r"(?:只让填|要求填|只接受|需要填|要用|要求用)@[。，, ]+" + _ZH_NOUN +
           r"(?:印着|标着|写着|标为|为|是|显示)\s*# ?@(?:[，,](?:该|要|应)?填(?:什么数|多少))?"),
)
_FRAMES = tuple((index, kind, re.compile(pattern, re.I))
                for index, patterns in enumerate((_FORWARD, _REVERSE)) for kind,pattern in patterns)


def direction(shape):
    compact = re.sub(r"\s*(?=[，。？！])|(?<=[\u4e00-\u9fff]) +(?=[@#])|(?<=@) +(?=[\u4e00-\u9fff])", "", shape)
    for index, kind, pattern in _FRAMES:
        if pattern.fullmatch(compact):
            return index, kind
    return None, None


# Positive evidence in two independent spans. This broader form is available
# only when a separate structured interpretation agrees with every field.
_SOURCE = re.compile(
    r"(?:(?:" + _EN_NOUN + r" )?(?:lists?|states?|says|reads?|shows?|specifies|gives|notes?|reports?|records?|"
    r"indicates?|measures?|contains?|holds?|weighs?|is|was|takes up|occupies|is marked|is labelled|is labeled|"
    r"is printed|is recorded|is listed|is shown|is given|is written|is set)(?: as| at| to)?|"
    r"(?:the |my |our )?(?:input|reading|weight|mass|length|speed|volume|area|duration|value|pressure|distance|file size)|"
    r"(?:i|we) (?:have|recorded|measured|got|read|weighed|noted|logged|wrote down))[: ]+# ?@|"
    + _ZH_NOUN + r"(?:写着|印着|标着|标了|显示|记着|记录|读数|净重|标注|写的|填的|测得|测到|数值|标为|是|有|为|长|宽|重|耗时|用时|占地)"
    r"(?:了|的是|为|是|有)?[ :：]*# ?@|# ?@", re.I)
_DEST = re.compile(
    _START + r"(?:(?:i|we) (?:would like|need|want)|" + _EN_NOUN +
    r" (?:requires?|needs?|wants?|expects?|asks for|only accepts|accepts|uses|takes)|"
    r"(?:give|tell|show)(?: me| us)?|(?:put|write|convert|express|report|record|display|enter|provide|send|list|state|return|print|quote|use|specify|fill)"
    r"|(?:how much|what|how long|how far|how many) (?:is|would be|would that be|should i enter|do i enter))"
    r"(?: (?:it|that|this|this value|the result|the value|the amount|the equivalent|the answer|the measurement|the output|the number))?"
    r" (?:in |as |to |into |expressed in |converted to )?@(?: please|, please| instead of the original unit| only)?|"
    r"(?:in|to|into) @|how (?:many|much) @ (?:is that|is this|do i enter|should i enter|would that be)|"
    r"(?:请|可以|能否|能|麻烦|帮忙|麻烦你)?(?:帮我|给我)?(?:把它|把这个数|把这个数值|把结果|结果|目标单位|输出单位)?"
    r"(?:换算成|换成|转换为|折合成|转为|转成|改成|改用|用|以|填|写成|按|是|相当于)(?:多少|几)? *@"
    r"(?:为单位|来)?(?:填|填写|表示|输出|标注|记录|写|计算|告诉我)?(?:是多少|多少|该填多少|应该填多少)?(?:呢|吗|？)?|"
    + _ZH_NOUN + r"(?:只收|只要|只填|只接受|要填|要求填|要求用|需要用|要用|需要填|只能填|只支持|只认|需要|要求使用|要求以|采用) *@"
    r"(?:为单位|填写|表示|填报)?", re.I)
_NEUTRAL = re.compile(
    r"what (?:number|value) (?:should|do) (?:i|we) (?:enter|write|use|record|put down)|"
    r"what (?:should|do) (?:i|we) (?:write|enter|use|record)|(?:我)?(?:应该|该|要)?(?:怎么填|填多少|写多少|填什么数|填什么数字|填几)", re.I)
_REJECT = re.compile(
    r"\b(?:or|and|minus|add|subtract|multiply|divide|sum|exclude|exclude[d]?|ratio|round|rounded|"
    r"remove|truncate|estimated|less|more|discount|uncertain|uncertainty|error|nearly|before|after|may|might|could be|"
    r"roughly|except|increase by|decrease by|difference between|both|each|denies|invalid|wrong|incorrect)\b|"
    r"错误|错误值|无效|错了|不要|不必|并非|否定|虚假|估算|取整|误差|合计|翻倍|余数|算错|只有可能|或是|上限|下限|至少|至多", re.I)


def paired_evidence(shape):
    if _REJECT.search(shape):
        return None
    parts = re.split(r"(?:[，。！？；]|[,;.!?](?= ))\s*", shape)
    if len(parts)==3 and _NEUTRAL.fullmatch(parts[-1]):
        parts.pop()
    if len(parts)!=2:
        return None
    for i in (0,1):
        if _SOURCE.fullmatch(parts[i]) and _DEST.fullmatch(parts[1-i]):
            return i
    return None
