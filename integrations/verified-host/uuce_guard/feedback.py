"""Prompts for incomplete requests. These hints cannot create fields or authorize a call."""
import re
from unicodedata import normalize

from .localized import _RULES, _SOURCES, _DIGITS, _symbol

_CUES = {
    "ja": r"[ぁ-んァ-ヶ]",
    "zh": r"[\u3400-\u9fff]",
    "es": r"¿|\b(?:cuánt[oa]s?|convierte|puedes|kilogramos?|cómo|cuánto|equivalen|pasa|expresa|por favor|contiene|miligramos?)\b",
    "pt": r"\b(?:quant[oa]s?|converta|expresse|quilogramas?|contém|são|para|isso|em|quanto|converter|converte)\b",
    "de": r"\b(?:wie|rechne|wandle|bitte|enthält|wiegt|kilogramm|stunden?|umrechnen|beträgt)\b",
    "fr": r"\b(?:combien|convertissez|exprimez?|contient|pèse|mètres?|grammes?|heures?|kilogrammes?|ça|cela|donnez|j[’']ai|nous avons|mesuré|noté|la durée|convertir.+en)\b",
}
_LANGUAGES = [name for name, _ in _RULES["languages"]]
_PROMPTS = {
    "UNIT_PAIR": (
        "¿Qué unidad de origen y qué unidad de destino debo usar?",
        "Quelles sont les unités de départ et d’arrivée ?",
        "Welche Ausgangs- und Zieleinheit soll ich verwenden?",
        "Quais são as unidades de origem e de destino?",
        "変換元と変換先の単位を教えてください。"),
    "TARGET": (
        "¿A qué unidad quieres convertir la medida?", "Dans quelle unité faut-il convertir la mesure ?",
        "In welche Einheit soll ich umrechnen?", "Para qual unidade devo converter a medida?",
        "どの単位に換算しますか？"),
    "AMOUNT": (
        "¿Qué valor quieres convertir?", "Quelle valeur faut-il convertir ?",
        "Welchen Wert soll ich umrechnen?", "Qual valor devo converter?", "換算する数値を一つ教えてください。"),
    "SIMPLE_REQUEST": (
        "Indica un valor con su unidad y la unidad de destino.",
        "Indiquez une valeur, son unité et l’unité souhaitée.",
        "Bitte gib einen Wert mit Ausgangs- und Zieleinheit an.",
        "Indique um valor, a unidade de origem e a unidade de destino.",
        "数値を一つと、変換元・変換先の単位を指定してください。"),
    "NUMBER_FORMAT": (
        "Aclara el número sin separadores de millares ni decimales ambiguos.",
        "Précisez le nombre sans séparateur de milliers ni décimales ambiguës.",
        "Bitte gib die Zahl ohne Tausendertrennzeichen und mit eindeutigen Nachkommastellen an.",
        "Escreva o número sem separador de milhar e sem ambiguidade decimal.",
        "桁区切りを除き、小数点にはピリオドを使ってください。"),
    "KIND_CONFLICT": (
        "La magnitud no coincide con las unidades. ¿Cuál es la medida correcta?",
        "La grandeur et les unités ne correspondent pas. Quelle mesure faut-il utiliser ?",
        "Größe und Einheit passen nicht zusammen. Welche Messung ist gemeint?",
        "A grandeza não corresponde às unidades. Qual é a medida correta?",
        "量の種類と単位が一致しません。どの量を換算しますか？"),
}


def language(text):
    if not isinstance(text, str):
        return "en"
    text = normalize("NFC", " ".join(text[:512].split())).translate(_DIGITS)
    # Prefer a recognized measurement over a keyword shared by two languages.
    for prefix, labels, lang in _SOURCES:
        match = prefix.match(text.rstrip("?？。.!！"))
        if match and _symbol(match[2], labels, lang):
            return lang
    for name, cue in _CUES.items():
        if re.search(cue, text, re.I):
            return name
    return "en"


def translated(lang, code, detail, fallback):
    if lang not in _LANGUAGES:
        return fallback
    key = "TARGET" if detail == "TARGET" else code
    if key in ("CANDIDATE_MISMATCH", "RESTATE"):
        key = "SIMPLE_REQUEST"
    if key not in _PROMPTS:
        return fallback
    return _PROMPTS[key][_LANGUAGES.index(lang)]
