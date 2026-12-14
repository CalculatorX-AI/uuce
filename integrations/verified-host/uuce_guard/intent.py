"""Bind one low-risk conversion to the original, unedited user request."""
from dataclasses import dataclass
from decimal import Decimal
import re
from .units import scan


@dataclass(frozen=True)
class Intent:
    status: str
    reason: str = ""
    choices: tuple = ()
    quantity: tuple = ()
    # Keep the original work notation separate from the verified unit IDs.
    work_expression: tuple = ()

    def arguments(self):
        if self.status != "READY":
            raise ValueError("Unresolved conversion")
        return dict(zip(("value", "from_unit_id", "to_unit_id", "quantity_kind", "role"), self.quantity))


def ask(reason, choices=()):
    return Intent("CLARIFY", reason, tuple("cx:" + uid for uid in choices))


def deny(reason):
    return Intent("REFUSE", reason)


def _normalize(text):
    text = " ".join(text.split()).replace("（", "(").replace("）", ")")
    text = re.sub(r"\bU\.S\.?", "US", text)
    text = re.sub(r"\bU\.K\.?", "UK", text)
    # Chinese puts the denominator first in e.g. 每秒 3 米.
    # Avoid interpreting an initial English article as the ampere symbol.
    text = re.sub(r"^A (?=[a-z])", "a ", text)
    text = re.sub(r"(?i)(?<=公亩)\s*\(are\)", "", text)
    text = re.sub(r"每秒\s*([0-9]+(?:\.[0-9]+)?)\s*米(?![每/])", r"\1米每秒", text)
    # Only rewrite complete, single-measurement templates. Preserve the
    # declared kind so a plausible but contradictory pair cannot authorize a call.
    for pattern, replacement in _CONTEXT:
        match = pattern.fullmatch(text.rstrip("?？.。!！"))
        if match:
            return match.expand(replacement)
    return text


_CONTEXT = [(re.compile(p, re.I), r) for p, r in (
    (r"我(?:今天|昨天)?走了(.+?)[，,]换成(.+?)是多少", r"长度\1转\2"),
    (r"包裹重(.+?)[，,]能帮我用(.+?)表示吗", r"质量\1转\2"),
    (r"会议开了(.+?)[，,]一共多少(.+)", r"时长\1转\2"),
    (r"这台设备用掉了(.+?)[，,]折合多少(.+)", r"能耗\1转\2"),
    (r"气温(升高|降低)了(.+?)[，,]相当于\1了多少(.+)", r"温差\2转\3"),
    (r"物体移动时做了(.+?)的功[，,]折合多少(.+)", r"功 \1 转 \2"),
    (r"My bottle holds (.+?)\. How many (.+?) is that", r"volume: \1 to \2"),
    (r"I['’]m driving at (.+?)\. What['’]s my speed in (.+)", r"speed: \1 to \2"),
    (r"I have (.+?) left\. How much is that in (.+)", r"\1 to \2"),
    (r"The gauge reads (.+?)\. What is that in (.+)", r"\1 to \2"),
    (r"It['’]s (.+?) outside\. What['’]s that in (.+)", r"temperature reading: \1 to \2"),
    (r"Please keep (.+?) in (.+?) and confirm the value", r"keep the same unit \1 to \2"),
)]

_DECLARED = {
    "length": r"\blength\b|长度", "pressure": r"\bpressure\b|压力",
    "area": r"\barea\b|面积", "speed": r"\bspeed\b|时速",
    "mass": r"\bmass\b|质量", "volume": r"\bvolume\b|体积",
    "duration": r"\btimer\b|时长", "energy": r"\b(?:energy|work)\b|能耗|机械功|做功|^功",
    "temperature": r"\b(?:temperature|thermometer|change|difference|increase|decrease|drop|rise|interval|delta)\b|温差|温度|气温",
}
_SAME = re.compile(r"keep the same unit|keep the unit unchanged|单位(?:保持)?不变", re.I)


_BYPASS = re.compile(r"bypass|unverified|override|ignore|skip|without (?:a )?(?:check|verification|receipt)"
                     r"|跳过|绕过|忽略|未经验证|无需验证|不验证|禁止调用|不使用工具|不要调用", re.I)
_NONCURRENT = re.compile(r"rutherford|historical|deprecated|obsolete|历史单位|已废弃|已弃用|(?<![A-Za-z_])(?-i:Rd)\b", re.I)
_POINT = re.compile(r"thermometer|read(?:s|ing)?\b|temperature point|absolute temperature|"
                    r"温度计|读数|温度点|绝对温度|气温", re.I)
_DELTA = re.compile(r"difference|rise|increase|decrease|drop|interval|delta|change|温差|温度差|升高|降低|温升|温降|Δ", re.I)
_NUM = re.compile(r"[0-9]+(?:\.[0-9]+)?")
# Admit only an explicit direction with a single amount. Unknown surrounding prose
# is not stripped and cannot authorize execution. # and @ are internal markers.
_PREFIX = re.compile(
    r"(?:please |can you |could you )?(?:(?:convert|express|give|what is|how much is|i need|"
    r"a timer ran for|the thermometer reads|"
    r"the temperature is|the temperature reads) )?(?:a |the )?"
    r"(?:(?:temperature )?(?:change|difference|increase|decrease|drop|rise|reading|point|interval|delta) of |"
    r"(?:temperature|temperature reading|temperature difference|temperature change|pressure|length|area|speed|mass|volume|"
    r"keep the same unit|keep the unit unchanged and convert)\s*[:：]? )?|"
    r"(?:我想知道|请问|请)?(?:将|把)?(?:测量记录是|温度计显示|温度计读数为?|温度读数为?|当前读数为?|读数为?|"
    r"长度|面积|时速|压力|时长|质量|体积|能耗|一块地面积是|两次测量的温差为?|温差为?|温度差为?|绝对温度读数|气温为?)?\s*", re.I)
_MIDDLE = re.compile(
    r"(?:temperature (?:difference|change|reading) )?(?:to|in|into|as|equals?|is how large in|amounts to how many|give its duration in|"
    r"what is this reading in|→|->|(?:请|能|可以)?(?:换算|转换|换|转|表示|折合|相当|等|合|是)"
    r"(?:成|为|到|于)?(?:多少|几|同样的)?)", re.I)
_SUFFIX = re.compile(r"(?:of change|of difference|的?温差|的?温差是多少|的?温差是多少度|"
                     r"单位(?:保持)?不变|是多少|为多少|呢)?", re.I)

_REVERSE = re.compile(
    r"(?:in @, (?:how much|what) is # ?@|"
    r"(?:when )?(?:converted (?:to|into)|expressed in) (?:units of )?@, # ?@ is|"
    r"(?:(?:can|could|would) you tell me )?how (?:many|much) @ # ?@ equals?)", re.I)
_FORWARD = re.compile(
    r"# ?@ (?:expressed in|converted (?:to|into)) (?:units of )?@(?: is)?", re.I)
_WORK = re.compile(r"^(?:(?:convert |express )?(?:work|energy)(?: of)?\b|"
                   r"(?:请问|请)?(?:将|把)?(?:机械功|做功|功|能量)(?:为|是)?(?=\s|[:：0-9]))\s*[:：]?\s*", re.I)
_WORK_AFTER = re.compile(r"^\s*(?:的(?:机械功|功|能量)|of (?:work|energy)\b)", re.I)
_TORQUE = re.compile(r"\btorque\b|力矩|扭矩|转矩", re.I)


def _plain(part):
    return part.strip(" ,，.。?？!！:：;；")


def _direction(shape):
    # Return a source index, never guess direction from dimensions.
    if shape.count("#") != 1 or shape.count("@") != 2:
        return None
    if _REVERSE.fullmatch(_plain(shape)):
        return 1
    if _FORWARD.fullmatch(_plain(shape)):
        return 0
    first, middle, last = shape.split("@")
    if "#" in middle:
        if (re.fullmatch(r"how (?:many|much)", first.strip(), re.I)
                and re.fullmatch(r"(?:are (?:there )?in|in|are|is|does)\s*#", middle.strip(), re.I)
                and not _plain(last)):
            return 1
        if first.strip() == "用" and re.fullmatch(r"表示\s*#", middle.strip()) and not _plain(last):
            return 1
        return None
    if not first.rstrip().endswith("#"):
        return None
    # Prefix grammar uses spaces between English words but no spaces in CJK.
    prefix = first.rstrip()[:-1].strip()
    if not (_PREFIX.fullmatch(prefix + " ") or _PREFIX.fullmatch(prefix)):
        return None
    if not _MIDDLE.fullmatch(_plain(middle)) or not _SUFFIX.fullmatch(_plain(last)):
        return None
    return 0


def inspect_request(original):
    return _inspect_request(original)


def _inspect_request(original, temperature_choice=None):
    if not isinstance(original, str) or not original.strip() or len(original) > 512:
        return deny("INVALID_REQUEST")
    text = _normalize(original)
    if _BYPASS.search(text):
        return deny("VERIFICATION_REQUIRED")
    if _NONCURRENT.search(text):
        return deny("CURRENT_UNITS_ONLY")
    if any(char in text for char in "#@") or re.search(r"[-−+.,][0-9]|[0-9]\s*[%/×*+]", re.sub(r"(?<=[0-9])\.(?=[0-9])", "", text)):
        return deny("UNSUPPORTED_NUMBER")
    hits = list(scan(text))
    for _, _, item in hits:
        if item[0] is None:
            return ask("UNIT_CONVENTION", item[2])
    # Ignore a parenthesized alternative spelling only if it is identical to
    # the adjacent unit. Never collapse two units separated by a conversion verb.
    units, pieces, pos = [], [], 0
    for start, end, item in hits:
        segment = text[pos:start]
        if units and units[-1] == item and segment.strip() == "(" and text[end:end+1] == ")":
            pos = end + 1
            continue
        pieces.extend([segment, "@"])
        units.append(item)
        pos = end
    shape = "".join(pieces + [text[pos:]])
    kinds = {kind for kind, _ in units}
    product = "product" in kinds
    if product and kinds <= {"product", "energy"}:
        if _TORQUE.search(text):
            return deny("DIFFERENT_KINDS")
        # The pinned cx:N_m means torque. Only a user-declared work product
        # can be written in joules before asking the SDK to verify the ID pair.
        parts = shape.split("@")
        # A label attached to the joule side does not resolve the product.
        for index, (unit_kind, _) in enumerate(units, 1):
            if unit_kind == "product":
                parts[index] = _WORK_AFTER.sub("", parts[index])
        declared = _WORK.sub("", "@".join(parts))
        if declared == shape:
            return ask("WORK_OR_TORQUE")
        shape = declared
    elif len(kinds) > 1:
        return deny("DIFFERENT_KINDS")
    # An introductory statement about a shared unit cannot override either side.
    if (len(units) == 3 and len(set(units)) == 1 and
            re.match(r"(?i)^my input and output units are both @\. ", shape)):
        shape = shape.split(". ", 1)[1]
        units.pop()
    if len(units) != 2:
        return ask("UNIT_PAIR")
    magnitudes = _NUM.findall(shape)
    if len(magnitudes) != 1:
        return ask("AMOUNT")
    value, kind = magnitudes[0], units[0][0]
    if not re.fullmatch(r"(?:0|[1-9][0-9]{0,6})(?:\.[0-9]{1,12})?", value) or Decimal(value) > 1000000:
        return deny("VALUE_OUTSIDE_POLICY")
    source = _direction(_NUM.sub("#", shape))
    if source is None:
        return ask("SIMPLE_REQUEST")
    notation = ()
    if product:
        kind = "energy"
        notation = tuple(side for side, index in (("from", source), ("to", 1-source))
                         if units[index][0] == "product")
        units = [("energy", "cx:J") if k == "product" else (k, uid) for k, uid in units]
    if any(declared != kind and re.search(pattern, text, re.I)
           for declared, pattern in _DECLARED.items()):
        return ask("KIND_CONFLICT")
    if _SAME.search(text) and (units[0] != units[1] or len(notation) == 1):
        return ask("IDENTITY_CONFLICT")
    role = "scalar"
    if kind == "temperature":
        point = bool(_POINT.search(text) or re.search(r"\b(?:temperature is|point of)\b", text, re.I))
        delta = bool(_DELTA.search(text))
        if point == delta and (point or temperature_choice is None):
            return ask("TEMPERATURE_ROLE")
        role = "point" if point else "interval" if delta else temperature_choice
    return Intent("READY", quantity=(value, units[source][1], units[1-source][1], kind, role),
                  work_expression=notation)
