"""Small bilingual vocabulary for binding *one* request. No arithmetic here."""
import re

# ID, case-sensitive symbols, English / Chinese labels. Use | for alternatives.
_VOCAB = {
    "length": [
        ("m", "m", "meters?|metres?|米"), ("mm", "mm", "millimeters?|millimetres?|毫米"),
        ("cm", "cm", "centimeters?|centimetres?|厘米"), ("dm", "dm", "decimeters?|decimetres?|分米"),
        ("km", "km", "kilometers?|kilometres?|千米|公里"),
        ("um", "um|µm|μm", "microns?|micrometers?|micrometres?|微米"),
        ("in_i", "in_i", "inch|inches|英寸"), ("mi_i", "mi", "(?:international )?miles?|英里"),
        ("yd_i", "yd", "yards?|码"), ("ly", "ly", "light[ -]?years?|光年"),
        ("ft_i", "ft_i", "international (?:feet|foot|ft)|国际英尺"),
        ("ft_us", "ft_us", "us survey (?:foot|feet|ft)|美国测量英尺|美制测量英尺"),
    ],
    "area": [
        ("m2", "m2|m²", "square (?:meters?|metres?)|平方米"),
        ("km2", "km2|km²", "square (?:kilometers?|kilometres?)|平方千米|平方公里"),
        ("cm2", "cm2|cm²", "square (?:centimeters?|centimetres?)|平方厘米"),
        ("ha", "ha", "hectares?|公顷"), ("are", "", "ares|公亩"),
    ],
    "mass": [
        ("kg", "kg", "kilograms?|kilos?|千克|公斤"), ("g", "g", "grams?|克"),
        ("mg", "mg", "milligrams?|毫克"), ("lb_av", "lb|lbs", "(?:avoirdupois )?pounds?|磅"),
        ("t", "t", "tonnes?|metric tons?|公吨|吨"),
        ("ton_us", "ton_us", "(?:us )?short tons?|us tons?|美制短吨|短吨"),
        ("ton_uk", "ton_uk", "(?:uk |imperial )?long tons?|imperial tons?|英制长吨|长吨"),
        ("catty_metric_gnu", "", "mainland chinese jin|市斤|大陆斤|中国大陆的?斤"),
        ("jin_600g_tw", "", "taiwan jin|台斤|臺斤"), ("catty_sima_hk", "", "hong kong catty|香港司马斤|香港斤"),
        ("catty_legal_macao", "", "macao catty|澳门斤"),
    ],
    "duration": [
        ("ms", "ms", "milliseconds?|毫秒"), ("s", "s", "seconds?|秒"),
        ("min", "min", "minutes?|分钟"), ("h", "h|hr", "hours?|小时"), ("d", "d", "days?|天"),
    ],
    "volume": [
        ("L", "L|l", "liters?|litres?|升"), ("mL", "mL|ml", "milliliters?|millilitres?|毫升"),
        ("m3", "m3|m³", "cubic (?:meters?|metres?)|立方米"),
        ("gal_us", "gal_us", "us (?:liquid )?gallons?|美制(?:液体)?加仑"),
        ("gal_imp", "gal_imp", "(?:imperial|uk) gallons?|英制加仑"),
        ("pt_us", "pt_us", "us (?:liquid )?pints?|美制品脱"),
        ("pt_imp", "pt_imp", "(?:imperial|uk) pints?|英制品脱"),
        ("floz_us", "floz_us", "us fluid ounces?|美制液量盎司"),
        ("floz_imp", "floz_imp", "(?:imperial|uk) fluid ounces?|英制液量盎司"),
        ("cup_us", "cup_us", "us (?:customary )?cups?|美制杯"),
        ("tbsp_us", "tbsp_us", "us (?:customary )?tablespoons?|美制汤匙"),
        ("tsp_us", "tsp_us", "us (?:customary )?teaspoons?|美制茶匙"),
    ],
    "pressure": [
        ("Torr", "Torr", "torr|托"), ("Pa", "Pa", "pascals?|帕斯卡|帕"),
        ("mPa", "mPa", "millipascals?|毫帕"), ("kPa", "kPa", "kilopascals?|千帕"),
        ("hPa", "hPa", "hectopascals?|百帕"), ("MPa", "MPa", "megapascals?|兆帕"),
        ("bar", "bar", "bars?|巴"),
    ],
    "temperature": [
        ("K", "K", "kelvins?|开尔文"), ("mK", "mK", "millikelvins?|毫开尔文"),
        ("kK", "kK", "kilokelvins?|千开尔文"), ("cK", "cK", "centikelvins?|厘开尔文"),
        ("dK", "dK", "decikelvins?|分开尔文"), ("hK", "hK", "hectokelvins?|百开尔文"),
        ("daK", "daK", "decakelvins?|十开尔文"),
        ("degC", "°C|℃|degC", "(?:degrees? )?celsius|摄氏度|摄氏温度"),
        ("degF", "°F|℉|degF", "(?:degrees? )?fahrenheit|华氏度|华氏温度"),
    ],
    "speed": [("m_s", "m/s", "met(?:er|re)s? per second|米每秒"),
              ("km_h", "km/h", "kilomet(?:er|re)s? per hour|千米每小时|公里每小时"),
              ("mph", "mph", "miles per hour|英里每小时")],
    "energy": [("J", "J", "joules?|焦耳"), ("kJ", "kJ", "kilojoules?|千焦耳|千焦"),
               ("kWh", "kWh", "kilowatt[ -]hours?|千瓦时"), ("Wh", "Wh", "watt[ -]hours?|瓦时")],
    "power": [("W", "W", "watts?|瓦特|瓦"), ("kW", "kW", "kilowatts?|千瓦")],
    "electric_current": [("A", "A", "amperes?|amps?|安培"), ("mA", "mA", "milliamperes?|毫安")],
    "electric_potential": [("V", "V", "volts?|伏特|伏"), ("mV", "mV", "millivolts?|毫伏")],
    "frequency": [("Hz", "Hz", "hertz|赫兹"), ("kHz", "kHz", "kilohertz|千赫兹"),
                  ("MHz", "MHz", "megahertz|兆赫兹")],
    "angular_velocity": [("rad_s", "rad/s", "radians? per second|弧度每秒")],
    "torque": [("N_m", "N[*· ]m", "newton[ -]met(?:er|re)s?|牛米")],
    "information": [("byte", "B", "bytes?|字节"), ("bit", "bit", "bits?|比特"),
                    ("KiB", "KiB", "kibibytes?"), ("MiB", "MiB", "mebibytes?"), ("GiB", "GiB", "gibibytes?")],
}

# No default is safe for these terms. This applies to either side.
_AMBIGUOUS = [
    ("gallon", "gallons?|gal|加仑", ("gal_us", "gal_imp")),
    ("ton", "tons?", ("ton_us", "ton_uk", "t")),
    ("foot", "foot|feet|ft|英尺", ("ft_i", "ft_us")),
    ("jin", "斤|jin|catty", ("catty_metric_gnu", "jin_600g_tw", "catty_sima_hk", "catty_legal_macao")),
    ("pint", "pints?|pt|品脱", ("pt_us", "pt_imp")),
    ("fluid ounce", "fluid ounces?|fl oz|液量盎司", ("floz_us", "floz_imp")),
    ("cup", "cups?|杯", ("cup_us",)),
    ("tablespoon", "tablespoons?|tbsp|汤匙", ("tbsp_us",)),
    ("teaspoon", "teaspoons?|tsp|茶匙", ("tsp_us",)),
]

# At each offset match the longest whole token. Symbols retain case (mK != MK).
def _compile():
    for kind, units in _VOCAB.items():
        for uid, symbols, names in units:
            pattern = (symbols + "|" if symbols else "") + "(?i:" + names + ")"
            yield re.compile(r"(?<![A-Za-z_])(?:" + pattern + r")(?![A-Za-z_])"), (kind, "cx:"+uid)
    for label, names, ids in _AMBIGUOUS:
        yield re.compile(r"(?<![A-Za-z_])(?i:" + names + r")(?![A-Za-z_])"), (None, label, ids)


_PATTERNS = tuple(_compile())


def scan(text):
    at = 0
    while at < len(text):
        matches = [(m.end(), item) for regex, item in _PATTERNS if (m := regex.match(text, at))]
        if not matches:
            at += 1
            continue
        end, entry = max(matches, key=lambda pair: pair[0])
        yield at, end, entry
        at = end
