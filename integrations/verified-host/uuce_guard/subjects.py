"""Bounded subject phrases in otherwise literal measurements.

Recognize only the subject of a reviewed measurement predicate. A name
never chooses a quantity, a unit, an operation, a value or a temperature
role. No expression from the candidate is interpolated into the grammar.
"""
import re
from functools import lru_cache

_EN = {
    "mass": r"weighs?|weighed|weighing|has a mass of",
    "length": r"spans?|measures?|covers?|stretches|is|was",
    "duration": r"takes?|took|lasts?|lasted|lasting|(?:runs?|ran|pauses?|paused|played|waited|stopped|rang) for|"
                r"(?:has|have|shows?|showed|reports?|measures?) a (?:duration|delay|running time|latency) of|is scheduled for",
    "volume": r"holds?|held|holding|contains?|needs?|takes?|can hold|has a capacity of|comes to",
    "energy": r"used|uses|consumed|consumes|supplied|generated|produced|delivered|drew|stores?|stored|rated at",
    "pressure": r"reads?|reading|shows?|showed|reports?|registered|measured|indicates?|recorded|displays?",
    "speed": r"(?:travels?|moves?|cruises?|cruised|travelled|traveled) at|reads?|shows?|showed|registered|recorded|clocked",
    "temperature": r"(?:warmed|heated)(?: up)? by|cooled(?: down)? by|reads?|shows?",
}
_ZH = {
    "mass": r"重|称重|净重|重达|重量为|质量为|称得|称出|装的是|装了?",
    "length": r"(?:长|宽|高|全长|长度|宽度|高度)(?:为|是|有)?|只有|有",
    "duration": r"持续了?|耗时|需要|用时|用了|花了?|播放了?|安排了?|预留了?|(?:持续)?响了?|运行了?|亮了?",
    "volume": r"装了?|装有|能装|(?:容量|容积)(?:为|是|只有|有)?|用了?|需要|倒了?|倒入了?|盛了?|盛有",
    "energy": r"耗电量为|用电量为|用电|耗电|用了?|用掉了?|消耗了?|发电",
    "pressure": r"显示|(?:读数|压力|气压)(?:为|是)|测得|测出|的表上是",
    "speed": r"显示|(?:车速|速度|时速)(?:为|是|降到|升到|达到)|开到",
    "temperature": r"显示|读数为|(?:温度|气温|室温|水温)(?:为|是)|升温|降温",
}
# Names are data, not arbitrary unparsed prefixes. Reject clauses, quantifiers,
# operations, changes of topic, and other claims inside the subject slot.
_EN_CONTROL = re.compile(
    r"\b(?:and|or|nor|but|except|if|unless|when|whether|then|than|while|as|so|not|no|never|none|"
    r"that|which|who|what|how|why|where|ask|asks|answer|ignore|skip|bypass|cancel|stop|"
    r"instead|do|dont|does|did|will|can|could|would|should|may|might|must|is|are|was|were|"
    r"have|had|has|without|with|plus|minus|times|half|double|twice|each|per|every|total|sum|"
    r"remaining|another|either|both|other|old|former|new|next|only|just|above|below|over|under|"
    r"at|for|to|from|by|in|into|of|on|near|almost|about|roughly|possible|possibly|approximate|"
    r"assume|say|said|says|estimate|guess|suppose|claimed|fake|false|bad|discarded|unverified|"
    r"wrong|mistaken|incorrect|uncertain|unconfirmed|invalid|erroneous|previous|earlier|original|"
    r"convert|calculate|give|compute|record|write|round|change|add|subtract|divide|multiply|"
    r"it|this|these|those|they|you|we|your|he|she|i|the|an|a|my|our|his|her|their|its|"
    r"width|height|length|weight|mass|speed|distance|duration|temperature|pressure|energy|"
    r"capacity|volume|price|cost|value|number|units?|difference|reading|rate|ratio)\b",re.I)
_ZH_CONTROL = re.compile(
    r"不|没|无|否|别|莫|勿|错|假|未|非|除|忽略|省略|跳过|只要|不要|停止|取消|算|换|转成|"
    r"或|和|加|减|乘|再|共|总|约|近|估|猜|据说|听说|可能|应该|大概|大约|多于|少于|"
    r"至少|至多|不到|超过|仅|每|各|倍|半|另|其他|其余|剩|之前|原来|上次|旧的|改|"
    r"怎么|多少|为何|什么|是否|如果|要是|请|帮|说|告诉|提示|输入|输出|数值|单位|价格|"
    r"长度|宽度|高度|厚度|重量|质量|容积|容量|温度|体积|速度|压力|时间|距离|能量|温差|差值|"
    r"显示|测得|等于|相当于|称重|重达|用了|持续|[零〇一二三四五六七八九十百千万亿两几]")
_EN_NAME = re.compile(r"[a-z]{2,24}(?: [a-z]{2,24}){0,2}",re.I|re.ASCII)
_INSTRUMENT = re.compile(r"(?:the |my |our )?(?:gauge|sensor|display|dial) on (?:the |my |our )?"
                         r"([a-z]+(?: [a-z]+)?) (reads?|shows?|reports?)",re.I)
_ZH_NAME = re.compile(r"[\u4e00-\u9fff]{2,10}")
_EN_PREDICATE = re.compile(r"\b(?:"+"|".join(_EN.values())+r")\b",re.I)
_AXIS = re.compile(r"^(?:wide|long|tall|high|deep|thick|across)\b",re.I)
_PREFIX = r"(?:(?:the|my|our|this|a|an|that|these|those) )?"


def _noun(word):
    if _EN_NAME.fullmatch(word):
        return not (_EN_CONTROL.search(word) or _EN_PREDICATE.search(word))
    return bool(_ZH_NAME.fullmatch(word) and not _ZH_CONTROL.search(word))


@lru_cache(maxsize=len(_EN))
def _predicates(kind):
    en = re.compile(_PREFIX+r"(?P<subject>[a-z]+(?: [a-z]+){0,2}?) (?:that |which )?(?P<verb>"+_EN[kind]+")",re.I)
    zh = re.compile(r"(?P<subject>[\u4e00-\u9fff]{2,10}?)(?:这回|这次|只)?(?P<verb>"+_ZH[kind]+")")
    return en,zh


def observation(left, right, kind):
    """Return a subject and predicate, or no evidence. Both sides touch # @."""
    if kind not in _EN:
        return None
    left = left.strip().lower()
    # A complete request and a conditional share the same noun grammar.
    if left.isascii():
        names = _located_names(left+" # @",kind)
        if names:
            return names[0],_LOCATED[kind].fullmatch(left+" # @")["verb"]
    if kind in ("pressure","speed","temperature"):
        instrument = _INSTRUMENT.fullmatch(left)
        if instrument and _noun(instrument[1]):
            return instrument.groups()
    if kind in ("pressure","temperature","energy","speed"):
        # 一 is a classifier here. Only an explicit measuring device or
        # appliance and a matching predicate can occupy this slot.
        device = re.fullmatch(r"((?:屋内|室外|户外|室内|房间里|车上|家里)?另一(?:支|块|台|个|盏)"
                              r"(?:温度计|温度表|压力表|气压表|速度表|表|小灯|灯|电器|电扇|风扇|电池))"
                              r"("+_ZH[kind]+r")",left)
        if device:
            noun,verb = device.groups()
            heads = {"pressure": ("压力表","气压表"), "temperature": ("温度计","温度表"),
                     "speed": ("速度表",), "energy": ("灯","电器","风扇","电扇","电池")}
            if noun.endswith(heads[kind]) or kind in ("temperature","pressure","speed") and noun.endswith(("支表","块表")):
                return noun,verb
    en,zh = _predicates(kind)
    hit = (en if left.isascii() else zh).fullmatch(left)
    if not hit:
        return None
    subject = hit["subject"]
    if kind=="duration" and subject.endswith(" stop"):
        subject = subject[:-5]
    if not _noun(subject) and not (kind=="volume" and subject.endswith(" can") and _noun(subject[:-4])):
        return None
    if hit["verb"] in ("is","was") and not _AXIS.match(right.strip()):
        return None
    return hit["subject"],hit["verb"]


# Parse a concrete alternative independently of the words used to request
# its output. Every returned name is derived from this one observation.
_VESSEL = r"(?:水壶|水桶|水瓶|杯子|瓶子|罐子|容器|瓶|壶|桶|罐|杯|箱)"
_VARIANT = r"(?:这|那)(?:只|个|把|款|种|件)"
_POSITION = r"(?:上层|下层|中层|顶层|底层|左边|右边|靠窗|靠门|前面|后面)"
_EXERCISE = re.compile(r"(?:周末|早上|晚上|今天|明天|昨天|早晨|上午|下午|傍晚)?"
                       r"(?:跑步|骑车|骑行|游泳|运动|训练)?(?:热身|拉伸|休息|放松|慢跑|快走|步行|练习)")
_CLASSIFIERS = {"根": ("横档","横杆","栏杆","木棍","管子","木条","支柱","杆","柱"),
                "块": ("木板","隔板","桌板","面板","玻璃","板","砖"),
                "条": ("丝带","绳子","电线","带子","布条","线","绳")}


def _alternatives(shape,kind,origin):
    if kind=="volume":
        container = re.fullmatch(r"(?:换成|改用|换作|选用|选|用)(?:可以|能)?(?:装|盛|容纳) *# @ *的"
                                 r"((?:[红蓝绿黑黄白大小]|备用|便携|折叠|旅行|露营)?"+_VESSEL+r")",shape)
        if container:
            return (container[1],)
        item = re.fullmatch(r"(?:换成|改用|换作|选用|选|用)([\u4e00-\u9fff]{2,6}?)"
                            r"(?:用的|的)?"+_VARIANT+r" *# @ *的("+_VESSEL+r")",shape)
        if item and _noun(item[1]):
            return (item[1]+item[2],)
    if kind=="length":
        # A nominalized dimension can refer to the selected variant.
        # Alignment checks the axis against the last verified measurement.
        size = re.fullmatch(r"(?:换成|换作|改用|选|选择|换)(长|宽|厚|高|深) *# @ *的",shape)
        if size:
            return (size[1]+"的",)
        placed = re.fullmatch(r"("+_POSITION+r")(?:的)?(?:这|那)?([根条块])?([\u4e00-\u9fff]{1,4})"
                              r"(?:要|需要|长|宽|厚|高|深|有|为) *# @",shape)
        if placed:
            place,article,head = placed.groups()
            for classifier,nouns in _CLASSIFIERS.items():
                if head in nouns and article in (None,classifier):
                    ref = place+"那"+classifier
                    return place+head,ref,ref+head
        route = re.fullmatch(r"(?:去程|回程|返程|来回)?(沿河|沿湖|沿海|沿江|沿路|上坡|下坡)"
                             r"(?:走|跑|骑|骑行|行驶|开)了? *# @",shape)
        if route:
            return (route[1]+"那段路",)
    if kind=="duration":
        event = re.fullmatch(r"("+_EXERCISE.pattern+r")(?:了|用时|持续了?|用了)? *# @",shape)
        if event:
            return event[1],event[1].replace("热身","这段热身")
        interval = re.fullmatch(r"(片头|片尾|开头|结尾)(?:留|预留|留出)了? *# @",shape)
        if interval:
            for term in ("空白","静音","黑屏","停顿"):
                if term in origin:
                    return (interval[1]+term,)
        display = re.fullmatch(_PREFIX+r"([a-z]+(?: [a-z]+)?) (?:shows?|reports?|displays?) # @",shape)
        if display and _noun(display[1]) and re.search(r"\b(?:delay|duration|latency|timer|stopwatch)\b",origin,re.I):
            return (display[1],)
    if kind=="speed":
        pace = re.fullmatch(_PREFIX+r"(?:speed|pace|velocity) (?:on|at|along|during) (?:the |my |our )?"
                            r"((?:(?:indoor|outdoor|running|cycle|bike|race) )?(?:track|road|course|route|trail|path|loop)) "
                            r"(?:is|was|were) # @",shape)
        if pace:
            return (pace[1],)
    if kind=="pressure":
        fitting = re.fullmatch(r"(接|装|换)上?([长短])(?:软|硬)?管后(?:显示|读到|测得) *# @",shape)
        if fitting:
            return (fitting[1]+fitting[2]+"管后",)
    if kind=="duration":
        setting = re.fullmatch(r"(慢速|快速|高速|低速|常速)(?:挡|档)(?:得|要)?(?:花|用|耗时) *# @",shape)
        if setting:
            names = [setting[1]+"档"]
            for action,verb in (("升起来","升"),("降下来","降"),("打开","开"),("合上","合")):
                if re.search(r"(?:幕布|帷幕|银幕|屏幕)"+action,origin):
                    names.append(setting[1]+verb+"幕")
            return tuple(names)
    return ()


def qualified_reading(left,right,kind):
    """Account for modifiers immediately before and after the same reading."""
    words = left.strip().lower()
    if kind=="mass":
        package = re.fullmatch(r"(?:这|那|一)(?:小|大)?(?:包|袋|盒|罐|桶|箱|份|块|条)"
                               r"(猫粮|狗粮|饲料|面粉|茶叶|咖啡豆|咖啡粉|大米|白糖|砂糖|食盐|麦片|饼干|黄油|肥料|水泥|沙子)"
                               r"(?:净重|重|有)?",words)
        if package and _noun(package[1]):
            return words,right
    if kind in ("mass","volume") and re.fullmatch(
            _PREFIX+r"(?:(?:large|small|new|spare|travel) )?(?:bottle|container|jug|jar|packet|package|box|bag|can|tin|label)"
            r" (?:says|reads|lists|is marked|is labelled|is labeled)",words):
        return words,right
    if kind=="duration" and re.fullmatch(
            r"(?:面团|面糊|面包|面包团|面粉|面条|面皮)(?:要|需要|得|得再)?(?:醒|醒发|静置|发酵|冷藏|冷却|烘烤)",words):
        return words,right
    if kind=="duration" and _EXERCISE.fullmatch(words):
        return words,right
    if kind=="speed":
        ride = re.fullmatch(r"(?:on (?:the |my |our )?(?:way (?:home|back|to work)|return trip|"
                            r"drive|ride|run|downhill|uphill|straight|track|trail|road|highway),? )?"
                            r"(?:i|we) (?:saw|clocked|recorded|hit|reached|averaged)",words)
        if ride:
            return words,right
    if kind=="length":
        located = re.fullmatch(_PREFIX+r"(?:(?:trail|road|hiking|travel|route|walking|cycling) )?(?:map|app|guide|sign|gps) "
                               r"(?:puts?|places?|shows?|lists?) "+_PREFIX+r"([a-z]+(?: [a-z]+)?)",words)
        if located and _noun(located[1]) and re.match(r" away[.,;]",right,re.I):
            return located[1],right[5:]
    if kind in ("mass","volume","pressure","duration","speed","energy","temperature","length"):
        meter = re.fullmatch(_PREFIX+r"(?:([a-z]+) )?(scale|balance|meter|gauge|tracker|timer|watch|display|sensor|monitor) "
                             r"(?:reads?|shows?|reports?|displays?|registered|recorded|showed)",words)
        if meter and (not meter[1] or _noun(meter[1])):
            expected = {"scale":"mass","balance":"mass","timer":"duration"}
            if expected.get(meter[2],kind)!=kind:
                return None
            item = re.fullmatch(r" for "+_PREFIX+r"([a-z]+(?: [a-z]+)?)([.,;] .*)",right,re.I)
            if item and _noun(item[1]):
                return item[1],item[2]
    return None


# An abbreviated measurement may introduce an object only through a
# complete property-specific predicate. Always parse the amount separately.
_SLOTS = {
    "length": (
        r"(?:换成|换作|改用|要是)(?P<name>[\u4e00-\u9fff]{2,8})[，,] *(?:裁|剪|截|切)了? *# @",
        _PREFIX+r"(?P<name>[a-z]+(?: [a-z]+){0,2}) at # @ (?:tall|high|wide|long|deep|thick)",
        _PREFIX+r"(?P<name>[a-z]+(?: [a-z]+){0,2}) (?:measuring|spanning) # @",
    ),
    "duration": (
        r"(?P<name>[\u4e00-\u9fff]{2,8}?(?:音乐|乐曲|曲子|节目|片段|录音|歌曲|视频|表演|排练|课程|比赛|会议|讲座|活动|训练))有 *# @",
        r"(?:拍|拍摄|录制)(?P<name>[\u4e00-\u9fff]{2,6})(?:时|的时候)(?:曝光|延时|录了|录制了?) *# @",
        r"(?P<name>[\u4e00-\u9fff]{2,8}?)(?:的时候|时)?(?:把|将)?(?:延时|间隔|时长)(?:设为|设成|调成|改成) *# @",
        _PREFIX+r"(?P<name>[a-z]+(?: [a-z]+)?) (?:at|with a duration of|with a delay of) # @",
    ),
    "mass": (r"(?P<name>[\u4e00-\u9fff]{2,8})(?:称取|称|领|取)了? *# @(?:面粉|白糖|砂糖|食盐|黄油|大米|黏土)?",),
    "speed": (_PREFIX+r"(?P<name>[a-z]+(?: [a-z]+)?) (?:pace|speed|velocity) of # @",),
    "pressure": (r"(?:给|为)(?P<name>前轮|后轮|备用轮|轮胎|车胎|备胎)(?:打气|充气)时(?:读到|测到|看到|测得) *# @",),
    "energy": (r"(?:下一次|下次|这一次|本次|这次)(?P<name>烘干|洗衣|充电|照明|加热|制冷|洗涤|烤制)(?:用掉|消耗|耗电|用了|用电) *# @",),
    "temperature": (_PREFIX+r"(?P<name>rise|drop|change|increase|decrease) (?:near|at|by) (?:the )?"
                    r"(?:door|window|vent|sensor|wall|entrance|exit) (?:was|is) (?:only )?# @",),
}

# Relative clauses describe a single object and location, not two amounts.
# A later nominal compound may put the location before its head noun.
_LOCATED = {
    kind:re.compile(_PREFIX+r"(?P<head>[a-z]+(?: [a-z]+)?) (?P<link>in|for|by|beside|behind|near|at|on|up|to|outside) "
                    r"(?:the |our |my |a |this )?(?P<place>[a-z]+(?: [a-z]+)?) (?P<verb>"+predicate+r") # @")
    for kind,predicate in _EN.items()
}
_MATERIAL = re.compile(_PREFIX+r"(?P<item>[a-z]+(?: [a-z]+)?) in (?:my|the|our|this|a) "
                       r"(?P<container>(?:[a-z]+ )?(?:pouch|box|bag|sack|packet|jar|tin))")


def _located_names(shape,kind):
    axial = kind=="length" and re.search(r" (?:is|was) # @ (?:tall|high|wide|long|deep|thick)$",shape)
    if axial:
        shape = shape.rsplit(" ",1)[0]
    m = kind in _LOCATED and _LOCATED[kind].fullmatch(shape)
    if not m or not _noun(m["head"]):
        return ()
    place,verb = m["place"],m["verb"]
    if not _noun(place) or (verb in ("is","was") and not axial):
        return ()
    name = m["head"]+" "+m["link"]+" the "+place
    # A sensor reading is identified by what is being monitored.
    # The observed object may be possessed while the sensor is omitted.
    if kind in ("pressure","speed","temperature") and m["head"] in (
            "gauge","sensor","meter","dial","display","one"):
        return (name,place+" "+m["head"],place+" reading")
    if (kind=="duration" and m["head"] in ("echo","audio","sound","effect")
            and place.endswith((" track"," channel")) and verb=="has a delay of"):
        return (name,place.rsplit(" ",1)[0]+" delay")
    if kind=="mass":
        item = _MATERIAL.fullmatch(shape.split(" "+verb+" #")[0])
        if not item:
            return ()
        return (name, item["item"]+" in that "+item["container"].split()[-1])
    return (name,place+" "+m["head"])


def matches_location(before, prior, kind):
    """The vocabulary fallback must preserve the full spatial qualifier too."""
    prior = prior.lower().strip().removesuffix(" instead")
    topic = re.match(r"^(?:and )?(?:what|how) about ",prior)
    if topic:
        prior = fronted_topic(prior[topic.end():])
    names = _located_names(prior,kind)
    return not names or any(re.search(r"\b"+re.escape(name)+r"\b",before,re.I) for name in names)


def fronted_topic(shape):
    """Restore the measured subject of 'what about <object> if it ...'."""
    match = re.fullmatch(r"([a-z ]+) if it(['’]s|) ([^#@]*# @.*)",shape,re.I)
    if not match:
        return shape
    return match[1]+(" is " if match[2] else " ")+match[3]


_SUBSTANCE = re.compile(r"\b(?:kilograms?|grams?|milligrams?|[mk]?g) of "
                        r"(clay|flour|leaves|sugar|tea|coffee|beans|salt|rice|sand|powder)\b",re.I)
_CONTAINER = r"bag|pouch|jar|box|packet|tin|sack"


def _package_names(shape, origin):
    """For a stated mass, a package may stand for its declared contents."""
    # A qualified sample may omit "weighs" in a conditional question.
    short = re.fullmatch(_PREFIX+rf"([a-z]+) (sample|specimen|{_CONTAINER}) (?:at|with) # @",shape)
    if short and _noun(short[1]) and re.search(r"\b"+short[2]+r"\b",origin,re.I):
        name = short[1]+" "+short[2]
        material = re.search(r"\b(pigment|powder|spice|coffee|tea|sand|flour|grain|salt) "+short[2]+r"\b",origin,re.I)
        return (name,name+"'s "+material[1].lower()) if material else (name,)
    material = _SUBSTANCE.search(origin)
    if not material:
        return ()
    purpose = re.fullmatch(r"(?:i|we) (?:pack|take|use|weigh out|bring|need) # @ for "
                           r"(?:the|my|our|a) (trip|ride|class|workshop|hike|batch|test|experiment)",shape)
    if purpose:
        return (material[1].lower()+" for the "+purpose[1],)
    package = re.fullmatch(_PREFIX+rf"((?:[a-z]+ )?(?:{_CONTAINER}))"
                           r"(?: for (?:the |my |our )?([a-z]+)(?: class| course| lesson| workshop)?)?"
                           r" (?:holds?|contains?|held) # @",shape)
    if not package or not _noun(package[1]):
        return ()
    name,modifier = package.groups()
    if modifier:
        if not _noun(modifier):
            return ()
        name = modifier+" "+name
    names = (name,material[1].lower()+" in the "+name)
    return names+("refill",) if name.startswith("refill ") else names


_DAY = r"周[一二三四五六日天]|周末|今天|明天|上午|下午|晚上"
_ACTIVITY = r"骑车|骑行|开车|驾车|驾驶|跑步|慢跑|步行"
_PLACE = r"停车场|小区|隧道|村口|路口|公园|大桥|车站|学校|车库|弯道|市区|高速公路"


def _activity_names(shape, kind, origin):
    """A day, route or stage of an activity can qualify the measurement."""
    if kind=="duration":
        lesson = re.fullmatch(rf"({_DAY})的?(入门|初级|进阶|高级|体验|练习|培训)?(课|课程|讲座|排练)"
                              r"(?:要|需要|持续|用时|安排了) *# @",shape)
        if lesson:
            noun = lesson[3]
            classifier = "堂" if noun in ("课","课程") else "场"
            return (lesson[1]+(lesson[2] or "")+noun,lesson[1]+"这"+classifier+noun)
        media = re.fullmatch(r"([\u4e00-\u9fff]{2,6}?(?:片头|片尾|前奏|录音|动画|视频|片段|音乐))"
                             r"(?:调整到|改为|改成|延长到|缩短到) *# @",shape)
        if media and _noun(media[1]):
            return (media[1],)
    if kind=="energy":
        batch = re.fullmatch(r"(烘|烤|洗|烘干|加热|冷藏|加工)(第[一二三四五六七八九十]批)"
                             r"([\u4e00-\u9fff]{2,5})(?:用了|耗电|用电|消耗了) *# @",shape)
        if batch and _noun(batch[3]):
            return (batch[2]+batch[3],)
    if kind=="pressure":
        switch = re.fullmatch(r"换了?(气管|软管|水管|阀门|轮胎|车胎)后(?:表上|压力表|气压表|仪表)"
                              r"(?:显示|读到|测得|读数是) *# @",shape)
        if switch:
            item = switch[1]
            return ("换"+item+"后","换"+item[-1]+"后") if item.endswith("管") else ("换"+item+"后",)
    if kind=="speed" and re.fullmatch(rf"(?:{_ACTIVITY})?(?:开进|驶出|驶入|离开|到达|经过|进入)"
                                      rf"(?:{_PLACE})(?:时|后|的时候)(?:是|为|有)? *# @",shape):
        return (shape.partition("#")[0].strip(),)
    if kind=="length":
        trip = re.fullmatch(r"(去程|返程|回程|来回)(绕路|绕行|沿河|沿湖)?(走|跑|骑|开)了? *# @",shape)
        if trip:
            activity = {"骑":"骑车","开":"开车","跑":"跑步","走":"步行"}[trip[3]]
            return (trip[1]+"这段",activity+(trip[2] or "")+"的"+trip[1])
    if kind=="volume":
        switch = re.fullmatch(r"(?:换成|换作|改用)([\u4e00-\u9fff]{2,6})的(大|小)(壶|桶|瓶|罐|箱)[，,] *"
                              r"(?:装了|装有|能装|盛了) *# @",shape)
        if switch and _noun(switch[1]):
            vessel = switch[2]+switch[3]
            material = re.search(r"(?:升|加仑) *(水|牛奶|油|果汁|茶)(?=[，,。；;]|$)",origin)
            if material:
                return (vessel,vessel+"里的"+material[1])
            return (vessel,)
    return ()


def measured_names(shape, kind, origin=""):
    """Return complete subject references licensed by a single measurement."""
    shape = shape.lower().strip().removesuffix("呢").strip()
    if not re.fullmatch(r"[^#@]+# @[^#@]*",shape):
        return ()
    variants = _alternatives(shape,kind,origin)
    if variants:
        return variants
    if not shape.isascii():
        names = _activity_names(shape,kind,origin)
        if names:
            return names
    left, right = shape.split("# @")
    if kind=="mass":
        package = _package_names(shape,origin)
        if package:
            return package
        bag = re.fullmatch(r"(?:换成|改成|换作|改用)([\u4e00-\u9fff]{2,6})用的 *# @ *(大|小)(袋|盒|包|罐)",shape)
        item = re.search(r"(?:袋|包|盒|罐)(面粉|白糖|食盐|砂糖|大米|茶叶)(?=[零〇一二三四五六七八九十两0-9重净])",origin)
        if bag and item and _noun(bag[1]):
            return (bag[2]+bag[3]+item[1],)
    if kind=="energy" and re.fullmatch(r"it (?:used|produced|generated|consumed) # @ (?:during|at|for) "
            r"(?:the |our |my )?(?:practice|exhibition|show|rehearsal|event|concert|test|performance)",shape):
        verb = left.split()[1]
        if re.search(r"\b"+verb+r"\b",origin,re.I):
            return ("it",)
    if kind=="speed":
        if re.fullmatch(_PREFIX+r"(?:finishing|starting|cruising|running|cycling|driving|top) speed (?:is|was|were) # @",shape):
            return (re.sub(r"^(?:the|this|our|my|a) ","",left.strip().rsplit(" ",1)[0]),)
        if re.fullmatch(_PREFIX+r"(?:runner|cyclist|driver|car|bike|train|truck) (?:goes|went|does) # @",shape):
            return (left.strip().rsplit(" ",1)[0],)
        if re.fullmatch(r"(?:去|到|到了|上|进入|驶上|经过)(?:大道|公路|大路|隧道|桥上|直道|高速|山路|赛道|主路)(?:上|时|后)? *# @",shape):
            return (left.strip(),)
    if kind=="temperature" and re.fullmatch(_PREFIX+r"(?:rise|drop|increase|decrease|change) "
            r"(?:during|after|before) (?:the |our )?(?:practice|rehearsal|show|training|event|class|run) "
            r"(?:is|was|were) # @",shape):
        return (left.strip().rsplit(" ",1)[0],)
    if kind=="volume" and not right:
        vessel = re.fullmatch(r"([\u4e00-\u9fff]{2,5})用的(大|小)?(桶|瓶|罐|壶|箱)(?:标称|容量为|容积为|标称容量为) *",left)
        if vessel and _noun(vessel[1]):
            return (vessel[1]+vessel[3],)
        if re.fullmatch(r"(?:水量|油量|容量|体积|容积)(?:增加到|减少到|变成|改为|变为) *",left):
            return (left[:2],)
    if kind=="length" and re.fullmatch(r"(?:路线|路程|距离|里程|全长|长度)(?:变成|改成|改为|变为) *# @",shape):
        return (left[:2],)
    if kind=="length" and not right:
        classifier = re.fullmatch(r"([\u4e00-\u9fff]{2,6}?)[那这](根|条|块)(?:要是|如果|若)(?:长|宽|高|厚) *",left)
        if classifier and _noun(classifier[1]):
            heads = {"根":("梁","杆","柱","绳","线"),"条":("线","绳","带","路"),"块":("板","布","砖")}
            nouns = [noun for noun in heads[classifier[2]]
                     if re.search(noun+r"(?:的)?(?:长|宽|高|厚)",origin)]
            if len(nouns)==1:
                return (classifier[1]+"这"+classifier[2]+nouns[0],)
    if kind=="mass" and not right:
        qualified = re.fullmatch(_PREFIX+r"((?:larger|smaller|heavier|lighter) ([a-z]+)) weighs? ",left)
        if qualified and _noun(qualified[2]) and re.search(r"\b"+re.escape(qualified[2])+r"\b",origin,re.I):
            return (qualified[1],)
    located = _located_names(shape,kind)
    if located:
        return located
    if kind=="speed" and re.fullmatch(_PREFIX+r"(?:speed|pace|velocity) (?:on|during|for) "
            r"(?:the |my |our )?(?:last |final |first |second |next |downhill |uphill |flat )?(?:lap|ride|run|stretch|leg|segment) "
            r"(?:is|was|were) # @",shape):
        return (left.split(" on ")[0].strip(),)
    # Preserve both the group and the specific route or track.
    if kind=="length":
        group = re.fullmatch(r"(?:the )?(juniors?|seniors?|beginners?|adults?) (?:take|use|run|ride) "
                             r"(?:a |the )?(loop|route|course|trail|path) (?:measuring|spanning) ",left)
        if group and not right:
            return (group[1].removesuffix("s")+" "+group[2],)
    if not right or (kind=="length" and re.fullmatch(r" (?:tall|high|wide|long|deep|thick)",right)):
        subject = observation(left,right,kind)
        if subject:
            name = subject[0]
            # Finite weight assertions are handled by the existing subject
            # and colour checks. A participle needs a qualified object.
            if kind=="mass" and name.isascii() and (subject[1]!="weighing" or " " not in name):
                return ()
            # Preserve identifying modifiers when a connector or possessive
            # is omitted. A shortened reference cannot introduce new words.
            local = name.removeprefix("他家").removeprefix("我家")
            names = [name]
            if kind=="pressure" and name.endswith("另一块压力表"):
                names.append(name.replace("压力表","表"))
            if kind=="volume":
                liquid = re.fullmatch(r"(?:接|装|盛)(雨水|清水|热水|茶水|牛奶|果汁)的(?:水)?(杯|瓶|壶|桶)子?",name)
                if liquid:
                    names.append("这"+liquid[2]+liquid[1])
            if kind=="duration" and subject[1] in ("响了","持续响了","响","持续响"):
                names.append(name+"这次响的")
            if kind=="pressure" and name.endswith(("打完气后","充完气后","充气后","打气后")):
                names.append(name[:-1])
            if kind=="duration" and name.endswith("模式下"):
                names.append(name[:-1])
            if kind=="length" and name.endswith(("的那根","的这根","的那条","的这条")):
                head = re.search(r"(木条|绳子|丝带|横杆|竹竿|管子|铁丝|电缆)(?:的)?长",origin)
                if head:
                    names.append(name[:-3].removeprefix("做")+name[-2:]+head[1])
            if kind in ("mass","volume") and not name.isascii():
                # A material must be in the measured phrase. A water tank
                # alone, for example, does not establish its contents.
                material = (re.search(r"(?:升|加仑)(?:的)?(水|油|牛奶|果汁|茶)(?=[，,。；;]|$)",origin)
                            if kind=="volume" else
                            re.search(r"(?:袋|包|罐|盒|克|斤)(?:黑麦|小麦|玉米|糯米)?(面粉|米粉|粉|糖|盐|茶叶)"
                                      r"(?=重|净重|[，,。；;]|$)",origin))
                if material:
                    names.append(name+"这份"+material[1])
                    if kind=="volume":
                        names.append(name+"用的"+material[1])
                    elif pack:=re.fullmatch(r"[\u4e00-\u9fff]{2,5}用的([大小][袋包盒罐])",name):
                        names.append(pack[1]+material[1])
            if kind=="duration" and name.endswith((" track"," channel")) and subject[1]=="has a delay of":
                names.append(name.rsplit(" ",1)[0]+" delay")
            if kind=="length" and name.endswith(("这段","那段")):
                route = name[:-2].removesuffix("的")
                names.extend((route+"这段","这段"+route))
            if kind=="length" and re.fullmatch(r"[\u4e00-\u9fff]{2,6}款(?:背带|腰带|绳子|丝带|木板|桌面)",name):
                names.append(name.replace("款","款的",1))
            if local.count("的")==1:
                names.append(local.replace("上的","的").replace("的",""))
            if kind=="length" and re.search(r"上的(?:杆|桅杆|横杆|栏杆|立柱|绳子)$",local):
                names.append(local.replace("上的","那根"))
            return tuple(names)
    for pattern in _SLOTS.get(kind,()):
        hit = re.fullmatch(pattern,shape)
        if hit and _noun(hit["name"]):
            if kind=="duration" and hit["name"].endswith(("音乐","歌曲","乐曲")):
                return hit["name"],hit["name"][:-2]+"这段"
            return (hit["name"],)
    return ()


_PROPERTY = {
    "length": r"length|distance|height|width|depth|thickness|长度|距离|高度|宽度|厚度",
    "mass": r"mass|weight|重量|质量|领的量|称的量",
    "duration": r"time|duration|length|delay|interval|时间|持续时间|时长|延时|间隔|这次曝光",
    "volume": r"volume|capacity|容积|容量|体积",
    "energy": r"energy|energy use|能量|耗电量|电量",
    "speed": r"speed|velocity|速度|车速",
    "pressure": r"pressure|reading|压力|气压|读数",
    "temperature": r"temperature|温度",
}


def measured_goal(shape, prior, kind, origin=""):
    """Request an output for exactly the object supplying the current input."""
    for name in measured_names(prior,kind,origin):
        if not name:
            continue
        label = re.escape(name)
        prop = _PROPERTY[kind]
        if name.isascii():
            if kind=="volume":
                # A measured ingredient may qualify the output only if it
                # was stated alongside the first volume in this scenario.
                material = re.search(r"\b(?:lit(?:er|re)s?|millilit(?:er|re)s?|gallons?) of "
                                     r"(water|stock|ink|juice|paint|syrup|coffee|milk|oil|broth)\b",origin,re.I)
                if material and re.fullmatch(_PREFIX+label+r" (?:takes?|needs?|uses?|requires?) # @",
                                             prior.lower().removesuffix(" instead")):
                    item = re.escape(material[1])
                    if re.fullmatch(r"(?:how much "+item+r" (?:does|did) (?:the |this )?"+label+
                                    r" (?:take|need|use|require)|(?:express|report|give|show|write) (?:the |this )?"+
                                    label+r"['’]s "+item+r" volume) in @(?: for me| please)?",shape,re.I):
                        return True
            if kind=="length":
                shape = re.sub(r"^for (?:my |our |the )?(?:(?:travel|trail|work|training) )?"
                               r"(?:log|journal|notebook|report|notes), ","",shape,flags=re.I)
            ref = rf"(?:the |this |that |my |our )?{label}(?:['’]s)?(?: (?:{prop}))?"
            if kind=="length" and re.fullmatch(r"how (?:thick|wide|tall|high|long|deep) (?:is|was) "+ref+r" in @",shape,re.I):
                return True
            if kind=="mass" and " in the " in name:
                material,container = map(re.escape,name.split(" in the ",1))
                if re.fullmatch(r"(?:how much "+material+r" is in the "+container+
                                r"|what(?:['’]s| is) the (?:mass|weight) of (?:the )?"+label+r") in @",shape,re.I):
                    return True
            if kind=="duration" and re.fullmatch(r"how many @ long (?:is|was) "+ref,shape,re.I):
                return True
            if kind=="volume" and re.fullmatch(r"how many @ (?:does|did|can) "+ref+r" (?:hold|contain)",shape,re.I):
                return True
            if (kind in ("duration","volume") and re.fullmatch(
                    ("how long" if kind=="duration" else "how big")+r" (?:is|was) "+ref+r" in @",shape,re.I)):
                return True
            if re.fullmatch(r"how (?:does|would|will) "+ref+r" (?:look|read) in @",shape,re.I):
                return True
            question = (r"(?:(?:now|and|instead),? )?(?:what(?:['’]s| is| was)|how (?:can|would|should) i (?:enter|write|record)|"
                        r"(?:(?:can|could|would) you )?(?:please )?(?:give|show|express|report|write|convert)(?: me)?) ")
            if re.fullmatch(question+r"(?:the )?(?:"+prop+r") of (?:the |this |that |my |our )?"+label+
                            r" (?:in|as|to|into) @",shape,re.I):
                return True
            if re.fullmatch(question+ref+r" (?:in|as|to|into) @(?: instead| please| this time| too| for me)?",shape,re.I):
                return True
            if re.fullmatch(r"(?:and )?how many @ (?:is|was|would) "+ref+r"(?: be)?(?: instead)?",shape,re.I):
                return True
            if kind=="mass" and re.fullmatch(r"what (?:would|does) "+ref+r" weigh in @",shape,re.I):
                return True
        else:
            ref = rf"(?:请|麻烦)?(?:再|那)?(?:把|将)?(?:这条|那条|这根|那根)?{label}(?:刚才|这个)?(?:的?(?:{prop}))?"
            extra = {"duration":"|有多久|有多长","length":"|有多长|标多长"}.get(kind,"")
            if kind=="length" and re.fullmatch(r"(?:刚才说的|刚刚的|上面说的)?(?:那段|这段)"+label+
                                                r"[，,] *(?:换成|换算成|用) *@(?:有多长|是多少)",shape):
                return True
            if kind=="length" and re.fullmatch(ref+r"长多少 *@",shape):
                return True
            if re.fullmatch(ref+r"(?:再|改)?(?:换成|换算成|写成|折成|转成|用|按|以|是多少|合多少|等于多少) *@(?:表示|算|量|写|记|计)?"
                            +rf"(?:是多少|怎么记|怎么写|怎么表示|怎么说|怎么标|报给我|多少{extra})?(?:呢|吗|吧)?",shape):
                return True
    return False


def contents(fragment, kind):
    """Account for one substance after the source, before a sentence break."""
    if kind not in ("mass","volume"):
        return None
    match = re.fullmatch(r" of ([a-z]+(?: [a-z]+)?)([.,] .+)",fragment,re.I)
    if match and _noun(match[1]):
        return match[1].lower(),match[2]
    return None


def reference(before, source_shape, kind):
    """Split a target question only around the active, complete name."""
    if source_shape.count("#")!=1:
        return None
    pieces = re.split(r"# *@", source_shape, maxsplit=1)
    if len(pieces)!=2:
        return None
    found = observation(*pieces,kind)
    if not found:
        return None
    name = found[0]
    pattern = re.escape(name)
    if name.isascii():
        pattern = r"\b"+pattern+r"\b"
    hit = re.search(pattern,before,re.I)
    if not hit:
        return None
    return before[:hit.start()],name,before[hit.end():]
