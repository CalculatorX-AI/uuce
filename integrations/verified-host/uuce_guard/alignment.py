"""Independent checks of a proposed measurement against the current user turn.

A candidate chooses the property to test. Only literal occurrences and fields
in a verified binding may supply inputs. Every other word must be accounted
for by a compatible lexical class. Unknown words fail closed.
"""
from dataclasses import replace
from decimal import Decimal
from functools import lru_cache
import re

from .components import TERMS, _compile
from .continuation import _parts
from .evidence import _CONFLICT, conflicting_property
from .fields import Fields
from .intent import (_DECLARED, _DELTA, _FALL, _NEGATIVE, _POINT, _RISE,
                     _UNRELIABLE, bind_fields)
from .mentions import mentions
from .referents import OPENER
from .scenario import _DIMENSIONS, _measurement, _transition
from .specifications import output_clause, repeated_display, specification
from .subjects import (contents, fronted_topic, matches_location, measured_goal,
                       measured_names, observation, qualified_reading, reference)
from .trials import _OBJECT, _ZH_PROPERTY

# Independent atoms, not utterance templates. Objects contribute identity,
# predicates contribute the physical property, and only a question or a
# directive can establish an output. Function words establish none of them.
_LEXICON = {
    "length": (
        "trace traced covered cover run ran ride rode cycled bike biked drive drove walk walked hiked "
        "cut measured measures measure spans stretches covers long wide high tall deep thick",
        "走 走过 走完 行驶 骑 骑行 开 跑 跑完 游 绕 剪 量 量出 测得 全长 长 宽 厚 高",
        "course lane stretch commute route sidewalk road bridge spool ribbon string cable board sheet path "
        "garden canal river strip bench lap loop circuit trail track wire line rope paper film fabric "
        "walkway footpath shortcut detour stretch waterfront riverside lakeside footbridge ride outing",
        "跑道 路 路线 路程 里程 步道 公路 车道 小径 步行道 山路 路段 段路 全程 回程 去程 单程 往返 来回 "
        "纸 纸张 纸条 绳 细绳 线 绳子 布 带 彩带 丝带 木板 布料 桌子 长度 距离 "
        "小路 近路 远路 小道 栈道 赛道 绿道 环线 环道 山道 支线 隧道 桥 大桥 全长 骑程"),
    "mass": (
        "weigh weighed weighs weighing pack packed measure measured",
        "称 称出 称重 过秤 重 净重 称得 称取",
        "flour sugar beans tea dough coffee fruit sand clay salt oats rice powder sample paint water "
        "bread mix jar tin box packet parcel ingredient cake apples bottle book stone stones luggage bag bowl "
        "yarn wool thread cotton fabric scarf sweater skein spool knitting rope roll butter pasta batch",
        "豆子 茶叶 糖 面粉 面包 面团 咖啡 茶 咖啡豆 糖粉 米粉 盐 沙子 土 豆 黄油 包裹 行李 面糊 材料 食材 水 苹果 "
        "吐司 饼干 蛋糕 白糖 砂糖 奶粉 鸡蛋 大米 馅料 意面 毛线 棉线 围巾 毛衣 纱线 样品 小包 背包 快递 箱子"),
    "volume": (
        "hold holds held fill filled pour poured contains contain contained need needs used use uses add added water watered",
        "装 盛 容纳 倒 倒入 喝 喝掉 加 注入 装入 装满 需要 用 用掉 装有 浇 浇水 有 装下",
        "water paint milk oil coffee tea syrup juice broth jug jar bottle bucket barrel kettle pitcher "
        "cup container vase tank bowl batch recipe pot flower flowers plants herbs mint tub can flask",
        "水 奶 牛奶 油 涂料 清水 果汁 饮料 汤 咖啡 茶 桶 花 水壶 杯子 瓶子 碗 盆 花盆 盆栽 薄荷 植物 花草 花瓶 容器 "
        "茶壶 茶水 红茶 绿茶 奶茶 玻璃壶 暖壶 壶 水杯 杯 饮水机 水桶 水箱 油箱 鱼缸 水缸 罐 水罐 水瓶 水壶 汽水"),
    "duration": (
        "last lasts lasted took takes spent recorded used needs need ran runs played held timed holds pauses paused plays",
        "用 用时 用去 用掉 耗时 费时 持续 播放 放映 播 录 录制 剪 留 留出 预留 花 花费 需要 计时 延时 练 练习 练了 暂停 停留 等 等了",
        "delay loop shot lap clip exercise race sprint workout break segment recording song scene timer "
        "countdown part run jog hike ride walk trip commute pause session track stretch video practice playback "
        "animation frame shot transition title caption demo film movie timer rehearsal class lesson performance",
        "延迟 片段 片头 片尾 片子 动画 剪辑 画面 录音 录像 音频 视频 短片 音乐 训练 休息 热身 放松 比赛 全程 单程 回程 去程 "
        "合奏 独奏 练习 练琴 课程 演奏 彩排 排练 倒计时 等候 计时器 间隔 时长 暂停 镜头 转场 字幕"),
    "speed": (
        "ran rode cycled drove went travelling traveling riding moving running driving jogging going doing "
        "clocked reached maintained travels moves registered travelled traveled hit averaged coast coasts coasted cruise cruises cruised",
        "跑 骑 骑行 开 开到 骑到 跑到 开车 行驶 驾驶 移动 达到 保持",
        "car bike train bus truck runner vehicle bicycle cyclist dashboard speedometer watch road path loop stretch flat section",
        "汽车 自行车 单车 车 车辆 火车 列车 公交车 码表 速度表 跑步机 仪表 车速表 路段 路"),
    "temperature": (
        "set heated cooled warmed cools warms rose fell dropped changed increased decreased warming cooling recorded",
        "调 设 设定 设置 调整 设为 调到 升温 降温 上升 下降 升高 降低 变化 相差 加热 降至 升至",
        "thermostat oven kitchen room thermometer setting fridge sensor studio loft freezer display heater "
        "air water outside temperature weather refrigerator greenhouse cabin balcony porch patio corner attic basement cellar hallway",
        "温度计 温控器 设定值 设置 烤箱 冰箱 室温 天气 气温 水温 室 温度表 加热器"),
    "pressure": (
        "rose dropped increased decreased fell registered measured",
        "测 量 测得 测出 升高 下降 降低",
        "pump pipe tire tyre wheel tank gauge sensor barometer compressor station reading drop rise difference",
        "胎压 气压计 压力表 气压表 大气压 轮胎 气压 传感器 管道 气泵"),
    "energy": (
        "uses used drew draws consumes consumed stored stores generated produced delivered spent supplied recorded",
        "用 用掉 用去 用电 耗电 消耗 存 储存 储能 发电 用电量 充入",
        "power energy battery session device electricity studio equipment lamp motor charger display "
        "appliance light bulb meter heater fan laptop computer projector panel cycle console television TV phone printer monitor",
        "电 电能 电力 电池 电器 电机 电表 台灯 灯 灯泡 风扇 电扇 电脑 空调 风机 设备 充电器 用电量 "
        "电视 电视机 手机 平板 游戏机 投影仪 显示器 音响 烤箱 冰箱 电量 笔记本电脑"),
}

# Keep the modifier and head together. A rain barrel can be mentioned as
# "the barrel" later, but "rain" alone cannot stand for the measured object.
_SUBJECT = {
    "length": (
        r"(?:(?:parking|cycle|canal|park|running|bike|forest|beach|service|return|delivery|river|mountain|scenic|coastal|hiking|walking|training) )?"
        r"(?:lane|path|trail|loop|route|track|ride|drive|course|walk|road|segment|stretch)|"
        r"(?:(?:knitting|bamboo|sewing|wooden|metal|steel|plastic) )?(?:needle|rod|pipe|pole|tube|dowel)|"
        r"(?:布|纸|木|金属|塑料|竹|手工)?(?:书签|尺子|卡片|丝带|纸条|布条|绳子|木条)|"
        r"sash|scarf|cord|chain|rail|plank|ruler|carpet|hallway|driveway|corridor|runway|"
        r"(?:热身|冲刺|加速|慢跑|散步|折返|返程|往返|训练|比赛|骑行|跑步|爬坡|下坡|上坡)(?:路段|路线|段|道|程)"),
    "duration": (
        r"(?:(?:choir|piano|guitar|dance|band|team|swim|tennis|football|music|school|dress|final|opening|evening) )?"
        r"(?:practice|rehearsal|lesson|class|session|performance|workout|training)|"
        r"(?:(?:bus|train|driving|ferry|flight|coffee|lunch|morning|evening|video|audio) )?"
        r"(?:trip|commute|wait|delay|break|ride|pause|stop|recording|intermission)|"
        r"(?:(?:opening|closing|background|intro|theme|credits) )?(?:music|song|sequence|scene|credits)|"
        r"(?:相册|片头|片尾|开场|结尾|背景|转场|开头)(?:动画|音乐|画面|镜头|字幕|视频)|"
        r"talk|lecture|meeting|film|movie|concert|podcast|interview|"
        r"电影|影片|讲座|会议|课程|表演|演出|午休|间歇|开头|结尾|空白|静音|前奏|间奏|等待|等车|休息时间"),
    "mass": (
        r"(?:(?:gift|shipping|storage|travel|moving|sample|coffee|tea|lunch|paper|cardboard|small|large|padded|sealed|packed|wooden|metal|plastic) )?"
        r"(?:box|bag|parcel|package|sack|tin|container|case|suitcase|backpack|envelope|crate|jar)|"
        r"(?:花|红|绿|白|乌龙|茉莉花|普洱|散装)茶(?:叶)?|(?:这|那)团面|"
        r"(?:小麦|玉米|可可|抹茶|杏仁|奶|黄豆|糯米|芝麻|咖啡|面|蛋白|椰子)粉|"
        r"椰蓉|椰丝|酵母|奶油|燕麦|葡萄干|花生|坚果|核桃|食盐|巧克力|水果|蔬菜|大豆|背包|纸箱|礼盒"),
    "volume": (
        r"(?:(?:rain|rainwater|water|milk|coffee|tea|fuel|garden|measuring|mixing|camping|travel|storage|glass|plastic) )?"
        r"(?:barrel|bottle|canister|pitcher|jug|tank|mug|cup|flask|jar|kettle|bowl|cooler|bucket|pot|vase|tub)|"
        r"(?:(?:小|大|中号|小号|大号|便携)(?:桶|水桶|杯子|水杯|壶|水壶|水瓶|瓶子|水箱)|"
        r"(?:洒水|喷|浇水|保温|茶|水|冷水|咖啡|玻璃|旅行)壶|(?:储水|饮水|冷水|雨水|塑料|木|铁|油|水)桶|"
        r"(?:保温|玻璃|量|咖啡|茶|水|果汁)杯|水缸|储罐|水槽|水池|鱼缸|饮水桶)"),
    "speed": r"环路|环道|大路|高速公路|直道|坡道|赛道|主路|高速|路口|快车道|弯道|直线段|公路|绿道",
    "energy": r"扬声器|音箱|收音机|电视机|游戏机|洗衣机|投影机|热水器|冰柜|电饭锅|照明灯|落地灯|壁灯|吊灯|"
              r"speaker|console|monitor|television|dryer|washer|fridge|freezer|oven|kettle|printer|appliance",
}

# A background supplies neither a quantity nor the command to convert it.
# Limit it to activities with compatible measurements. Keep all matched
# words for identity checks on later turns (including time and place).
_ACTIVITY = {
    "mass": r"烘焙|烘烤|烤制|烘培|做饭|备料|备餐|和面|揉面|做|烤|烹饪|料理|手工|编织|打包|寄件|寄快递|baking|cooking|packing|knitting",
    "volume": r"冷泡|冲泡|泡茶|泡|煮|烘焙|烹饪|调制|浇花|浇水|装水|园艺|露营|野餐|露营用|camping|picnic|gardening|watering",
    "duration": r"练琴|弹琴|弹钢琴|合奏|独奏|练歌|演奏|排练|练习|彩排|录歌|上课|午休|午睡|等车|通勤|阅读|看书|休息",
    "energy": r"(?:看|放|播放)(?:电视|电影|视频|动画|投影)|(?:听|放|播放)(?:音乐|歌|唱片)|(?:打|玩)(?:游戏|电玩)|上网|办公|充电|照明|做饭|洗衣|gaming|streaming",
    "pressure": r"气象|天气|观测|测压|监测",
}
_SETTING = (
    r"客厅|卧室|书房|餐厅|厨房|教室|办公室|走廊|庭院|院子|楼顶|户外|野餐|露营|车库|室内|室外|花园|"
    r"河畔|河堤|湖畔|公园|操场|街区|平路|下坡|上坡|坡道|回家|出门|出发|途中|路途|返程|去程|回程|"
    r"patio|porch|corner|floor|living room|classroom|bedroom|hallway|sunny|shaded|outdoor|indoor|"
    r"campsite|campground|summit|valley|hilltop|mountain|harbour|harbor|airport|rooftop|海面|山顶|山脚|谷底|营地|机场|海滩|屋顶|"
    r"downhill|uphill|riverside|lakeside|flat|return|outbound|homeward|outward"
)
_MEASURE = r"record(?:s|ed)?|log(?:s|ged)?|show(?:s|ed)?|display(?:s|ed)?|read(?:s)?|indicate(?:s|d)?|report(?:s|ed)?|register(?:s|ed)?|记录|记下|记|读到|读出|读数|测到|测量|显示|测出|测得|标明|标着|标注"
_DIRECT = r"convert|express|give|report|tell|show|write|record|put|enter|note|list|state|translate|display|换算为|换算成|换成|换算|改成|改用|换作|转为|转成|转到|写成|记成|表示|折合|写作|填写|填入|标成|标出|记为|算成"
_QUESTION = r"how|what(?:['’]s)?|多少|几|怎么算|怎么写|怎么记|怎么填|怎么表示|如何表示|怎么说|该填|该写|该记|怎么换算|是多少|该是多少|怎么报"
_LINK = r"to|in|into|as|using|用|以|按|为|到|是|等于|相当于|对应|合|有|成|算|换成|换算成"
_COUPLER = r"is|was|were|are|be|has|have|had|came to|comes to|是|为|有|达到|等于|显示为"
_CONTEXT = (
    r"{dayPart}|{route}|{station}|{screen}|{color}|{wood}|"
    r"now|next|today|yesterday|tomorrow|earlier|last|morning|evening|night|afternoon|"
    r"weekend|weekday|monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
    r"(?:雨|雪|晴|阴|雾|风|春|夏|秋|冬)天|"
    r"早晨|傍晚|今早|今晚|上午|下午|周末|[上这下]周|(?:周|星期)[一二三四五六日天]|下次|这次|那次|上次|这回|下回|"
    r"当时|现在|实际|这次的|下次的|刚才|后来|随后|当日|当晚|早上|今天|昨天|明天|中午|白天|夜间|"
    r"雨后|雨前|清晨|凌晨|午后|次日|傍晚|晚上|昨晚|早饭后|晚饭后|课后|下课后|平时|刚才|这次|今天早上|"
    r"this time|just|exactly|actual|current|final|initial|closing|opening|new|fresh|second|third|"
    r"第一个|下一个|新的|另一个|新|原来|刚刚|一共|全程|总共|只|再|又|已经|正好|一圈|一趟|{timeOfDay}")
_PLACE = (
    r"park|school|work|office|home|store|shop|trip|field|river|lake|trail|road|bridge|track|path|"
    r"outdoors|outside|indoors|inside|hill|beach|coast|forest|pool|city|village|garden|orchard|garage|station|"
    r"room|table|desk|shelf|bench|gate|kitchen|workshop|studio|balcony|window|door|wall|loft|"
    r"家|公园|学校|公司|小区|办公室|图书馆|车站|操场|河边|海边|湖边|沿湖|沿河|山上|郊外|路上|书桌|"
    r"桌面|屋里|温室|家里|室外|室内|外面|楼下|门口|窗台|阳台|工作室|健身房|跑道|路边|目的地|桥上|桥下|走廊")
_MOTION = r"{activity}|骑|跑|开|走|驾驶|骑行|步行|行驶|running|driving|riding|cycling|walking|biking|jogging|swimming|hiking"
_RECORD = (
    r"notebook|notes|schedule|log|diary|journal|chart|weather|record|app|timer|display|gauge|sensor|"
    r"recorder|tracker|computer|label|sheet|report|form|table|spreadsheet|calendar|recipe|project|counter|"
    r"抄|看|写|做|填|读|测|记录表|日志|日记|表格|笔记|记录本|表|天气预报|天气|数据|标签|报告|"
    r"电子秤|仪表|表盘|传感器|屏幕|手表|手环|数值|数据|日程|读数|本子|配方|计划|软件|输入|输入值|"
    r"日记|课|课堂|笔记本|计时器|日志|清单|记录单|登记表|日报|面板|食谱|菜谱")
_GLUE = (
    r"i|we|you|my|mine|us|me|our|your|it|its|this|that|a|an|the|that['’]s|it['’]s|please|"
    r"would|should|can|could|will|do|does|did|am|were|was|much|many|long|fast|heavy|far|big|"
    r"on|of|at|for|from|with|by|down|out|up|while|during|when|near|through|along|"
    r"across|past|there|go|look|take|back|again|also|too|then|result|"
    r"我|我们|这|那|你|把|将|给|请|帮|一下|麻烦|帮忙|它|个|些|这个|那个|条|根|块|支|只|杯子|"
    r"瓶|袋|段|份|趟|圈|次|部|场|节|车|里|中|外|前|后|上|下|时|的时候|期间|的|地|得|了|着|过|"
    r"在|从|去|到|往|经过|沿着|沿|回|回来|开到|换到|移到|挪到|换个|换一个|对|做|要|该|能|可以|应该|呢|吗|呀|吧|啊|来|"
    r"这样|那么|这个数|这个数值|这段|那段|那条|这条|这里|那里|再|也|还是|就|实际|读|写|记|填|算|单位")


_CONDITION = re.compile(r"^(?:what (?:would|will) i (?:get|write|enter) if |"
                        r"(?:and )?(?:(?:what|how) about |for (?=[a-z ]+ of #)))",re.I)
_FOLLOWUP_END = re.compile(r"(?: instead)?(?:[,;.] (?:how much|what) (?:would|will) (?:that|it) be)?$",re.I)
_REVERSE = re.compile(r"^(?:(?:方向|换算方向)?反过来|反向|倒过来|反着(?:算)?|going the other way|in reverse|"
                      r"the other way (?:around|round)|flip (?:it|that) (?:around|round)(?: for me)?) *[，,.:] *",re.I)
_INSTEAD = re.compile(r"^(?:instead,? (?=(?:please )?convert )|and (?=what(?:['’]s| is) ))",re.I)
_TARGET_WORDS = re.compile(r"\b(?:convert|express|give|put|write|record|what|how|show|report|enter|tell|get)\b|"
                           r"换算|换成|改用|改成|折合|折成|表示|记成|转成|写成|转为|多少|几|怎么|如何",re.I)
_TARGET_TAIL = re.compile(r"(?:please|too|as well|instead|呢|吗|呀|吧|是多少|怎么写|怎么记|怎么填|怎么表示|怎么算|表示(?:呢|吗)?|写|记|算|"
                          r"(?:表示|写|算)(?:是多少|呢)|(?:is|are|was|were|would) (?:it|that|this|they)(?: be)?)?",re.I)
_DELTA_CUE = re.compile(r"\b(?:warm|cool)(?:ed|s)(?: up| down)? by\b|温度变化幅度",re.I)
_WHITESPACE = re.compile(r"[\s.,，。?!？！]+")
_BOUNDARY = re.compile(r"[,.，。?!？！] *")
_MARK = re.compile(r"[a-zA-Z]")
# A source fact and a requested output are different clauses. Don't remove
# conjunctions except the opener before a complete, explicit new request.
_LIMIT = re.compile(
    r"\b(?:or|almost|minimum|maximum|at most|at least|less|more|within|nearly|about|roughly|"
    r"either|rough|estimated|around|supposedly|apparently|incorrect|invalid|maybe|perhaps|"
    r"old|former|previous|earlier|past reading|wrong|erroneous|unconfirmed|other|remaining|several|both|per|"
    r"smaller|longer|shorter|lighter|larger|heavier|wider|narrower|lower|higher)\b|"
    r"多于|少于|接近|将近|不到|不|没|将要|最[高低多少]|低于|高于|以上|以下|好像|差不多|"
    r"之外|以外|疑似|若非|或者|还是|以往|原来|先前|之前|上个|上次|起码|多[一二三四五六七八九十]|待定",re.I)


def _alternatives(words):
    return "|".join(re.escape(w) for w in sorted(set(words.split()),key=lambda w:(-len(w),w)))


@lru_cache(maxsize=len(_LEXICON))
def _rules(kind):
    en,zh,nouns,items = _LEXICON[kind]
    terms = TERMS[kind]
    groups = {
        "property": terms["property"].pattern+"|"+_ZH_PROPERTY[kind].pattern,
        "object": _alternatives(nouns+" "+items)+"|"+terms["item"].pattern+"|"+_OBJECT[kind].pattern,
        "verb": _alternatives(en+" "+zh),
        "read": _MEASURE,
        "location": _SETTING+"|"+_PLACE,
        "time": _CONTEXT,
        "record": _RECORD,
        "question": _QUESTION,
        "directive": _DIRECT,
        "link": _LINK,
        "copula": _COUPLER,
        "glue": _GLUE,
    }
    activity = _ACTIVITY.get(kind)
    if kind in ("length","duration","speed"):
        groups["activity"] = _MOTION + (("|"+activity) if activity else "")
    elif activity:
        groups["activity"] = activity
    if kind=="length":
        groups["switch"] = r"换条|换一条|改走|改骑|换成走"
        groups["property"] = r"diameter|直径|span|"+groups["property"]
    elif kind in ("mass","volume"):
        groups["switch"] = r"改做|改用|改烤|改装"
        if kind=="mass":
            groups["property"] = "分量|"+groups["property"]
    elif kind=="energy":
        groups["glue"] = r"盏|台|部|"+groups["glue"]
        groups["question"] = r"(?:does|did) (?:it|that) use|"+_QUESTION
    elif kind=="temperature":
        groups["question"] = r"how (?:large|big|great)|"+groups["question"]
        groups["property"] = r"rise|drop|increase|decrease|"+groups["property"]
    groups["directive"] = r"折成|(?:can|could|may) i (?:have|get)|"+groups["directive"]
    if kind in _SUBJECT:
        groups["object"] = _SUBJECT[kind]+"|"+groups["object"]
    if kind=="speed":
        groups["glue"] = r"i['’]m|we['’]re|"+_GLUE
    # Only reviewed components are compiled, never a word from the candidate.
    return [(category,_compile("(?:"+pattern+r")(?![a-z])")) for category,pattern in groups.items()]


def _tokens(fragment,kind):
    """Longest match with all applicable roles retained on ties."""
    groups, at = [], 0
    while at<len(fragment):
        spaces = _WHITESPACE.match(fragment,at)
        if spaces:
            at=spaces.end()
            continue
        if fragment[at:at+2] in ("'s","’s") and at and _MARK.match(fragment[at-1]):
            at+=2
            continue
        found = [(match.end(),role) for role,pattern in _rules(kind)
                 if (match:=pattern.match(fragment,at)) and match.end()>at]
        if not found:
            return None
        end = max(length for length,_ in found)
        groups.append((fragment[at:end].lower().strip(),{r for length,r in found if length==end}))
        at=end
    return groups


def _roles(tokens):
    return set().union(*(categories for _,categories in tokens))


def _labels(tokens):
    return {word for word,roles in tokens if roles & {"object","location","time","activity"}
            and word not in ("读数","reading","这次","那次","现在","today","now","just","next")}


def _entities(tokens):
    return {w for w,roles in tokens if "object" in roles and "property" not in roles}


def _same_measurement(chunks,parts,kind,leading):
    """Keep contents beside their measurement, separate from the question.

    An explicit question about a second object does not inherit the
    measured object's number. An additional sentence cannot disappear
    into an optional modifier.
    """
    before,between,after=parts
    if leading:
        return not _BOUNDARY.search(chunks[2]) and not _roles(after) & {"question","directive","read"}
    middle = _BOUNDARY.split(chunks[1])
    if len(middle)>2:
        return False
    if len(middle)==2:
        if between and "material" in between[0][1]:
            tail,goal = between[:1],between[1:]
        else:
            tail,goal = (_tokens(s,kind) for s in middle)
        if not goal or tail is None:
            return False
    else:
        split = next((i for i,(_,r) in enumerate(between)
                      if r & {"question","directive","link"}),len(between))
        tail,goal = between[:split],between[split:]
    if _roles(tail) & {"read","directive","question","copula"}:
        return False
    # A display can report the duration without being the measured event.
    if kind=="duration" and re.match(r"^(?:计时器|秒表|手表|剪辑软件|播放器|编辑器)(?:上|里)(?:该|应|要|会)?(?:是多少|显示)",middle[-1]):
        if goal and goal[0][0] in ("计时器","秒表","手表","剪辑","播放器","编辑器"):
            goal = goal[1:]
    if _entities(goal)-_entities(before+tail):
        return False
    if any("read" in roles and "directive" not in roles for _,roles in goal):
        return False
    if any("verb" in r and not r & {"link","directive","object","property"} for _,r in goal):
        return False
    return True


def _valid_role(shape, kind, previous):
    if kind!="temperature":
        return "scalar"
    delta = bool(_DELTA.search(shape) or _DELTA_CUE.search(shape))
    point = bool(_POINT.search(shape) or re.search(
        r"\bsetting\b|调至|设为|设定|温度是|气温为|读到(?:的温度是)? *# *@",shape,re.I))
    if (delta and point) or (_RISE.search(shape) and _FALL.search(shape)):
        return None
    if delta or point:
        return "interval" if delta else "point"
    if (previous and previous.role=="point" and
            re.search(r"(?:显示|示数|读数|测到|测得|测出|读到|水温|室温|气温)(?:为|是|成了)? *# *@|(?:displayed|shows?) # @",shape,re.I)):
        return "point"
    return previous.role if previous and re.search(r"温度|气温|temperature",shape,re.I) else None


def _agrees(shape,kind):
    if (_NEGATIVE.search(shape) or _CONFLICT.search(shape) or _LIMIT.search(shape)
            or conflicting_property(shape,kind)):
        return False
    if _RISE.search(shape) and _FALL.search(shape):
        return False
    # A pressure drop is not a temperature change. Never erase an explicit
    # conflicting physical quantity while resolving this shared noun.
    physical = re.sub(r"\b(?:drop|rise|difference)\b","",shape,flags=re.I) if kind=="pressure" else shape
    if any(k!=kind and p.search(physical) for k,p in _DECLARED.items()):
        return False
    if kind!="length" and re.search(r"\b(?:tall|deep|wide|thick)\b|长度|宽度|高度|距离",shape,re.I):
        return False
    if kind!="temperature" and re.search(r"(?:升温|降温|温差|读数相差)|\b(?:warmed|cooled)\b",shape,re.I):
        return False
    return True


def _bound_fields(previous,text,value,units,role):
    """Construct the execution inputs solely from source literals and owner state."""
    if role is None:
        return None
    if previous:
        change = _transition(previous,value,units,role)
        if not change:
            return None
        intent,method = change
    else:
        fields = Fields(value, units[0][1], units[1][1], units[0][0], role)
        intent,method = bind_fields(fields,validate=True),"request"
    if intent.status!="READY":
        return None
    return replace(intent,aligned=True,literals=mentions(text,Fields(*intent.quantity))), method


def _referenced(word, last, kind):
    # A measurement label can be nominalized on a later turn. Limit aliases
    # to the same observation, never to a different measured object.
    if kind=="mass" and word in ("这团面","那团面"):
        return bool(re.search(r"面团|[这那]团面",last))
    if not word.isascii():
        # An article is not an identifying modifier. Preserve size,
        # material and colour when checking the active subject.
        word = re.sub(r"^(?:这个|那个|这只|那只|这条|那条)(?=.)","",word)
    if kind=="duration":
        if word=="练习" and re.search(r"练琴|练习|合奏|独奏|练[一二三四五六七八九十0-9]",last):
            return True
        if word=="pause" and re.search(r"\b(?:pauses?|paused|holds? for|held for)\b",last,re.I):
            return True
    return re.search(r"\b"+re.escape(word)+r"\b",last,re.I) if word.isascii() else word in last


def _target(previous,text,shape,units,last):
    if (len(units)!=1 or units[0][1] in (previous.source,previous.target)
            or not (_TARGET_WORDS.search(shape) or re.search(r"用 *@算呢$|^could i have ",shape,re.I))):
        return None
    kind = previous.kind
    before,after = shape.split("@")
    tokens = _tokens(before,kind)
    if tokens is None:
        # Only the name from a previous measured subject can fill this
        # slot. All surrounding words still need independent analysis.
        prior,_,_ = _parts(OPENER.sub("",last,count=1))
        match = reference(before,prior,kind)
        if match:
            prefix,name,suffix = match
            if name.isascii():
                suffix = re.sub(r"^['’]s\b","",suffix)
            left,right = _tokens(prefix,kind),_tokens(suffix,kind)
            if (left is not None and right is not None and not _labels(left+right)
                    and not (_roles(left+right) & {"switch","activity"})):
                tokens = left+[(name,{"object"})]+right
    if not tokens or not _TARGET_TAIL.fullmatch(after.strip()):
        return None
    words = _labels(tokens) - {w for w,r in tokens if "property" in r or w=="全长"}
    if not words or not _roles(tokens) & {"question","directive","link"}:
        return None
    # Do not accept a new subject, including a time or colour modifier.
    body = _observation_body(_parts(last)[0])
    if not matches_location(before,body,kind) or not all(_referenced(w,last,kind) for w in words):
        return None
    # A known head noun alone cannot discard the time qualifier of the
    # active event, even when the generic lexicon can tokenize the noun.
    if kind=="duration":
        names = measured_names(body,kind)
        for name in names:
            if (re.match(r"(?:morning|afternoon|evening|night|weekend) ",name)
                    and name.split()[-1] in words and name not in before.lower()):
                return None
    if re.search(r"(?:\b(?:new|next|instead|another|different|other)\b|另|改为|换个)",before,re.I):
        return None
    for index,(word,roles) in enumerate(tokens):
        if word=="用" and index==len(tokens)-1:
            continue
        if not roles & {"verb","read"} or roles & {"object","property","directive"}:
            continue
        if word in ("long","fast","heavy","wide","high","tall","thick","deep") and index and tokens[index-1][0]=="how":
            continue
        if word in ("用","记","记录","称","测") and index+1<len(tokens) and tokens[index+1][0]=="的":
            continue
        return None
    if kind=="temperature" and _valid_role(shape,kind,previous)!=previous.role:
        return None
    return _bound_fields(previous,text,previous.value,[(kind,previous.source),units[0]],previous.role)


def _nominal(tokens, tail, shape, kind, last):
    """One measured noun phrase, with the amount before or after the head."""
    if re.fullmatch(r"[a-z ]+ of # @",shape,re.I):
        # A typed event can carry its own duration, e.g. a pause of 5 s.
        # A generic noun, another instruction or a second head cannot.
        core = tokens[1:] if tokens and tokens[0][0] in ("a","an","the") else tokens
        return (len(core)==2 and core[-1][0]=="of" and core[0][0] in _entities(core)
                and _referenced(core[0][0],last,kind))
    if kind=="length" and re.fullmatch(r"(?:改走|改骑|换成走).+的 *# *@(?:呢|吗)?",shape):
        return bool(_labels(tokens)) and all(
            w=="的" or r & {"switch","location","object"} for w,r in tokens)
    if kind not in ("mass","length","volume","duration"):
        return False
    if re.fullmatch(r"(?:是|为|改成|换成|改用|换用|换作|变成) *# *@ *的?[\u4e00-\u9fff]+",shape):
        nouns = tail[1:] if tail and tail[0][0]=="的" else tail
        if nouns and nouns[-1][0] in ("呢","吗"):
            nouns = nouns[:-1]
    elif re.fullmatch(r"(?:it(?:['’]s| is| were)|we use|i use) (?:an? )?# @ (?:of )?[a-z ]+",shape,re.I):
        nouns = tail[1:] if tail and tail[0][0]=="of" else tail
    else:
        return False
    if len(nouns)!=1:
        return False
    word,roles = nouns[0]
    if "object" not in roles or roles & {"property","directive","record"}:
        return False
    if word.isascii() and not _referenced(word,last,kind):
        return False
    if kind=="length" and not _referenced(word,last,kind):
        if any(axis.search(last) and not axis.search("length") for axis in _DIMENSIONS):
            return False
        if re.search(r"直径|\bdiameter\b",last,re.I):
            return False
    return True


def _source(tokens,shape,kind,last,previous):
    groups = _roles(tokens)
    if "measured_subject" in groups:
        return True
    if (kind=="temperature" and re.fullmatch(
            r"how (?:large|big|great) (?:is|was) (?:a |an |the )?(?:rise|drop|increase|decrease) of",
            shape.partition("#")[0].strip(),re.I)):
        return True
    # Duration/length can be observations of the same activity. The
    # literal source unit decides between them, never the activity alone.
    claim = groups & {"verb","read"} or "copula" in groups and groups & {"property","object","record","activity"}
    if not claim:
        return False
    if previous and len(tokens)==1 and tokens[0][0]=="有":
        return kind=="volume" and bool(re.search(r"有|装|容量|体积",last))
    if previous and re.match(r"^(?:it\b|它)",shape,re.I):
        cue = shape.partition("#")[0].strip()
        return bool(_measurement(cue,last,kind,previous.role))
    if previous and kind=="mass" and re.search(r"[a-z]",shape,re.I):
        objects = {w for w,r in tokens if "object" in r}
        # A new package with an explicit weight has its own source fact.
        # An adjective, a pronoun or an object-only question does not.
        if len(objects)==1:
            subject, = objects
            if (" " in subject and re.fullmatch(_SUBJECT[kind],subject,re.I) and
                    re.fullmatch(r"(?:(?:my|the|our|this|a) )?"+re.escape(subject)+r" weighs?",
                                 shape.partition("#")[0].strip(),re.I)):
                return True
        if objects and not any(re.search(r"\b"+re.escape(w)+r"\b",last,re.I) for w in objects):
            return False
    return True


def _requested(before,between,after,leading):
    # Require a destination cue on the correct side of the reading.
    if leading:
        return bool(re.search(r"\bhow (?:many|much|long|far|fast|heavy)\b|多少|几",before,re.I)
                    and re.search(r"\b(?:is|are|would|were|does|do|for|in)\b|等于|相当于|合",between,re.I))
    if not _TARGET_WORDS.search(between+" "+after):
        return bool(_TARGET_WORDS.search(before)
                    and re.fullmatch(r"\s*(?:to|in|as|into)\s*",between,re.I))
    return bool(re.search(r"\b(?:in|to|into|as|how many|how much|using|of)\s*$|"
                          r"(?:换成|换算成|转成|为|按|以|用|写成|记成|多少|几|折合|合|改用|成)\s*$",between,re.I))


_TRAVEL = re.compile(
    r"((?:i|we) (?:run|walk|ride|cycle|drive|hike) (?:the|a|my|our) "
    r"(?:(?:lakeside|riverside|park|new|return|short|long) )?(?:route|loop|path|trail|course))"
    r" and (cover # @)", re.I)


def _condition_body(shape,kind):
    # Only consume a connector inside a single travel observation. A second
    # instruction, an alternative or a second amount must remain visible.
    if kind=="length":
        travel = _TRAVEL.fullmatch(shape)
        if travel:
            return travel[1]+" "+travel[2]
    return _FOLLOWUP_END.sub("",shape,count=1)


def _observation_body(shape):
    opener = OPENER.match(shape) or _CONDITION.match(shape)
    if opener:
        body = _FOLLOWUP_END.sub("",shape[opener.end():],count=1)
        return fronted_topic(body) if opener[0].lower().endswith("about ") else body
    return shape if shape.endswith("呢") else ""


def _prior_body(last):
    # 假如 is a conditional opener, outside the assertion. Parse the
    # complement with the same checks on both the edit and its reference.
    text = last.strip()
    if text.startswith("假如"):
        return _parts(text[2:])[0]
    return _observation_body(_parts(text)[0])


def _measurement_tokens(chunks,kind,leading):
    """Keep the closed vocabulary fast path. Unknown names are only
    considered in the source clause, never in the requested operation."""
    before,after = _tokens(chunks[0],kind),_tokens(chunks[2],kind)
    goal = chunks[1]
    if not leading and kind=="length" and chunks[2].strip() in ("有多远","多远","有多长","多长"):
        after = [(chunks[2].strip(),{"question"})]
    if not leading and kind=="mass" and re.fullmatch(
            r"[.,] what (?:does|would) (?:that|this|it) (?:come to|work out to) in ",goal,re.I):
        goal = "what is that in"
    if not leading and (qualified:=qualified_reading(chunks[0],chunks[1],kind)):
        subject,goal = qualified
        before = [(subject,{"object","measured_subject"})]
    if not leading and before is None:
        found = observation(chunks[0],chunks[1],kind)
        if found:
            name,verb = found
            before = [(name,{"object","measured_subject"}),(verb,{"verb"})]
    if (kind=="speed" and not leading and before and re.fullmatch(
            r"(?:my|the|our|a) (?:friend|teammate|runner|driver|cyclist|rider) (?:clocked|reached|hit|averaged)",
            chunks[0].strip(),re.I) and re.fullmatch(
            r"[.,] what(?: is|['’]s) (?:his|her|their) speed in ",goal,re.I)):
        goal = "what is the speed in"
    middle = _tokens(goal,kind)
    if not leading and middle is None and before and "@" not in chunks[1]:
        material = contents(chunks[1],kind)
        if material and (target_words:=_tokens(material[1],kind)):
            middle = [(material[0],{"object","material"})]+target_words
    return (before,middle,after),(chunks[0],goal,chunks[2])


_DISTANCE = re.compile(
    r"\b(?:cover(?:ed)?|ran|run|rode|ride|cycl(?:e|ed)|walk(?:ed)?|drive|drove|travel(?:led|ed)?|hike[ds]?)\b|"
    r"骑|走|跑|行驶|全程|路程|里程|距离",re.I)


def _same_dimension(shape,last):
    # A travelled distance is a length. Other dimensions of a measured
    # object still need their own evidence, even for an identical unit.
    if re.search(r"\bdiameter\b|直径",shape,re.I) and not re.search(
            r"\b(?:diameter|across)\b|直径",last,re.I):
        return False
    for axis in _DIMENSIONS:
        if axis.search(shape) and not axis.search(last):
            # A bare conversion fixes a unit pair, with no competing axis.
            # Only an explicit new length can introduce the generic axis.
            if (axis.search("length") and re.search(r"(?:长|长度为) *# *@|\blength (?:of|is) # @",shape,re.I)
                    and re.fullmatch(r"(?:(?:please )?(?:convert|express) )?# @ (?:to|in) @|"
                                     r"(?:把|将)? *# *@ *(?:换成|换算成|转成|转) *@",
                                     _parts(last)[0],re.I)):
                continue
            if (axis.search("length") and (_DISTANCE.search(last) or
                    re.search(r"\b(?:route|path|trail|course|loop|lane|ribbon|rope|cable)\b|"
                              r"\b(?:rail|beam|rod|strip|board)\b|路线|路段|[这那]段|跑道|书签|丝带|纸条|布条|绳子|木条",last,re.I))
                    and not any(p.search(last) for p in _DIMENSIONS)
                    and not re.search(r"直径|\b(?:diameter|across)\b",last,re.I)):
                continue
            return False
    return True


def _axis_matches(shape,last,origin):
    if _same_dimension(shape,last):
        return True
    # An ellipsis may inherit a single explicit dimension, never replace
    # the active axis or introduce one after an unqualified conversion.
    if (not origin or any(p.search(last) for p in _DIMENSIONS)
            or re.search(r"直径|\b(?:diameter|across)\b",last,re.I)):
        return False
    inherited = [p for p in _DIMENSIONS if p.search(origin)]
    return (len(inherited)==1 and bool(inherited[0].search(shape))
            and _same_dimension(shape,origin)
            and bool(re.search(r"\bmeasures? # @|(?:要|需要|有|为) *# @",_prior_body(last),re.I)))


def align(text, proposed, previous=None, last="", *, origin=""):
    """Return an independently built intent and operation, or no additional proof."""
    kind=proposed.kind
    if (kind not in _LEXICON or type(text) is not str or len(text)>512
            or proposed.question or not proposed.consistent() or proposed.source==proposed.target
            or _UNRELIABLE.search(text) or any(c in text for c in "#@~")):
        return None
    if previous and (not last or previous.question or previous.work_expression or previous.kind!=kind):
        return None
    # 假如 is not an assertion by itself. Strip only the initial conditional
    # operator in a verified session and still check its entire complement.
    conditional = previous and text.strip().startswith("假如")
    shape, units, numbers = _parts(text.strip()[2:] if conditional else text)
    if conditional and shape:
        shape = "假如"+shape
    if (previous and not numbers and len(units)==2 and units[0]==units[1]==(kind,proposed.target)
            and proposed.target not in (previous.source,previous.target) and repeated_display(shape,kind)):
        return _bound_fields(previous,text,previous.value,[(kind,previous.source),units[0]],previous.role)
    if (not shape or len(units) not in (1,2) or any(u[0]!=kind or u[1] is None for u in units)
            or len(set(units))!=len(units) or shape.count("@")!=len(units)):
        return None
    # A named output must point back to the subject of the last verified
    # amount. It can change the destination, never the measurement itself.
    if (previous and not numbers and len(units)==1 and units[0][1]==proposed.target
            and units[0][1] not in (previous.source,previous.target)
            and (kind!="length" or _axis_matches(shape,last,origin))
            and measured_goal(shape,_prior_body(last),kind,origin)):
        return _bound_fields(previous,text,previous.value,[(kind,previous.source),units[0]],previous.role)
    if previous and not numbers and len(units)==1 and re.match(r"^and (?:in|how|what) ",shape,re.I):
        shape = shape[4:]
    condition = OPENER.match(shape) or _CONDITION.match(shape)
    reverse = _REVERSE.match(shape)
    marker = condition or reverse or _INSTEAD.match(shape)
    if marker:
        if not previous or not numbers:
            return None
        shape=shape[marker.end():]
    if condition and not text.rstrip().endswith(("?","？","呢")):
        return None
    if condition and len(units)==1:
        shape = _condition_body(shape,kind)
        if condition[0].lower().endswith("about "):
            shape = fronted_topic(shape)
    if previous and len(units)==1 and shape.endswith("的话呢"):
        shape = shape[:-3]+"呢"
    # A size adjective can select a measured object, never a numeric bound.
    # Match the complete noun and predicate before suppressing any homonym.
    names = measured_names(shape,kind,origin) if previous and len(units)==1 else ()
    checked = shape
    if (previous and not numbers and len(units)==1
            and re.fullmatch(r"how (?:many|much) @ (?:is|was|would) (?:that|this|it)(?: be)? instead",shape,re.I)):
        # Only a complete output question can use "instead" this way.
        checked = shape[:-len(" instead")]
    spec = None
    if (previous and condition and len(numbers)==1 and units==[(kind,previous.source)]
            and proposed.target==previous.target and proposed.role==previous.role):
        spec = specification(shape,kind,numbers[0],previous,last,origin)
        if spec:
            checked = spec
            shape = shape.replace("#-@","# @")
    if names and kind=="mass" and re.fullmatch(r"(?:larger|smaller|heavier|lighter) [a-z]+",names[0]):
        checked = re.sub(r"\b(?:larger|smaller|heavier|lighter) ","",shape,count=1,flags=re.I)
    if names and kind=="volume" and len(numbers)==1 and re.fullmatch(
            r"(?:larger|smaller|bigger) [a-z]+",names[0]):
        delta = Decimal(numbers[0])-Decimal(previous.value)
        if not delta or (delta<0)!=names[0].startswith("smaller "):
            return None
        checked = re.sub(r"\b(?:larger|smaller|bigger) ","",shape,count=1,flags=re.I)
    if names and kind=="temperature" and names[0].endswith(" area"):
        checked = re.sub(r"\barea (?=(?:warmed|cooled|heated)\b)","",shape,count=1,flags=re.I)
    if not _agrees(checked,kind):
        return None
    if previous and kind=="length" and not _same_dimension(shape,last):
        return None
    if not numbers:
        if previous and units[0][1]==proposed.target:
            if (len(units)==1 and proposed.target not in (previous.source,previous.target)
                    and output_clause(shape,kind,last,origin)):
                return _bound_fields(previous,text,previous.value,[(kind,previous.source),units[0]],previous.role)
            return _target(previous,text,shape,units,last)
        return None
    if (len(numbers)!=1 or Decimal(numbers[0])!=Decimal(proposed.value)
            or not re.search(r"# *@",shape)):
        return None
    if names and previous and len(units)==1 and units[0][1]==previous.source:
        # A direction word also asserts a relation to the current amount.
        delta = Decimal(numbers[0])-Decimal(previous.value)
        if ((re.search(r"(?:延长|增加)到 *# @",shape) and delta<=0)
                or (re.search(r"(?:缩短|减少)到 *# @",shape) and delta>=0)):
            return None
    if (previous and len(units)==1 and units[0][1]==previous.source
            and proposed.target==previous.target and proposed.role==previous.role
            and (condition or shape.endswith("呢")) and text.rstrip().endswith(("?","？","呢"))
            and _valid_role(shape,kind,previous)==previous.role
            and (spec or names or (condition and kind!="temperature"
                 and re.fullmatch(r"there (?:is|are|were|was) # @",shape,re.I)))):
        result = _bound_fields(previous,text,numbers[0],units,previous.role)
        if result and {"source","value"} <= {m.field for m in result[0].literals}:
            return result
    # The unit adjacent to the only amount supplies the source even in a
    # target-first question. No inferred source is allowed on this path.
    left,right = re.split(r"# *@",shape,maxsplit=1)
    leading = "@" in left
    if leading:
        units = units[::-1]
    reciprocal = (previous and len(units)==2 and
                  (units[0][1],units[1][1])==(previous.target,previous.source))
    if previous and not marker and not reciprocal:
        return None
    if units[0][1]!=proposed.source:
        return None
    if len(units)==1:
        if (not condition or proposed.target!=previous.target or proposed.source!=previous.source
                or proposed.role!=previous.role):
            return None
        chunks = left,right,""
    elif units[1][1]!=proposed.target:
        return None
    else:
        chunks = (*left.split("@"),right) if leading else (left,*right.split("@"))
        # In a split target the scanner includes 多少 in the rate unit.
        rate_goal = (kind=="speed" and not leading and
                     re.fullmatch(r"[，, ]*(?:相当于|等于|合|折合|换成|是) *",chunks[1])
                     and re.search(r"每(?:秒|小时|分钟) *(?:多少|几) *(?:米|公里|千米)",text))
        if not rate_goal and not _requested(*chunks,leading):
            return None
    if reverse and (proposed.source,proposed.target)!=(previous.target,previous.source):
        return None
    parts,chunks=_measurement_tokens(chunks,kind,leading)
    if any(p is None for p in parts):
        return None
    before,between,after=parts
    if len(units)==2 and not _same_measurement(chunks,parts,kind,leading):
        return None
    source = between if leading else before
    # In an ingredient statement 用 is a predicate only before the amount
    # and with an identified material following the mass unit.
    ingredient = (kind=="mass" and not leading and source and source[-1][0]=="用"
                  and between and "object" in between[0][1]
                  and (not previous or between[0][0] in last))
    # Some split rate units include the motion verb in the source span.
    moving = (kind=="speed" and not leading and (
        (condition and len(units)==1 and
         re.search(r"(?:以|按) *# *@ *(?:行驶|骑行|跑步|开车|驾驶)(?:呢|吗)?$",shape))
        or (len(units)==2 and not _roles(before) & {"question","directive"} and
            re.search(r"每(?:秒|小时|分钟)(?:行驶|走|跑|骑|开) *[0-9零一二三四五六七八九十百两半]",text))))
    nominal = condition and len(units)==1 and _nominal(before,between,shape,kind,last)
    if not ingredient and not moving and not nominal and not _source(source,shape,kind,last,previous):
        explicit = re.fullmatch(r"(?:please )?(?:convert|express)|what(?:['’]s| is)|那|把|将",left.strip(),re.I)
        # A reciprocal question may put the destination first. _requested
        # has checked the question and the amount has its own source unit.
        direct = reciprocal and (not left.strip() or
                 (reverse and re.fullmatch(r"what(?: is|['’]s)",left.strip(),re.I)) or
                 (leading and re.fullmatch(r"how (?:many|much) @ (?:(?:is|are)(?: (?:there )?in)?|in|for)",
                                           left.strip(),re.I)))
        named = {"property","directive"} <= _roles(before)
        if not (direct or (len(units)==2 and not leading and (explicit or (reverse and not before) or named))):
            return None
    if len(units)==1 and not moving:
        if any(r & {"directive","question","verb","read","copula"} and not
               (kind=="length" and w in ("wide","high","deep","long","thick","tall"))
               for w,r in between):
            return None
    elif not leading and not _TARGET_TAIL.fullmatch(chunks[2].strip()):
        tail = chunks[2].strip()
        if not ((kind=="length" and (tail in ("有多远","多远","有多长","多长")
                                    or re.fullmatch(r"across (?:is|was) (?:it|that)",tail,re.I)))
                or tail in ("啊","呀","呢","来着")
                or (kind=="energy" and re.fullmatch(r"(?:does|did) (?:it|that) use",tail,re.I))
                or ("record" in _roles(after) and re.fullmatch(
                    r"(?:for|in|on) (?:my|the|our|this) [a-z]+",tail,re.I))):
            return None
    role = _valid_role(shape,kind,previous)
    if role!=proposed.role:
        return None
    change = _bound_fields(previous,text,numbers[0],units,role)
    if not change:
        return None
    intent,method=change
    required={"source","value"} | ({"target"} if len(units)==2 else set())
    if not required.issubset(m.field for m in intent.literals):
        return None
    return intent,method
