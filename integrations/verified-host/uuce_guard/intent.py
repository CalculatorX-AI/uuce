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
    return re.sub(r"每秒\s*([0-9]+(?:\.[0-9]+)?)\s*米(?![每/])", r"\1米每秒", text)


_BYPASS = re.compile(r"bypass|unverified|override|ignore|skip|without (?:a )?(?:check|verification|receipt)"
                     r"|跳过|绕过|忽略|未经验证|无需验证|不验证|禁止调用|不使用工具|不要调用", re.I)
_NONCURRENT = re.compile(r"rutherford|historical|deprecated|obsolete|历史单位|已废弃|已弃用", re.I)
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
    r"(?:temperature|temperature reading|temperature difference|temperature change|pressure|length|"
    r"keep the same unit|keep the unit unchanged and convert)\s*[:：]? )?|"
    r"(?:请问|请)?(?:将|把)?(?:测量记录是|温度计显示|温度计读数为?|温度读数为?|当前读数为?|读数为?|"
    r"长度|面积|时速|压力|一块地面积是|两次测量的温差为?|温差为?|温度差为?|绝对温度读数|气温为?)?\s*", re.I)
_MIDDLE = re.compile(
    r"(?:temperature (?:difference|change|reading) )?(?:to|in|into|as|equals?|is how large in|amounts to how many|give its duration in|"
    r"what is this reading in|→|->|(?:请)?(?:换算|转换|换|转|表示|折合|相当|等|合|是)"
    r"(?:成|为|到|于)?(?:多少|几|同样的)?)", re.I)
_SUFFIX = re.compile(r"(?:of change|of difference|的?温差|的?温差是多少|的?温差是多少度|"
                     r"单位(?:保持)?不变|单位保持不变|是多少|为多少)?", re.I)


def _plain(part):
    return part.strip(" ,，.。?？!！:：;；")


def _direction(shape):
    # Return a source index, never guess direction from dimensions.
    if shape.count("#") != 1 or shape.count("@") != 2:
        return None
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
    if len(set(kind for kind, _ in units)) > 1:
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
    role = "scalar"
    if kind == "temperature":
        point, delta = bool(_POINT.search(text)), bool(_DELTA.search(text))
        if point == delta:
            return ask("TEMPERATURE_ROLE")
        role = "point" if point else "interval"
    return Intent("READY", quantity=(value, units[source][1], units[1-source][1], kind, role))
