"""Closed, typed terms for a size or quantity embedded in a follow-up.

The calling session is responsible for the active source, verified value,
role and output. These predicates inspect masked user words only.
"""
import re
from decimal import Decimal


_ITEMS = {
    "mass": ("pack|pick|choose|take|order|buy|use|select", "bag|box|sack|packet|parcel|pack|sample|jar"),
    "volume": ("pack|pick|choose|take|buy|use|borrow|select", "jug|pouch|bottle|flask|tank|jar|container|can|bucket"),
    "length": ("choose|take|cut|use|select|buy|order|get|pick", "ribbon|cord|rod|cable|strip|board|sheet|rope|wire|rail|hose|pipe|tube"),
    "duration": ("book|pick|take|choose|attend|reserve|select", "session|lesson|class|course|meeting|booking|workshop|slot"),
}
_NOMINAL = {
    kind: re.compile(r"(?:i|we) (?:(?:"+actions+r")|go with|switch to) (?:a|an|the|that|this) "
                     r"#[ -]@ ("+objects+r")",re.I)
    for kind,(actions,objects) in _ITEMS.items()
}
_EN_CONTAINER = re.compile(
    r"(?:i|we) (?:borrow|take|use|choose|buy|pick) (?:the|a) (one|bottle|jug|dispenser|container|tank|jar|bucket) "
    r"(?:that|which) (?:holds|contains|can hold) # @",re.I)
_CONTAINER = re.compile(r"\b(?:jug|bottle|container|dispenser|flask|tank|jar|pump|barrel|bucket|can)\b",re.I)
_MEDIA = re.compile(r"\b(?:intro|outro|movie|film|recording|animation|video|cut|clip|session|scene)\b",re.I)
_DAY = r"周[一二三四五六日天]|周末|今天|明天|上午|下午|晚上"
_ZH_ALTERNATES = {
    "length": r"(?:改裁|裁|改剪|剪|选|选择|换成|换作)(长|宽|高|厚) *# @ *的(?:这|那)?(?:款|块|条|根|张|件)",
    "volume": r"(?:换成|改用|选|选择|换作)(?:容量|容积)(?:为|是)? *# @ *的"
              r"(?:高|矮|窄|宽|大|小|折叠|便携|旅行|露营|备用)?(?:花瓶|水瓶|水桶|水壶|瓶子|容器|桶|壶|罐|杯子)",
    "mass": r"(?:改选|换成|选择|选|拿|买|用)(?:重|净重|重量为|质量为) *# @ *的(?:这|那)?(包|袋|盒|罐|件)",
    "duration": r"(?:换成|换作|改用|选|选择)(?:时长为?|长|持续) *# @ *的(?:片段|素材|视频|录音|片头|镜头|短片|课程)",
}


_PURCHASE = re.compile(
    r"(?:i|we) (?:buy|bring|take|use|pack|carry|need|order|choose|pick up|purchase|pour|add|measure out) # @|"
    r"(?:我|我们)?(?:买|带|拿|用|换用|装|倒入|加入|称取|准备|订购|选用|选)(?:了|的是)? *# @",re.I)
_PRESSURE_CHANGE = re.compile(
    r"(?:it|the (?:reading|pressure|gauge|display)) (drops?|dips?|falls?|rises?|climbs?|goes up|goes down) to # @",re.I)
_TIMED_EVENT = re.compile(
    r"(?:the|my|this|that|our) ((?:bus |train |flight |airport |morning |evening )?"
    r"(?:layover|stopover|break|delay|pause|wait|wait time|duration|runtime|session|journey|trip|commute|lesson|"
    r"rehearsal|meeting|class|interval|rest|workout|run|ride|walk)) (?:is|was|lasts?|takes?) # @",re.I)


def _continued_measurement(shape,kind,delta,last,origin):
    """Conditional statements about a new amount, in the verified source unit."""
    if kind in ("volume","mass") and _PURCHASE.fullmatch(shape):
        liquid = re.search(r"pour|倒入",shape,re.I)
        weigh = re.search(r"称取",shape)
        return (not liquid or kind=="volume") and (not weigh or kind=="mass")
    if kind=="mass" and re.fullmatch(r"it weighs? # @ (?:packed|empty|full|unpacked)",shape,re.I):
        return bool(re.search(r"\b(?:bag|backpack|luggage|box|suitcase|parcel|case|rucksack|package)\b",last,re.I))
    if kind=="duration":
        if re.fullmatch(r"(?:运行|工作|开启|运转|开机|播放|录制|等待|静置|休息)了? *# @",shape):
            predicate = shape.partition("#")[0].strip().removesuffix("了")
            return predicate in last
        if re.fullmatch(r"(?:素材|片段|视频|录音|音频|镜头|短片|影片|动画|音乐|片头|片尾)(?:时长|长|持续|用时) *# @",shape):
            return shape.partition("#")[0].strip() in last
        cooking = re.fullmatch(r"(?:i|we) (steep|brew|soak|boil|simmer|bake|roast|chill|cool|heat|cook|grill) "
                               r"(?:it|them) for # @",shape,re.I)
        if cooking:
            verb = cooking[1].lower()
            return bool(re.search(r"\b"+verb+r"(?:d|ed)?\b",last,re.I))
        event = _TIMED_EVENT.fullmatch(shape)
        if event:
            return bool(re.search(r"\b"+re.escape(event[1])+r"\b",last,re.I))
        process = re.fullmatch(r"(醒发?|静置|发酵|冷藏|冷却|烘烤|浸泡|加热|煮|蒸|烤|晾晒|播放|休息|练习) *# @",shape)
        return bool(process and process[1] in origin)
    if kind=="pressure":
        change = _PRESSURE_CHANGE.fullmatch(shape)
        if change and delta:
            up = change[1].lower().startswith(("rise","climb","goes up"))
            return up == (delta>0)
    if kind=="length":
        travel = re.fullmatch(r"it (traveled|travelled|travels|covered|covers|moved|moves|went|goes) # @",shape,re.I)
        if travel:
            return bool(re.search(r"\b"+travel[1]+r"\b",last,re.I))
        distance = re.fullmatch(r"(?:the|that|this) ([a-z]+(?: [a-z]+)?) (?:is|was) # @ away",shape,re.I)
        if distance:
            return bool(re.search(r"\b"+re.escape(distance[1])+r"\b",last,re.I) and re.search(r"\baway\b",last,re.I))
        allowance = re.fullmatch(r"(?:i|we) (?:leave|allow|reserve|use|cut) # @ for (?:the|that|this) "
                                 r"(hem|seam|border|edge|trim|margin|loop|fringe|strap)",shape,re.I)
        return bool(allowance and re.search(r"\b"+allowance[1]+r"\b",last,re.I))
    return False


def specification(shape, kind, number, previous, last, origin):
    """Return a normalized measurement for agreement checks, or no proof."""
    shape = shape.removesuffix("呢").strip()
    if _continued_measurement(shape,kind,Decimal(number)-Decimal(previous.value),last,origin):
        return shape
    if kind not in _ITEMS:
        return None
    nominal = _NOMINAL[kind].fullmatch(shape)
    if nominal:
        # This is an attributive hyphen. Keep the original text for spans.
        return shape.replace("#-@","# @")
    english = shape.isascii()
    if not english:
        item = re.fullmatch(_ZH_ALTERNATES[kind],shape)
        if item:
            if kind=="mass" and item[1] not in origin:
                return None
            return shape
        if kind=="duration" and re.fullmatch(rf"(?:{_DAY})(?:这|那)(?:场|堂|次|节)(?:上|要上|持续|用时) *# @",shape):
            return shape if re.search(r"课|讲座|排练|培训|活动",origin) else None
        if (kind=="mass" and re.fullmatch(r"(?:晒干|烘干|风干|晾干|干燥)后(?:只剩|剩下|还剩|重) *# @",shape)
                and Decimal(number)<Decimal(previous.value)):
            return shape
        return None
    if kind=="volume":
        container = _EN_CONTAINER.fullmatch(shape)
        if container and (container[1].lower()!="one" or _CONTAINER.search(last)):
            return re.sub(r"\bthe one that\b","the container that",shape,flags=re.I)
    if kind=="duration":
        change = re.fullmatch(r"(?:the |a )?(shorter|longer) (?:cut|clip|version|session|scene|recording) "
                              r"(?:runs for|lasts|takes|plays for) # @",shape,re.I)
        if change and _MEDIA.search(last):
            delta = Decimal(number)-Decimal(previous.value)
            if delta and (delta<0)==(change[1].lower()=="shorter"):
                return shape[:change.start(1)]+shape[change.end(1)+1:]
    if kind=="mass" and re.search(r"\b(?:suitcase|case|luggage|bag|parcel|package|box)\b",origin,re.I):
        measurement = re.fullmatch(r"((?:the|my|our) (?:packed |full |empty )?(?:case|suitcase|luggage|bag|parcel|package|box) "
                                   r"weighs # @), what (?:goes|should i enter) in the same (?:field|box|column)",shape,re.I)
        if measurement:
            return measurement[1]
    return None


_OUTPUT = re.compile(
    r"(?:那|再|请|帮我)?(?:改用|用|按|换算成|换成|写成|转成|改成) *@"
    r"(?:表示|记|写|算|记录)?(?:会是多少|是多少|一下|看看|吧|呢)|"
    r"(?:我想|我要|能否|请帮我)(?:看|查看|知道) *@(?:数|的数值)|"
    r"(?:(?:can|could|would) you )?(?:put|express|show|give|write|report)(?: me)? "
    r"(?:it|that|this|the result|the equivalent) in @(?: instead| this time)?|"
    r"(?:switch|change|set) (?:the |that )?(?:answer|output|result|target unit) to @|"
    r"(?:can|could) i (?:have|get) the equivalent in @|how (?:would|does) (?:it|that|this) read in @",re.I)
_AXIS_OUTPUT = re.compile(
    r"(?:i['’]d like|i would like|give me|show|express) (?:the|its|that) "
    r"(length|width|height|depth|thickness) in @(?: instead| this time)?",re.I)


_ZH_GOAL = re.compile(
    r"(?:那|再|请|帮我)?(?:(?:刚才|刚刚|刚说的|刚才的|刚刚的)(?:量|数值|结果|读数))?"
    r"(?:改用|改成|改算|算成|转成|换成|换算成|换算为|以|用|按) *@ *(?:为单位)?(?:来)?"
    r"(?:说|写|表示|算|记录|填写|记|标注|输出|显示)?"
    r"(?:怎么算|是多少|有多少|怎么说|怎么记|怎么写|怎么填|怎么表示|会是多少|多少|一下)?(?:吧|呢|吗|呀|啊)?")
_EN_GOAL = re.compile(
    r"(?:what (?:would|will) (?:it|that|this) be|how much (?:would|will) (?:it|that|this) be|"
    r"how (?:can|should|would|do) i (?:record|write|express|enter|report|show) (?:it|this|that)) "
    r"(?:in|as) @(?: please| instead)?",re.I)
_DIRECT_QUESTION = re.compile(
    r"what(?: is|['’]s) (?:that|this|it|the same amount|the same quantity) in @(?: instead| please)?|"
    r"how (?:many|much) @ (?:is|was|would) (?:that|this|it)(?: be)?(?: instead| please| then| now)",re.I)


def output_clause(shape,kind,last="",origin=""):
    """One new destination for the same quantity. The caller checks axes."""
    if (_OUTPUT.fullmatch(shape) or _EN_GOAL.fullmatch(shape)
            or _DIRECT_QUESTION.fullmatch(shape) or _ZH_GOAL.fullmatch(shape)):
        return True
    field = re.fullmatch(r"(?:show|give|write|report|express|convert)(?: me)? (?:the|that) last "
                         r"(pressure|speed|duration|distance|length|volume|mass|weight|energy) (?:in|as|to) @",shape,re.I)
    if field:
        name = field[1].lower()
        return kind=={"weight":"mass","distance":"length"}.get(name,name)
    if kind=="duration" and re.fullmatch(
            r"(?:计时器|秒表|定时器|剪辑软件|时间栏|时间轴)(?:上|里)?(?:要|需要|得)填 *@[，,] *(?:那|该)?填多少|"
            r"(?:那|再)?(?:用|按|以) *@(?:表示|算|计)?(?:有多长|有多久|是多少时间)|"
            r"how long (?:would|will) (?:it|that|this) be in @",shape,re.I):
        return True
    if kind=="mass":
        reference = re.fullmatch(r"(?:刚才|刚刚|刚说的)?[这那]([袋包盒罐箱份])(?:换算成|换成|用|按) *@(?:表示|算)?(?:呢)?",shape)
        if reference:
            return bool(re.search(r"[这那一]"+reference[1],origin) and
                        not re.search(r"[袋包盒罐箱份]",last))
        return bool(re.fullmatch(r"(?:give|show|report|express|write)(?: me)? (?:that|this|the same) "
                                 r"(?:weight|mass) in @",shape,re.I))
    if kind=="length":
        if re.fullmatch(r"(?:这|那)段(?:改用|换成|换算成|写成|用) *@(?:表示|算|记录)?(?:呢)?",shape):
            return bool(re.search(r"带|绳|线|管|丝|布|路|跑|骑|行驶|里程|距离|步行",last))
        if re.fullmatch(r"(?:这|那)段(?:路)?(?:换算成|换成|用|按) *@(?:表示|算)?(?:呢)?",shape):
            return bool(re.search(r"路|跑|骑|行驶|里程|距离|步行",last))
        return bool(_AXIS_OUTPUT.fullmatch(shape) or re.fullmatch(
            r"(?:裁布尺|卷尺|尺子|刻度尺|直尺)(?:上)?(?:标的是|用的是|刻度是) *@[，,] *(?:帮我|请)?换(?:算)?一下",shape))
    return bool(kind=="volume" and re.fullmatch(r"(?:express|give|show|write) (?:the|its|that) "
                                              r"(?:volume|capacity) in @(?: instead| this time)?",shape,re.I))


def repeated_display(shape,kind):
    return kind=="duration" and bool(re.fullmatch(
        r"(?:时间轴|时间栏|计时器|秒表|定时器)(?:上)?(?:用|以|按) *@(?:显示|计时|为单位)[，,] *"
        r"(?:请|帮我)?(?:换成|换算成|改用|改成) *@(?:吧|呢)?",shape))
