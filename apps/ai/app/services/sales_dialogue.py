"""Spoken sales responses. Every offer is a quote already priced by the ERP."""

import re
import unicodedata

from app.schemas.studio import Offer


def plain(text: str) -> str:
    text = "".join(c for c in unicodedata.normalize("NFD", text.lower()) if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


# Applied to accent-free, lower-case French. A firm refusal takes precedence over a counter.
DECLINE = re.compile(
    r"^non(?: merci| desolee?)?$|^non merci\b|je passe mon tour|pas interesse|je refuse|je n en veux pas|"
    r"on (?:en )?reste la|laiss(?:ez|e) tomber|une autre fois|je (?:ne )?le prends pas|^tant pis$"
)
BARGAIN = re.compile(
    r"trop cher|moins cher|plus bas|prix plus doux|un (?:petit )?geste|baiss[er]|remise|ristourne|"
    r"reduction|rabais|(?:un |dernier |petit )effort|faire mieux|meilleur (?:prix|tarif)|"
    r"encore (?:un peu )?moins|geste commercial|(?:hors|depasse|trop pour|serre).*budget|"
    r"budget (?:serre|limite)|pas suffisant|pas assez bas|toujours (?:trop|cher)|hors de prix|"
    r"descendre|trop eleve|moins de \d+ euros?|\d+ euros? (?:max|maximum)"
)
GOODBYE = "Bien compris, on en reste là. Vous pouvez nous rappeler si vos besoins changent. Bonne journée !"
NO_MORE = "Je comprends que le budget ne vous convienne pas. C’est tout ce que je peux proposer sur ce lot. Vous pouvez nous rappeler si vos besoins changent."


def next_offer(current: Offer, options: list[Offer], *, smaller_only: bool = False) -> Offer | None:
    # Strictly decreasing total prevents cycles, even with duplicate or rounded-to-floor ERP quotes.
    cheaper = [o for o in options if o.total < current.total]
    if not smaller_only:
        same_lot = [o for o in cheaper if o.qty == current.qty and o.price < current.price]
        if same_lot:
            return max(same_lot, key=lambda o: o.price)
    return min((o for o in cheaper if o.qty < current.qty), key=lambda o: o.total, default=None)


def euros(amount: float) -> str:
    return f"{amount:.2f}".replace(".", ",") + " €"


def counter_line(old: Offer, new: Offer, unit: str, *, first: bool) -> str:
    qty = f"{new.qty:g}".replace(".", ",")
    per = {"kg": "kilo", "piece": "pièce", "box": "colis", "dozen": "douzaine", "liter": "litre"}.get(unit, unit)
    amounts = {"piece": "pièce", "box": "colis", "dozen": "douzaine", "liter": "litre"}
    pack_unit = amounts.get(unit, unit)
    if new.qty > 1 and unit in ("piece", "dozen", "liter"):
        pack_unit += "s"
    if new.qty < old.qty:
        return (f"Pour alléger la facture, on peut prendre seulement {qty} {pack_unit} du même lot, "
                f"à {euros(new.price)} par {per}, soit {euros(new.total)} HT. Ce format vous irait ?")
    if first:
        return (f"Je comprends, vous surveillez votre budget. En gardant {qty} {pack_unit}, je peux descendre "
                f"à {euros(new.price)} par {per}, soit {euros(new.total)} HT. Est-ce plus proche de votre budget ?")
    return (f"Je peux encore ajuster le prix à {euros(new.price)} par {per}. Vous gardez {qty} {pack_unit} "
            f"pour {euros(new.total)} HT. On part sur ce montant ?")
