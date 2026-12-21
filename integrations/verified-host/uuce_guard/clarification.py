"""Fill the current question from a new, authenticated user turn only."""
from dataclasses import replace
import re

from .continuation import single_unit
from .fields import KINDS, valid_amount
from uuce_agent.numbers import NUMBER, amount
from .intent import incompatible, bind_fields, inspect_request, deny
from .units import scan, _VOCAB
from .phrases import polite

_LABELS = {
    "pc_iau": ("parsec (IAU)", "秒差距（IAU）"),
    "pc_ucum": ("parsec (UCUM 2.2)", "秒差距（UCUM 2.2）"),
    "parsec_pint": ("parsec (Pint)", "秒差距（Pint）"),
    "length_parsec_gnu": ("parsec (GNU tangent convention, nominal)", "秒差距（GNU 正切约定，标称）"),
    "oz_av": ("avoirdupois ounce", "常衡盎司"), "oz_tr": ("troy ounce", "金衡盎司"),
    "oz_m": ("metric ounce", "公制盎司"),
    "bbl_us": ("US petroleum barrel", "美制石油桶"),
    "bbl_liq_us": ("US liquid barrel", "美制液体桶"),
    "bbl_dry_us": ("US dry barrel", "美制干量桶"),
    "bbl_beer_us": ("US beer barrel", "美制啤酒桶"),
    "bbl_cran_us": ("US cranberry barrel", "美制蔓越莓桶"),
    "bbl_imp": ("imperial barrel", "英制桶"),
    "bbl_uk_pet_qudt": ("UK petroleum barrel (QUDT)", "英国石油桶（QUDT）"),
    "gal_us": ("US liquid gallon", "美制液体加仑"), "gal_imp": ("imperial gallon", "英制加仑"),
    "ft_us": ("US survey foot", "美国测量英尺"), "ft_i": ("international foot", "国际英尺"),
    "ton_us": ("US short ton", "美制短吨"), "ton_uk": ("UK long ton", "英制长吨"), "t": ("metric ton", "公吨"),
    "catty_metric_gnu": ("mainland Chinese jin", "市斤"), "jin_600g_tw": ("Taiwan jin", "台斤"),
    "catty_sima_hk": ("Hong Kong catty", "香港司马斤"), "catty_legal_macao": ("Macao catty", "澳门斤"),
    "pt_us": ("US liquid pint", "美制品脱"), "pt_imp": ("imperial pint", "英制品脱"),
    "qt_us": ("US liquid quart", "美制夸脱"), "qt_imp": ("imperial quart", "英制夸脱"),
    "cal_th": ("thermochemical calorie", "热化学卡"), "cal_IT": ("International Table calorie", "国际蒸汽表卡"),
    "floz_us": ("US fluid ounce", "美制液量盎司"), "floz_imp": ("imperial fluid ounce", "英制液量盎司"),
    "cup_us": ("US customary cup", "美制杯"), "tbsp_us": ("US tablespoon", "美制汤匙"),
    "tsp_us": ("US teaspoon", "美制茶匙"),
}

_REGIONS = {
    "avoirdupois": ("oz_av",), "troy": ("oz_tr",), "metric": ("oz_m",),
    "us": ("gal_us", "pt_us", "qt_us", "floz_us", "ton_us"),
    "imperial": ("gal_imp", "pt_imp", "qt_imp", "floz_imp", "ton_uk"),
    "us survey": ("ft_us",), "international": ("ft_i",),
    "mainland": ("catty_metric_gnu",), "taiwan": ("jin_600g_tw",),
    "hong kong": ("catty_sima_hk",), "macao": ("catty_legal_macao",),
}
_ALIASES = {"美制": "us", "英制": "imperial", "uk": "imperial", "国际": "international",
            "美国测量": "us survey", "大陆": "mainland", "中国大陆": "mainland", "台湾": "taiwan",
            "香港": "hong kong", "澳门": "macao", "臺斤": "台斤"}


_INTRO = re.compile(r"^(?:(?:please )?(?:use|i mean|it is|it's|that is|that's|this is|i meant|i'm referring to) (?:the )?|"
                    r"(?:这里说的是|这里指的是|我指的是|我说的是|指的是|采用|请用|我选|按|是|选用|就用|这里用|我用的是))")
_INTERVAL = re.compile(r"(?:an? )?(?:temperature )?(?:difference|interval|delta|change|increase|rise|decrease|drop)"
                       r"(?:,? (?:measured )?between (?:samples|readings|measurements))?|温差|温度差|变化量")
_READING = re.compile(r"(?:a |an )?(?:(?:actual |absolute )?(?:thermometer |temperature |sensor )?reading|(?:temperature )?point|absolute temperature)|读数|温度点|温度读数|温度计(?:上)?(?:的)?读数|实际温度")
_AMOUNT = re.compile(
    r"(?:the (?:original |input )?(?:amount|value) is |use |(?:原始?|输入)?(?:数值|数量)(?:为|是)?|输入值(?:为|是))?"
    rf"\s*({NUMBER})")


def _temperature_role(choice):
    # Allow a contrast only if the two complete terms name opposite roles.
    given, _, excluded = choice.partition(", not ")
    if _READING.fullmatch(given) and (not excluded or _INTERVAL.fullmatch(excluded)):
        return "point"
    if _INTERVAL.fullmatch(given) and (not excluded or _READING.fullmatch(excluded)):
        return "interval"
    return None


def _convention(choice, options):
    # In “这里的加仑指美制液体加仑”, the first label must name
    # the pending family. A different measure cannot confirm this choice.
    definition = re.fullmatch(r"(?:(?:这里|上面|刚才)的)?(.{1,16}?)(?:指的是|指|是指) *(.+)", choice)
    if definition:
        family = list(scan(definition[1]))
        if len(family) != 1 or family[0][:2] != (0, len(definition[1])):
            return None
        token = family[0][2]
        if token[0] is not None or tuple("cx:"+uid for uid in token[2]) != options:
            return None
        choice = definition[2]
    if re.fullmatch(r"imperial (?:pint|gallon|quart)s? printed in the uk edition", choice):
        choice = choice.split(" printed")[0]
    choice = _ALIASES.get(choice, choice)
    if choice in ("大陆市斤","中国大陆市斤"):
        choice = "mainland"
    hits = list(scan(choice))
    named = hits[0][2][1] if len(hits)==1 and hits[0][:2]==(0,len(choice)) else None
    matches = [uid for uid in options if uid == named or uid[3:] in _REGIONS.get(choice, ())
               or choice == uid.casefold() or choice in (x.casefold() for x in _LABELS[uid[3:]])]
    return matches[0] if len(matches)==1 else None


def answer(fields, reply):
    """Return a new partial or complete intent, a refusal, or None for unrelated input."""
    if not isinstance(reply,str) or not reply.strip() or len(reply)>100:
        return None
    if re.search(r"[0-9]\.\.", reply):
        return None
    raw = polite(" ".join(reply.split()).replace("’", "'")).rstrip("。.!！").strip()
    choice = _INTRO.sub("",raw.casefold())
    choice = re.sub(r"(?:,? (?:please|thanks|thank you)|[，,] *(?:谢谢你?|多谢))$", "", choice).strip()
    question = fields.question
    # An explicit value or role can be supplied before a different missing
    # slot, but a reply never changes one of the already known fields.
    number = _AMOUNT.fullmatch(choice)
    if fields.value is None and number and valid_amount(number[1]):
        fields = fields.fill("value", amount(number[1]))
    elif fields.role is None and (role := _temperature_role(choice)):
        fields = fields.fill("role", role)
    elif question == "UNIT_CONVENTION":
        if fields.value is not None:
            choice = re.sub(
                r"(?:[，,] *(?:(?:保留|保持|沿用)(?:刚才|之前|原来|原先)的(?:数值|数字|输入值)|"
                r"(?:原)?数值不变)|, *(?:keep(?:ing)? (?:the )?)?(?:same|original) (?:value|amount))$", "", choice)
        choice = re.sub(r" for (?:that|this|the) (?:entry|row|record|sample)$", "", choice)
        choice = re.sub(r"^(?:(?:the|my|our) )?(?:label|record|manual|specification|form) "
                        r"(?:specifies|says|uses|lists) (?:the )?", "", choice)
        # A plural reply must still identify exactly one of the pending units.
        choice = re.sub(r"^(?:these|those|they) are (?:the )?", "", choice)
        # A stated sales convention must identify a single pending unit.
        sales = re.fullmatch(r"(?:the|this|our) (?:paint|fuel|oil|liquid|product) is sold by (?:the )?"
                             r"([a-z ]{2,40})[.,;] use (?:that|this) (?:definition|convention)",choice)
        if sales:
            choice = sales[1]
        selected = _convention(choice, fields.choices)
        if not selected:
            return None
        fields = fields.fill("source" if fields.source is None else "target", selected)
    elif question == "WORK_OR_TORQUE":
        if choice in ("torque","力矩","扭矩","转矩"):
            return deny("DIFFERENT_KINDS")
        if choice not in ("work","mechanical work","energy","功","做功","机械功","能量","力做的功"):
            return None
        side = "source" if fields.work_expression == ("from",) else "target"
        fields = fields.fill(side,"cx:J")
    elif question == "UNIT_PAIR" and bool(fields.source) != bool(fields.target):
        side = "target" if fields.source else "source"
        unit = single_unit(raw, side)
        if not unit:
            return None
        if unit[0] is None:
            options = tuple("cx:"+uid for uid in unit[2])
            if not options or any(KINDS.get(uid)!=fields.kind for uid in options):
                return None
            fields = replace(fields,choices=options)
        elif unit[0]==fields.kind:
            fields = fields.fill(side,unit[1])
        else:
            return incompatible({fields.kind, unit[0]})
    else:
        return None
    return bind_fields(fields,validate=True)


def _label(kind, uid):
    if not any(name == uid[3:] for name, *_ in _VOCAB.get(kind, ())):
        return uid
    if uid[3:] in _LABELS:
        return _LABELS[uid[3:]][0]
    for name,symbols,_ in _VOCAB[kind]:
        if name == uid[3:]:
            return {"smi_i":"square miles","are":"ares","week":"weeks"}.get(name,symbols.split("|")[0])
    raise ValueError("No label for unit")


def clarify_request(original, reply):
    """Compatibility helper for one-shot clients. Sessions never serialize to text."""
    pending = inspect_request(original).pending
    if not pending:
        raise ValueError("No unambiguous field to complete")
    resolved = answer(pending,reply)
    if not resolved or resolved.status!="READY":
        raise ValueError("Restate the complete request with an explicit choice")
    value, source, target, kind, role = resolved.quantity
    a = "N*m" if "from" in resolved.work_expression else _label(kind,source)
    b = "N*m" if "to" in resolved.work_expression else _label(kind,target)
    prefix = {"point":"temperature reading: ","interval":"temperature difference: "}.get(role,"")
    if resolved.work_expression:
        prefix = "work "
    canonical = f"{prefix}{value} {a} to {b}"
    # A text-only legacy client must be able to round-trip the serialized fields.
    if inspect_request(canonical)!=resolved:
        raise ValueError("No lossless text representation")
    return canonical
