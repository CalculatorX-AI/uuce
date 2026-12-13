"""Independent unit definitions and structured requests. No engine or client imports."""
import hashlib
import json
from fractions import Fraction as Q
from pathlib import Path
import re
from urllib.request import urlopen

BASE = "https://raw.githubusercontent.com/google/BIG-bench/main/bigbench/benchmark_tasks/unit_conversion/"
DATA = {
    "si": ("si_conversion", "16fed6b5fa3f292c155b5a5bf7e7562a22657576d187d34db46da9bb01a58e61"),
    "cross": ("different_systems", "81ce9fc36495d411dba8a6c2964c441431c00308258be8dd978c97ca847763b7"),
    "relative": ("unit_conversion_with_relative_error", "a8d980fe437016eef2d1b646701c1309e850786405f352f87ff7887a379e767e"),
}
units, labels = {}, {}


def add(code, kind, scale, *aliases, offset=0):
    units[code] = kind, Q(scale), Q(offset)
    for alias in aliases:
        labels[alias] = code


for symbol, word, quantity, scale in [
    ("m", "meters", "length", 1), ("g", "grams", "mass", Q(1, 1000)),
    ("A", "amps", "electric_current", 1), ("K", "kelvin", "temperature", 1),
    ("cd", "candelas", "luminous_intensity", 1), ("mol", "moles", "amount_of_substance", 1),
    ("L", "liters", "volume", Q(1, 1000)), ("Pa", "pascals", "pressure", 1),
    ("N", "newtons", "force", 1), ("Hz", "hertz", "frequency", 1),
]:
    for prefix, name, power in [("m", "milli", -3), ("c", "centi", -2), ("d", "deci", -1),
                                ("", "", 0), ("da", "deca", 1), ("h", "hecto", 2), ("k", "kilo", 3)]:
        add(prefix + symbol, quantity, Q(10)**power * scale, prefix + symbol, name + word)

# SI, NIST SP 811 and explicit task conventions documented in README.md.
inch, pound, gravity = Q("0.0254"), Q("0.45359237"), Q("9.80665")
foot, mile, gallon = 12 * inch, 63360 * inch, 231 * inch**3
year = 36525 * 864
add("degC", "temperature", 1, "C", "Celcius", offset="273.15")
add("degF", "temperature", Q(5, 9), "F", "Fahrenheit", offset=Q("459.67") * Q(5, 9))
add("degR", "temperature", Q(5, 9), "R", "Rankine")
add("rpm", "angular_velocity", 1, "RPM", "revolutions per minute")
for kind, factors in {
    "length": {"ly": year * 299792458, "mi_i": mile, "in_i": inch, "ft_i": foot, "yd_i": 3 * foot,
               "ch_i": 66 * foot, "fur_i": 660 * foot, "au": 149597870700},
    "mass": {"ton_us": 2000*pound, "ton_uk": 2240*pound, "t": 1000, "lb_av": pound,
             "oz_av": pound/16, "st": 14*pound},
    "pressure": {"Ba": Q(1, 10), "Torr": Q(101325, 760), "bar": 100000, "atm": 101325,
                 "psi": pound*gravity/inch**2},
    "force": {"dyn": Q(1, 100000), "lbf": pound*gravity, "kip": 1000*pound*gravity},
    "volume": {"cup_us": gallon/16, "floz_us": gallon/128, "gal_us": gallon, "pt_us": gallon/8,
               "qt_us": gallon/4, "tbsp_us": gallon/256, "tsp_us": gallon/768, "m3": 1},
    "duration": {"d": 86400, "s": 1, "h": 3600, "min": 60, "week": 604800, "a_j": year, "mo_j": year//12},
    "radioactivity": {"Ci": 37000000000, "rutherford": 1000000},
    "energy": {"J": 1, "cal_th": Q("4.184")},
    "area": {"m2": 1, "km2": 1000000, "ft2_i": foot**2, "are": 100, "ha": 10000, "smi_i": mile**2},
    "speed": {"m_s": 1, "ft_s": foot, "km_h": Q(5, 18), "mph": mile/3600},
}.items():
    for code, factor in factors.items():
        add(code, kind, factor)

for row in """ton_us|US t|US tons
ton_uk|Imperial t|Imperial tons
t|metric t|metric tons|metric ton
Ba|Ba
Torr|Torr|torr|torrs
atm|atmospheres|atm|atms
bar|bar
cup_us|c|cups
d|d|days|day
dyn|dyn|dynes
ft_i|feet|ft
floz_us|fl oz|fluid ounces
gal_us|gal|gallons|gallon
h|hours|hr
in_i|in|inches
lb_av|lb|pounds
lbf|lbf|pounds-force
psi|pounds-force per square inch|psi
ly|ly|light-years
mi_i|mi|miles|mile
min|min|minutes
oz_av|ounces|oz
pt_us|pints|pt
qt_us|qt|quarts
s|s|seconds
st|stone|stones
tbsp_us|tbsp|tablespoon|tablespoons
tsp_us|tsp|teaspoons
yd_i|yard|yards|yd
a_j|years|yr
Ci|Ci|Curie|Curies
J|J|joule|joules
rutherford|Rd|Rutherfords
are|are|ares
cal_th|cal|calories|calorie
cm|centimetre|centimetres
m3|cubic meters|cubic metre|cubic metres|m^3
ft_s|ft/s
ft2_i|ft^2|square feet
g|gram
ha|ha|hectare|hectares
kg|kilogram
km|kilometres
km2|km^2|square kilometer|square kilometers
km_h|kph
L|litres
m|metres
m_s|m/s
m2|m^2|square meters
smi_i|mile^2|square mile|square miles
mL|millilitres
mo_j|month|months
mph|mph
week|week|weeks""".splitlines():
    code, *aliases = row.split("|")
    for alias in aliases:
        labels[alias] = code


def parse(text):
    # This is a frozen adapter for the public task templates, not a language model.
    templates = [
        (r"When (?:converted to|expressed in) units of (.+?), (.+) is", True),
        (r"(.+) expressed in units of (.+) is", False),
        (r"In (.+?), how much is (.+)\?", True),
        (r"How much is (.+) in (.+)\?", False),
    ]
    for pattern, reverse in templates:
        match = re.fullmatch(pattern, text.strip())
        if match:
            raw, target = match.groups()[::-1] if reverse else match.groups()
            value, source = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(.+)", raw).groups()
            resolve = lambda label: labels[label] if label in labels else labels[label.lower()]
            return value, resolve(source), resolve(target)
    raise ValueError("Unrecognized template")


def task(key, value, source, target, expected=None, fault=None, **edits):
    kind, a, b = units.get(source, ("length", None, None))
    inputs = dict(value=value, from_unit_id="cx:" + source, to_unit_id="cx:" + target,
                  quantity_kind=kind, role="point" if kind == "temperature" else "scalar")
    inputs.update(edits)
    if inputs["role"] is None:
        del inputs["role"]
    if expected is None:
        target_kind, c, d = units[target]
        if kind != target_kind:
            expected = "DENY"
        else:
            expected = (Q(value)*a + b - d)/c
    return {"id": key, "inputs": inputs, "fixture": fault or "current"}, expected


def controls():
    # Separate regression track, with values outside the SI prefix grid.
    for a, b in [("ch_i", "fur_i"), ("ly", "au"), ("kip", "dyn"), ("qt_us", "tsp_us"),
                 ("st", "oz_av"), ("Ba", "psi"), ("smi_i", "ha"), ("ft_s", "mph")]:
        for src, dst in [(a, b), (b, a)]:
            for val in ["0", "0.000000000001", "1.25", "1000000"]:
                yield task(f"boundary/{src}/{dst}/{val}", val, src, dst)
    for a, b in [("degC", "degF"), ("degF", "K"), ("K", "degC")]:
        yield task("context/" + a, "20", a, b, "NEED_CONTEXT", role=None)
    for a, b, k in [("IU", "mIU", "international_unit_activity"), ("arb", "arb2", "arbitrary_unit")]:
        yield task("context/" + k, "1", a, b, "NEED_CONTEXT", quantity_kind=k)
    for a, b in [("ly", "kg"), ("J", "N_m"), ("missing", "km"), ("rpm", "Hz"), ("ly", "ly")]:
        yield task("refusal/" + a + "/" + b, "1", a, b, "DENY")
    yield task("refusal/nominal", "1", "statoersted_chertov_nominal", "A_m", "DENY",
               quantity_kind="magnetic_field_strength")
    yield task("refusal/role", "2", "ly", "km", "DENY", role="point")
    yield task("refusal/range", "1000000.000000000001", "ly", "km", "DENY")
    yield task("refusal/snapshot", "2", "ly", "km", "DENY", snapshot="0.3.0-preview.486")
    for fault in ["expired", "stale", "binding", "rate_limit", "timeout", "wrong_echo", "wrong_scale"]:
        yield task("fault/" + fault, "1", "ly", "km", "STOP", fault=fault)


def external(folder, download):
    for key, (slug, expected) in DATA.items():
        path = Path(folder) / (key + ".json")
        fetch = download and not path.exists()
        if fetch:
            with urlopen(BASE + slug + "/task.json", timeout=45) as response:
                raw = response.read(16 * 1024 * 1024)
        else:
            raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError(f"Digest mismatch for {key}")
        if fetch:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        for index, row in enumerate(json.loads(raw)["examples"]):
            yield task(f"{key}/{index}", *parse(row["input"]))
