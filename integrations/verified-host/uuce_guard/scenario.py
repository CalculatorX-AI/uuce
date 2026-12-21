"""Explicit what-if questions about a verified measurement, scoped to one session."""
from dataclasses import replace
from decimal import Decimal
import re

from .continuation import _parts
from .evidence import _CONFLICT, _FIELD_NAMES, output_request, same_observation
from .fields import FAMILIES
from .intent import _DECLARED, _NEGATIVE, _UNRELIABLE, _FALL, _RISE, bind_fields
from .referents import OPENER, alternate, selection, _ZH_OBJECTS
from .units import scan

# Removing the opener is permitted only inside this parser. The residual
# clauses must each have a positive interpretation, with no unconsumed text.
_QUESTION_ONLY = re.compile(r"^(?:(?:and )?if |say |let['’]s say |suppose |(?:那|那么)?(?:假设|假如))",re.I)
_INHERITED_QUERY = re.compile(
    r"(?:what|how much) (?:would|does|will) (?:that|it|this) (?:be|come to|work out to|equal|give me)|"
    r"(?:那|那么)?(?:结果|换算后|换算结果)?(?:会是|是|等于|有)多少(?:呢)?",re.I)
_SAME_SCALE = {
    kind: re.compile(rf"what would (?:its|the|that|this) (?:{names}) be in (?:the )?same units",re.I)
    for kind,names in _FIELD_NAMES.items()
}
_RECORD = re.compile(
    r"what (?:would|should|do) (?:i|we) (?:log|enter|write|record|put)|"
    r"what (?:goes|should go) in (?:that|the same|this) (?:field|box|cell|column)|"
    r"how would (?:its|that|the) (?:entry|record|reading) look|"
    r"(?:标签|表格|记录表|表)(?:上|中|里)?(?:要|该|应|应该)?(?:填|写|标|记)多少",re.I)
_RECORD_CONTEXT = re.compile(r"\b(?:log|logging|recording|enter|cataloguing|record|field|column|chart|scrapbook|"
                             r"journal|label|table|register|notes|spreadsheet|list|diary|form)\b|标签|表格|记录|填写|登记|标注",re.I)
_DEVICE_POSITION = re.compile(r"(?:(?:改|换)?看|改用|换用|用)(窗边|窗口|门口|墙上|桌上|书桌|阳台|客厅|卧室|室内|室外)(?:的)?(?:那|这)(?:支|个|台)")
_DEVICE_SWITCH = re.compile(r"(窗边|窗口|门口|墙上|桌上|书桌|阳台|客厅|卧室|室内|室外)(?:的)?(?:那|这)(?:支|个|台)"
                            r"(?:切到|调到|改为|换成)(摄氏|华氏)(?:显示|模式)?")
_THERMOMETER = re.compile(r"(?:读到|读数为|读数是|显示为|显示|测得|读到的是) *# @")
_DRIVE = re.compile(
    r"(?:i|we) (?:set|run|drive|move|ride|use) (?:the|a|my|our|this) "
    r"(?:(?:small|little|larger|smaller|other|new|model|toy|freight|passenger) ){0,2}"
    r"(train|engine|car|van|bus|bicycle|bike|truck|drone|boat|treadmill) (?:at|to)",re.I)
_ACTION = {
    "duration": re.compile(r"(?:我|我们)?(?:再|改为)?(?:剪|剪短|剪辑|缩短|缩减|裁剪|延长|加长|调整|设定|控制)"
                           r"(?:到|至|为|成)|(?:i|we) (?:trim|cut|shorten|extend|set) (?:it|that|this) to",re.I),
    "length": re.compile(r"(?:剪短|截短|缩短|加长|裁|裁剪|切|剪)(?:到|成|至)|"
                         r"(?:i|we) (?:trim|cut|shorten|lengthen) (?:it|that|this) to",re.I),
    "speed": re.compile(r"(?:it|i|we) (?:moves?|runs?|rides?|goes|travels?|drives?|cycles?|drove|ran|rode) at|"
                        r"(?:i|we) (?:set|change|adjust) (?:its|their|my|our|the) speed to|"
                        r"(?:我|我们)?(?:改成|改为|用|以|按)(?:时速|速度)?",re.I),
}
_DECREASE = re.compile(r"剪短|截短|缩短|缩减|\b(?:trim|shorten)\b",re.I)
_INCREASE = re.compile(r"延长|加长|\b(?:extend|lengthen)\b",re.I)
_DEVICE = re.compile(r"(?:the |my |our )?(meter|gauge|thermometer|display|scale|watch|tracker|timer) "
                     r"(?:(?:had|has) )?(?:shows?|reads?|showed|displayed|recorded|logged|registered)|"
                     r"(?:这次|我的|这个)?(码表|仪表|温度计|温度表|跑步机|压力表|电子秤|秤|电表|手表)"
                     r"(?:的)?(?:速度|车速|读数|数值)?(?:为|是|显示为|显示|记录了|测得)", re.I)
_FIELD = {
    kind: re.compile(
        rf"(?:(?:i|we) (?:set|change|adjust|update) (?:the |my |our |its |their )?(?:{names}) to|"
        rf"(?:the |my |our |its |that |this )?(?:{names})(?: reading| value)? "
        r"(?:is|was|were|reads|shows|changes to|changed to|becomes|became|goes to|went to)|"
        rf"(?:我|我们)?(?:把|将)?(?:这个|这次的|原来的|原始|输入|它的)?(?:{names})(?:读数|数值)?"
        r"(?:是|为|变成|变为|改成|改为|调整为|更新为|换成|升至|降至))", re.I)
    for kind, names in _FIELD_NAMES.items()
}
_VALUE = re.compile(
    r"(?:it|that|this)(?: is| was| were| becomes| changes to|['’]s)|"
    r"(?:we|i|you) (?:use|used|try|tried|change it to|changed it to|make it|made it)|"
    r"(?:我|我们)?(?:只|改|再)?(?:是|为|用|改成|改为|变成|变为|换成|换作|按|用的是|改用)", re.I)
_POINT = re.compile(r"(?:a |the )?(?:temperature )?(?:reading|point)(?: of)?|(?:温度)?读数|温度点", re.I)
_DELTA = re.compile(r"(?:a |the )?(?:temperature )?(?:rise|drop|change|interval|difference|increase|decrease)"
                    r"(?: of)?|温差|温度差|温升|升温幅度", re.I)
_DIMENSIONS = tuple(re.compile(p,re.I) for p in (
    r"\b(?:wide|width)\b|宽", r"\b(?:high|tall|height)\b|高",
    r"\b(?:length|long)\b|长", r"\b(?:deep|depth)\b|深", r"\b(?:thick|thickness)\b|厚"))
_OUTPUT = re.compile(
    r"(?:那|又|还|折合|换算后)?(?:是|有|等于|相当于)(?:几|多少) *@|"
    r"(?:what(?: is| would|['’]s) (?:that|this|it)(?: be)? in @|how many @(?: (?:is that|would that be))?|"
    r"(?:please )?(?:give|show|express|report|convert) (?:it|that|this) (?:in|to) @|"
    r"(?:那|请|还是|仍然|再)?(?:换算成|转为|换成|用|以|折合|相当于) *(?:多少)?@ *(?:表示)?"
    r"(?:(?:的)?(?:温度读数|读数|温差|温度差))?(?:是多少|多少|呢)?|"
    r"how (?:big|large|much) is (?:that|the|this) (?:temperature )?(?:rise|drop|change|difference|reading) in @)", re.I)

# Each implicit subject needs an independently verified predicate. A number
# and a compatible unit alone do not establish a tank or an instrument.
_PRONOUN = tuple((scope, re.compile(r"(?:it|that|this) (?:(?:had|has|now|actually) )?(?:" + verb + ")",re.I),
                  re.compile(r"\b(?:" + basis + r")\b",re.I))
                 for scope,verb,basis in (
    ("volume",r"holds?|held|contains?|contained",r"holds?|held|contains?|contained|capacity|volume"),
    ("volume",r"uses?|used|needs?|needed|calls? for",r"recipe|batch|mixture|mix"),
    ("mass",r"uses?|used|needs?|needed|calls? for",r"recipe|batch|mixture|mix"),
    ("mass",r"weighs?|weighed",r"weighs?|weighed|mass|weight"),
    ("duration",r"lasts?|lasted|takes?|took",r"lasts?|lasted|takes?|took|duration"),
    ("duration",r"(?:ran|runs?|goes|went) for",r"timer|clock|countdown|ran for|runs for"),
    ("energy",r"stores?|stored|consumes?|consumed|uses?|used",r"stores?|stored|consumes?|consumed|uses?|used|energy|battery"),
    ("*",r"reads?|shows?|showed|displays?|displayed|indicates?|indicated",
     r"reads?|reading|shows?|showed|displays?|displayed|indicates?|indicated|gauge|thermometer|meter|scale|timer|speedometer"),
    ("*",r"logs?|logged|records?|recorded|registered",r"logged|recorded|registered|tracker|monitor"),
))
_ZH_PREDICATES = {
    "volume": (r"(?:能|可以)?(?:装|容纳|盛|装下)", r"装|盛|容纳|容量|容积|水壶|花盆|水箱|油箱"),
    "mass": (r"(?:重|称重为|重达)", r"重|质量|电子秤"),
    "duration": (r"(?:播|播放|持续|耗时|用时)", r"播放|持续|耗时|用时|时长|视频|片段"),
}
_CHANGE_BY = re.compile(r"(?:(?:i|we) (?:use|pick|choose) a day when )?(?:it|the temperature) "
                        r"(?:rose|fell|increased|decreased|dropped|changed) by",re.I)
_FOLLOW = re.compile(r"^(?:(?:and )?(?:what|how) about |and for |(?:那(?:么)?|就按|还是这(?:个|段|款)) *)",re.I)
_STATED = re.compile(
    r"(?P<delta>(?:a |an |the )?(?:temperature )?(?:rise|increase|drop|decrease|change|difference|interval) of |"
    r"(?:温差|温度差|温升)(?:是|为)? *)?# @ *(?:的?(?P<label>温差|温度差|实际温度|温度读数|读数))?"
    r"(?P<item>这款|那款|这个版本|这一版|的[一-龥]{1,6}(?=[，,]))? *[，,；;]? *(?P<query>.+)",re.I)
_LOGGED = re.compile(r"what (?:would|will) the @ reading be for (?:a day|a period) with # @ "
                     r"(?:logged|recorded|registered)",re.I)
_FRONT_TARGET = re.compile(
    r"(?:请|那|这次)?(?:改用|改成|换成|用|以) *@ *(?:来)?(?:表示|写出|标注|记录|填写) *# @|"
    r"(?:and )?how many @ (?:is|are|would be) # @|(?:please )?(?:in|using) @[,:] *(?:express|show|report|convert) # @",re.I)
_REVERSE_HEAD = re.compile(
    r"^(?:(?:现在|这次|再)?(?:反过来|换个方向|反向换算|倒过来)|"
    r"(?:我|我们)?还有(?:一)?个(?:反过来|倒过来)(?:写|标|算|换算)的|"
    r"(?:now )?(?:reverse it|in reverse|the other way (?:round|around)|reverse the conversion))"
    r" *[，,：:] *(?:请|把|将|convert )?",re.I)
_STATED_SYSTEM = re.compile(
    r"(?:(?:这次|现在)?(?:改按|改用|改成|换成|按) *@ *(?:算)?|(?:use|switch to) @)[，,] *# @ *(.+)",re.I)
_REPEAT = re.compile(
    r"(?:how (?:would|should|do|can) (?:i|we) |(?:please )?)"
    r"(?:record|enter|write|report|express|convert|give|show) "
    r"(?:that|those|the|this|these) same # @ (.+)|(?:这个|这次的|刚才的) *# @[，,] *(.+)",re.I)
_EXPLICIT_ROLE = re.compile(
    r"(?:for|as) (?:a |an |the )?(?:actual |temperature )?(reading|point|interval|difference), "
    r"(?:convert|express|give|show|report) # @ (?:to|in|as) @",re.I)
_RESTATED_SOURCE = re.compile(
    r"(?:please )?(?:use|switch to|change to) # @(?: instead)?[,;] (?:still |again )?(?:in|to|convert to) @|"
    r"(?:请|那|这次)?(?:改用|改成|换成|换作|改按) *# *@[，,] *(?:还是|仍然|仍)?(?:换算成|换成|转成|用|按) *@(?:表示|算)?",re.I)
_CONDITIONAL_ROLE = re.compile(
    r"(?:那)?(?:如果|要是|假设|假如|若) *# *@ *(?:表示|代表|是|指的是)(温差|温度差|温度读数|读数)"
    r"[，,] *(?:相当于|是|等于|对应)?(?:多少|几) *@ *(?:的)?(温差|温度差|温度读数|读数)?(?:呢)?")
_OUTPUT_ROLE = {
    "interval":re.compile(r"\b(?:rise|drop|change|difference|increase|decrease|interval)\b|温差|温度差|温升",re.I),
    "point":re.compile(r"\b(?:reading|point)\b|读数|实际温度",re.I),
}

_REGION_EDIT = re.compile(
    r"(?:i meant|use|switch to) @ for (?:the|that) (?:last|same|current) (?:amount|quantity|number|value)"
    r"[.,;] (?:how many @ (?:then|now)|(?:express|show|give) (?:that|it) in @)",re.I)
_READING_EDIT = re.compile(
    r"(?:use|treat|take) (?:the|that) same (?:number|value) as (?:a |an )?@ "
    r"(?P<source>(?:thermometer |temperature )?reading|temperature (?:difference|interval))(?: instead)?"
    r"[.,;] what(?: is|['’]s) (?:the |that )?@ (?P<target>reading|difference|interval)",re.I)
_CONTAINER_CONDITION = re.compile(
    r"how many @ (?:would|could) (?:fit in|go in|fill) (?:a|the|that|this) "
    r"(?:(larger|bigger|smaller) )?(bowl|jug|tank|bucket|container|bottle|jar|flask|can|pot) "
    r"if (?:its capacity (?:were|was|is)|it (?:held|holds|could hold)) # @",re.I)


def capacity_trial(text):
    return bool(re.search(r"\bif\b",text,re.I) and _CONTAINER_CONDITION.fullmatch(_parts(text)[0]))


def _valid_output(query, kind, role):
    if not (_OUTPUT.fullmatch(query) or output_request(query,kind)):
        return False
    return kind != "temperature" or not any(
        k != role and p.search(query) for k,p in _OUTPUT_ROLE.items())


def restated(previous, text, original, last_value=""):
    """Read both units before treating a follow-up as an incomplete edit."""
    if previous.question or previous.work_expression or _UNRELIABLE.search(text):
        return None
    shape, units, numbers = _parts(text)
    value, source, target, kind, role = previous.quantity
    if not numbers and len(units)==2 and units[1]==(kind,target):
        # The reference names the most recently verified input, never a
        # numeric literal produced by a tool or an earlier scenario.
        if (units[0]!=(kind,source) and _REGION_EDIT.fullmatch(shape)
                and any(source in f and units[0][1] in f for f in FAMILIES)):
            return _transition(previous,value,units,role)
        if kind=="temperature" and units[0]==(kind,source) and (edit:=_READING_EDIT.fullmatch(shape)):
            requested = _role(edit["target"])
            if requested!=role and requested==_role(edit["source"].lower().removeprefix("thermometer ")):
                return _transition(previous,value,units,requested)
        return None
    if (len(numbers)!=1 or any(u[0]!=kind for u in units)
            or any(k!=kind and p.search(shape) for k,p in _DECLARED.items())):
        return None
    same = Decimal(numbers[0]) == Decimal(value)
    if kind=="volume" and units==[(kind,target),(kind,source)] and (case:=_CONTAINER_CONDITION.fullmatch(shape)):
        if not re.search(r"\b"+case[2]+r"\b",last_value,re.I):
            return None
        if case[1] and (same or (case[1].lower()=="smaller")!=(Decimal(numbers[0])<Decimal(value))):
            return None
        return _transition(previous,numbers[0],units[::-1],role)
    if len(units)==3:
        # The first unit states the selected convention, the second must
        # literally repeat it next to the magnitude. Never assume a region.
        system = _STATED_SYSTEM.fullmatch(shape)
        if (system and same and units[0]==units[1] and units[2]==(kind,target)
                and any(source in f and units[0][1] in f for f in FAMILIES)
                and _valid_output(system[1],kind,role) and not _NEGATIVE.search(shape)
                and not _CONFLICT.search(shape)):
            return _transition(previous,value,units[1:],role)
        return None
    if (kind=="volume" and units==[(kind,source)] and shape.startswith("那")
            and _RECORD_CONTEXT.search(original)):
        parts = re.split(r"[，,] *",shape[1:])
        if len(parts)==2 and alternate(parts[0],kind,original) and _RECORD.fullmatch(parts[1]):
            return _transition(previous,numbers[0],units,role)
    if len(units)!=2:
        return None
    # A fully restated follow-up can change one convention or role.
    # Even the unchanged magnitude and destination must be corroborated.
    if (same and units[1]==(kind,target) and units[0][1]!=source
            and any(source in f and units[0][1] in f for f in FAMILIES)
            and _RESTATED_SOURCE.fullmatch(shape)):
        return _transition(previous,value,units,role)
    if (same and kind=="temperature" and units==[(kind,source),(kind,target)]
            and (declaration:=_CONDITIONAL_ROLE.fullmatch(shape))
            and (not declaration[2] or _role(declaration[1])==_role(declaration[2]))):
        return _transition(previous,value,units,_role(declaration[1]))
    if (kind=="energy" and units==[(kind,source),(kind,target)] and
            not _NEGATIVE.search(shape) and not _CONFLICT.search(shape)):
        correction = re.fullmatch(
            r"(?:actually|correction|sorry)[,:]? (?:the|that|this) (small|large|new|other|second) "
            r"([a-z]+) (?:used|consumed|uses|consumes) # @[.,;] (.+)",shape,re.I)
        if correction and _valid_output(correction[3],kind,role):
            label = correction[1]+r"(?:er)? "+correction[2]
            if re.search(r"\b"+label+r"\b",last_value,re.I):
                return _transition(previous,numbers[0],units,role)
    if _FRONT_TARGET.fullmatch(shape) and same and units[1]==(kind,source):
        return _transition(previous,value,units[::-1],role)
    explicit = _EXPLICIT_ROLE.fullmatch(shape)
    if explicit and same and kind=="temperature" and units==[(kind,source),(kind,target)]:
        return _transition(previous,value,units,_role(explicit[1]))
    repeated = _REPEAT.fullmatch(shape)
    if repeated and same and units[0]==(kind,source):
        query = repeated[1] or repeated[2]
        if not _NEGATIVE.search(query) and not _CONFLICT.search(query) and _valid_output(query,kind,role):
            return _transition(previous,value,units,role)
        return None
    if (kind=="energy" and _LOGGED.fullmatch(shape) and units==[(kind,target),(kind,source)]
            and re.search(r"\b(?:logged|recorded|registered)\b",original,re.I)):
        return _transition(previous,numbers[0],units[::-1],role)
    reverse = _REVERSE_HEAD.match(shape)
    if reverse and units!=[(kind,target),(kind,source)]:
        return None
    opener = reverse or _FOLLOW.match(shape)
    if not opener and not re.match(r"^# @ *(?:(?:这个版本|这一版|这款|那款)[，,]|(?:用|以) *@)",shape):
        return None
    body = shape[opener.end():] if opener else shape
    parsed = _STATED.fullmatch(body)
    if (not parsed or _NEGATIVE.search(body) or _CONFLICT.search(body)
            or (_RISE.search(body) and _FALL.search(body))):
        return None
    label = parsed["label"]
    if parsed["delta"] and label:
        return None
    if parsed["delta"] or label:
        explicit = "interval" if parsed["delta"] or label in ("温差","温度差") else "point"
        if kind!="temperature" or explicit!=role:
            return None
    item = parsed["item"]
    if item or (opener and opener[0].startswith(("就按","还是"))):
        # A reference to an existing selection must repeat its magnitude
        # and source unit, never silently substitute a different object.
        if (not item or units[0]!=(kind,source) or Decimal(value)!=Decimal(numbers[0])
                or kind not in _ZH_OBJECTS or not re.search(_ZH_OBJECTS[kind],original)):
            return None
        if item.startswith("的") and (item[1:] not in original or not re.fullmatch(_ZH_OBJECTS[kind],item[1:])):
            return None
    if not _valid_output(parsed["query"],kind,role):
        return None
    return _transition(previous,numbers[0],units,role)


def is_scenario(text):
    return OPENER.match(text.lstrip()) is not None


def _role(cue):
    if _POINT.fullmatch(cue):
        return "point"
    if _DELTA.fullmatch(cue):
        return "interval"
    return None


def _measurement(cue, original, kind, role):
    if (kind=="mass" and re.fullmatch(r"(?:it|that|this) (?:weighs?|weighed)",cue,re.I)
            and re.search(r"\b(?:kilograms?|grams?|milligrams?|[mk]?g) of "
                          r"(?:clay|flour|cinnamon|salt|sugar|powder|wool|yarn|sand|rice)\b",original,re.I)):
        return role
    if kind in _ZH_PREDICATES:
        predicate, basis = _ZH_PREDICATES[kind]
        if re.fullmatch(r"它(?:" + predicate + ")",cue):
            return role if re.search(basis, re.split(r"[0-9]",original,1)[0]) else None
    for scope, predicate, basis in _PRONOUN:
        if scope in ("*",kind) and predicate.fullmatch(cue):
            if role == "interval":
                return None
            # An incidental unit such as 'meter' cannot authenticate a device.
            subject = re.split(r"[0-9]",original,1)[0]
            return role if basis.search(subject) else None
    device = _DEVICE.fullmatch(cue)
    if device:
        # A length in meters does not establish that the user owns a meter.
        marker = r"\b"+device[1]+r"\b" if device[1] else device[2]
        hit = re.search(marker,original,re.I)
        if not hit or any(a<=hit.start()<b for a,b,_ in scan(original)):
            return None
        return role if kind!="temperature" or role=="point" else None
    if kind == "temperature":
        direction = re.fullmatch(r"(?:it|the temperature) (warmed|cooled|heated) by",cue,re.I)
        if direction and role=="interval" and re.search(r"\b"+direction[1]+r" by\b",original,re.I):
            return role
        if role == "interval" and _CHANGE_BY.fullmatch(cue):
            return role
        term = re.sub(r"^(?:i mean |it is |it['’]s |说的是|指的是|是)", "", cue, flags=re.I)
        explicit = _role(term)
        if explicit:
            return explicit
        if re.search(r"\b(?:reading|temperature)\b|温度|读数|气温|室温", cue, re.I):
            # Both a point and a difference can be expressed in degrees.
            # A field label alone cannot silently switch the verified role.
            if role != "point" or re.search(r"温差|温度差|difference|interval", cue, re.I):
                return None
    if (not cue or _VALUE.fullmatch(cue)
            or any(k in (kind,"neutral") and p.fullmatch(cue) for k,p in _FIELD.items())):
        return role
    if kind == "duration" and "预计" in original and re.fullmatch(r"预计(?:时间|时长)(?:改成|改为|变成|是|为)", cue):
        return role
    if kind != "temperature" and same_observation(original, cue, kind):
        return role
    return None


def retains_subject(text, fields, subject):
    """An unmodified pronoun and the same predicate may retain a subject.

    Match the entire conditional. Any new object, modifier, time or location
    requires a new reference. No amount or unit is taken from the subject.
    """
    shape, units, numbers = _parts(text)
    opener = OPENER.match(shape)
    if not opener or units != [(fields.kind, fields.source)] or numbers != [fields.value]:
        return False
    body = shape[opener.end():].strip()
    match = re.fullmatch(r"((?:it |它)[^#@]+?) *# *@(?:呢)?",body,re.I)
    return bool(match and _measurement(match[1],subject,fields.kind,fields.role))


def scenario(previous, text, original, last_value=""):
    """Return one validated edit or no binding. Never parse a preview as a correction."""
    if previous.question or previous.work_expression or _UNRELIABLE.search(text):
        return None
    text = text.strip()
    opener = OPENER.match(text)
    if not opener:
        return None
    # Only the recognized conditional operator is consumed. Check the entire
    # remaining statement for unasserted values, arithmetic and other hazards.
    shape, units, numbers = _parts(text[opener.end():])
    if len(numbers) != 1 or len(units) not in (1,2):
        return None
    if _QUESTION_ONLY.match(text) and not text.endswith(("?","？","呢")):
        return None
    _, source, target, kind, role = previous.quantity
    if any(u[0] != kind for u in units):
        return None
    body = shape.strip().removesuffix("呢").strip()
    body = re.sub(r"(?<=# @) instead(?=$|[?.,;])", "", body, flags=re.I)
    if any(k != kind and p.search(body) for k,p in _DECLARED.items()):
        return None
    parts = re.split(r"[，,；;。?？] *|\.\s+", body)
    if len(parts)>=2 and kind=="temperature" and role=="point" and "温度计" in original:
        position = _DEVICE_POSITION.fullmatch(parts[0])
        switch = _DEVICE_SWITCH.fullmatch(parts[0])
        if position and _THERMOMETER.fullmatch(parts[1]) and units[0]==(kind,source):
            parts.pop(0)
        elif switch and _THERMOMETER.fullmatch(parts[1]) and len(units)==2:
            scale = {"摄氏":"cx:degC","华氏":"cx:degF"}[switch[2]]
            prior = _DEVICE_POSITION.fullmatch(re.split(r"[，,]",OPENER.sub("",last_value,1),1)[0])
            if not prior or switch[1]!=prior[1] or units[0][1]!=scale:
                return None
            parts.pop(0)
    if len(parts)==1 and len(units)==2:
        # The first unit must be attached to the only magnitude. Consume the
        # rest as an output clause, even if the user omitted the comma.
        measured, _, query = body.partition("@")
        if measured.rstrip().endswith("#"):
            parts = [measured+"@", query.strip()]
    if len(parts)==2 and len(units)==2 and "#" in parts[1] and "@" in parts[0]:
        parts.reverse()
        units.reverse()
    if len(units)==1 and len(parts)==2 and (
            _INHERITED_QUERY.fullmatch(parts[1])
            or (kind in _SAME_SCALE and _SAME_SCALE[kind].fullmatch(parts[1]))
            or (_RECORD_CONTEXT.search(original) and _RECORD.fullmatch(parts[1]))):
        parts.pop()
    if len(parts) != len(units):
        return None
    # Accept conjunctions only inside a fully recognized selection with a
    # single explicit measurement. The output is still checked independently.
    if (role!="interval" and alternate(parts[0],kind,original)
            and units in ([(kind,source)],[(kind,source),(kind,target)])):
        if len(parts)==2 and (not _valid_output(parts[1],kind,role)
                              or _NEGATIVE.search(parts[1]) or _CONFLICT.search(parts[1])):
            return None
        return _transition(previous,numbers[0],units,role)
    if _NEGATIVE.search(body) or _CONFLICT.search(body):
        return None
    # A changed item is explicit and must keep the source scale and destination.
    if units in ([(kind,source)],[(kind,source),(kind,target)]) and selection(parts[0],previous,numbers[0],original):
        if len(parts)==2 and not _valid_output(parts[1],kind,role):
            return None
        return bind_fields(replace(previous,value=numbers[0]),validate=True),"value"
    reading = re.fullmatch(r"(.*?)# *@(?: (wide|long|tall|high|deep|thick))?", parts[0],re.I)
    if not reading:
        return None
    # A dimension qualifier is part of the claim, even if both units
    # measure length. A shelf's depth cannot replace its width.
    if reading[2] and kind!="length":
        return None
    if kind=="length" and any(p.search(parts[0]) and not p.search(original) for p in _DIMENSIONS):
        return None
    cue = reading[1].strip()
    drive = _DRIVE.fullmatch(cue) if kind=="speed" else None
    if drive:
        subject = r"(?:engine|train)" if drive[1].lower() in ("engine","train") else drive[1]
        if not re.search(r"\b"+subject+r"\b",original,re.I):
            return None
        next_role = role
    elif kind=="temperature" and role=="point" and _THERMOMETER.fullmatch(parts[0]) and "温度计" in original:
        next_role = role
    elif kind in _ACTION and _ACTION[kind].fullmatch(cue):
        if units[0]!=(kind,source):
            return None
        old,new = Decimal(previous.value),Decimal(numbers[0])
        if (_INCREASE.search(cue) and new<=old) or (_DECREASE.search(cue) and new>=old):
            return None
        next_role = role
    else:
        next_role = _measurement(cue,original,kind,role)
    if not next_role:
        return None
    if kind=="temperature" and _RISE.search(body) and _FALL.search(body):
        return None
    if len(parts)==2 and not _valid_output(parts[1],kind,next_role):
        return None
    return _transition(previous, numbers[0], units, next_role)


def _transition(previous, value, units, next_role):
    """A stated pair still has to describe one permitted change."""
    _, source, target, _, role = previous.quantity
    new_source = units[0][1]
    new_target = units[1][1] if len(units)==2 else target
    after = replace(previous,value=value,source=new_source,target=new_target,role=next_role)
    if new_source != source:
        if len(units)==2 and (new_source,new_target)==(target,source):
            method = "reverse"
        elif any(source in ids and new_source in ids for ids in FAMILIES):
            method = "convention"
        else:
            return None
    elif next_role != role:
        method = "role"
    elif new_target != target:
        method = "target"
    else:
        method = "value"
    # In particular a convention change cannot also replace the magnitude.
    if not previous.permits(after,method):
        return None
    return bind_fields(after,validate=True), method
