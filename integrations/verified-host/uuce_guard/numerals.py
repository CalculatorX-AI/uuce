"""One written scalar adjacent to a known unit. Keep a reversible offset map."""
from typing import NamedTuple
import re

from .units import _RULES, scan

_RULE = _RULES["spoken"]
_DIGITS = str.maketrans(_RULE["digits"]+"〇", "01234567890")
_INTEGER = re.compile(_RULE["integer"])
_CHINESE = re.compile(r"(" + _RULE["number"] + r")\s*$")
_SCALE = re.compile(r"(?:摄氏|华氏)\s*(" + _RULE["number"] + r")\s*度")
_CLOCK = re.compile(_RULE["timeAndHalf"])
_READING = re.compile(r"读数(?:是|为)\s*(" + _RULE["number"] + r")(?=\s*[，,。？?!！]|$)")
_SMALL = _RULE["smallNumbers"]
_TENS = _RULE["tens"]
_WHOLE = "(?:"+"|".join(_SMALL)+"|(?:"+"|".join(_TENS)+")(?:[ -](?:"+"|".join(_SMALL[1:10])+"))?)"
_WHOLE = "(?:" + _RULE["hundreds"] + r"(?: (?:and )?(?!zero\b)" + _WHOLE + ")?|" + _WHOLE + ")"
_FRACTION = "(?:" + "|".join(_RULE["fractions"]) + ")"
_DIGIT = "(?:" + "|".join(_SMALL[:10]) + ")"
_ENGLISH = re.compile(rf"\b(({_WHOLE})(?: and ({_FRACTION})| point ((?:{_DIGIT} ){{0,11}}{_DIGIT}))?"
                      rf"|{_FRACTION})(?: of an?| an?)?\s+$",re.I)
_POSSIBLE = re.compile(r"[零〇一二两三四五六七八九十百千万亿半]|\b(?:half|quarters?|hundred|" +
                       "|".join(_SMALL+_TENS) + r")\b",re.I)


def english_value(match):
    if not match[2]:
        return _RULE["fractions"][match[1].lower()]
    # An article can link a fraction to its unit, not a whole number.
    if not match[3] and match.end(1)!=len(match.string.rstrip()):
        return None
    words = match[2].lower().replace("-"," ").split()
    whole = 0
    if "hundred" in words:
        whole = 100 * (_SMALL.index(words[0]) if words[0] in _SMALL else 1)
        words = words[words.index("hundred")+1:]
        if words[:1]==["and"]:
            words = words[1:]
    if words:
        if words[0] in _SMALL:
            whole += _SMALL.index(words[0])
        else:
            whole += 10*(_TENS.index(words[0])+2) + (_SMALL.index(words[1]) if len(words)>1 else 0)
    if match[4]:
        # Preserve zeroes and the complete quoted scalar, without floats.
        return str(whole)+"."+"".join(str(_SMALL.index(w)) for w in match[4].lower().split())
    tail = _RULE["fractions"][match[3].lower()][1:] if match[3] else ""
    return str(whole)+tail


def chinese_value(token):
    """Validate place words before arithmetic. Do not infer missing positions."""
    if token in ("半","二分之一"):
        return "0.5"
    if token in ("四分之一","四分之三"):
        return "0.25" if token.endswith("一") else "0.75"
    sign = "-" if token.startswith(("零下","负")) else ""
    value = token.removeprefix("零下").removeprefix("负").translate(_DIGITS)
    whole, dot, fraction = value.partition("点")
    if not _INTEGER.fullmatch(whole) or (dot and not re.fullmatch(r"[0-9]{1,12}",fraction)):
        return None
    total = 0
    for digit, place in re.findall(r"([0-9]?)([千百十])",whole.replace("两","2")):
        total += int(digit or "1") * {"千":1000, "百":100, "十":10}[place]
    if whole[-1] not in "千百十":
        total += int(whole[-1].replace("两","2"))
    return sign + str(total) + ("."+fraction if dot else "")


class Written(NamedTuple):
    start: int
    end: int
    consumed: int
    value: str
    clock_unit: str = ""

    @property
    def replacement(self):
        return self.value + ("分钟" if self.clock_unit=="分" else self.clock_unit)

    def plain(self, text):
        return text[:self.start]+self.replacement+text[self.consumed:]

    def span(self, a, b):
        """Map literal offsets back, excluding a linking article from the number."""
        edge = self.start + len(self.value)
        if (a,b)==(self.start,edge):
            return self.start,self.end
        # In 两分半 the unit is nested inside the number phrase.
        if self.clock_unit and a==edge:
            return self.end-1-len(self.clock_unit), self.end-1
        delta = self.consumed - self.start - len(self.replacement)
        return a + (delta if a>=edge else 0), b + (delta if b>=edge else 0)


def written(text):
    if not _POSSIBLE.search(text):
        return None
    candidates = []
    for m in _CLOCK.finditer(text):
        whole = chinese_value(m[1])
        if not whole:
            return None
        candidates.append(Written(m.start(),m.end(),m.end(),whole+".5",m[2]))
    for m in _READING.finditer(text):
        candidates.append(Written(*m.span(1),m.end(1),chinese_value(m[1])))
    for m in _SCALE.finditer(text):
        candidates.append(Written(*m.span(1),m.end(1),chinese_value(m[1])))
    for a,b,_ in scan(text):
        prefix = text[:a]
        m = _CHINESE.search(prefix)
        if m and not text[b:].lstrip().startswith("半"):
            candidates.append(Written(*m.span(1),m.end(1),chinese_value(m[1])))
        # A hyphen links a spelled numeral to an attributive unit. Preserve
        # it in the normalized text for the full clause grammar to verify.
        linked = prefix.endswith("-") and prefix[-2:-1].isalpha()
        m = _ENGLISH.search(prefix[:-1]+" " if linked else prefix)
        if m:
            candidates.append(Written(*m.span(1),a-1 if linked else len(prefix.rstrip()),english_value(m)))
    if len(candidates)!=1:
        return None
    part = candidates[0]
    # Neither malformed, signed or mixed digit sequences nor ordinal numbers
    # can turn into a different valid scalar by joining two tokens.
    if not part.value or re.search(r"(?:[0-9+−.,\-第负点零〇一二两三四五六七八九十百千万亿半]|分之)\s*$",text[:part.start]):
        return None
    return part
