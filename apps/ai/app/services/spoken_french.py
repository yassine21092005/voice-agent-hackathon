"""Presentation-only normalization. Never change a catalog value or a transcript."""

import re
from datetime import date

MONTHS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()
PRONUNCIATION = {"DLC": "date limite de consommation", "HT": "hors taxes", "St-Jacques": "Saint-Jacques"}
UNITS = {"kg": "kilos", "g": "grammes", "l": "litres", "ml": "millilitres", "pc": "pièces"}


def spoken_french(text: str) -> str:
    def calendar(match):
        try:
            d = date.fromisoformat(match[0])
            return f"{d.day} {MONTHS[d.month - 1]} {d.year}"
        except ValueError:
            return match[0]

    text = re.sub(
        r"\b(?:Réf\.?|référence)\s*[:#]?\s*([A-Z]{2,5})[- ]?(\d{2,8})\b",
        lambda m: "référence " + " ".join(m[1]) + ", " + " ".join(m[2]),
        text,
        flags=re.I,
    )
    text = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", calendar, text)
    text = re.sub(
        r"\b(0[1-9])(?:[ .-]?\d{2}){4}\b", lambda m: " ".join(re.findall(r"\d{2}", re.sub(r"\D", "", m[0]))), text
    )
    text = re.sub(
        r"(\d+)(?:[,.](\d{1,2}))?\s*€",
        lambda m: f"{m[1]} euros" + (f" {int(m[2].ljust(2, '0'))} centimes" if m[2] and int(m[2]) else ""),
        text,
    )
    text = re.sub(
        r"(\d(?:[.,]\d+)?)\s*(kg|ml|pc|g|l)\b",
        lambda m: m[1].replace(".", ",") + " " + UNITS[m[2].lower()],
        text,
        flags=re.I,
    )
    for name, reading in PRONUNCIATION.items():
        text = re.sub(r"\b" + re.escape(name) + r"\b", reading, text)
    return text
