"""Read-only campaign rehearsals. Each run has a private simulated lot and a reproducible demand model."""

import hashlib
import random
from .sales_dialogue import GOODBYE, counter_line, next_offer
from app.schemas.studio import Forecast, Moment, Offer, Sample, Setup
from app.tools import ErpClient, TOOLS, ToolContext

PROFILES = ("enthousiaste", "négociateur", "pressé", "méfiant", "fidèle", "malentendant")
REACTIONS = (
    "Avec plaisir, dites-moi.",
    "Ça dépend du prix.",
    "J’ai une minute.",
    "Il est frais, ce lot ?",
    "Bonjour Léa, je vous écoute.",
    "Vous pouvez répéter doucement ?",
)
OUTCOMES = {
    "accepté": "Oui, je confirme.",
    "refusé": "Non merci, je passe mon tour.",
    "rappel": "Rappelez-moi demain.",
    "opposition": "Ne me rappelez plus.",
    "mauvais numéro": "Vous faites erreur de numéro.",
}
CLOSINGS = {
    "accepté": "C’est noté pour cet essai. Merci et bonne journée !",
    "refusé": GOODBYE,
    "rappel": "D’accord, je note votre demande de rappel pour cet essai.",
    "opposition": "C’est bien noté, je mets fin à l’appel.",
    "mauvais numéro": "Merci de me l’avoir signalé. Bonne journée.",
}


async def plan(setup):
    ctx = ToolContext(erp=ErpClient("voice_agent", "studio-formation"), actor="voice_agent")
    return await TOOLS["rehearsal_offers"].run(
        {
            "productId": setup.product_id,
            "ceiling": setup.ceiling,
            "opening": setup.opening,
            "markup": setup.markup,
            "limit": setup.limit,
        },
        ctx,
    )


def opening(product, persona):
    if persona == "posée":
        return f"Bonjour, Léa de Marée du Vieux-Port pour un lot de {product}, avez-vous un instant ?"
    return f"Bonjour, c’est Léa de Marée du Vieux-Port pour un lot de {product}, est-ce un bon moment ?"


def pitch(offer, unit, product):
    price = f"{offer.price:.2f}".replace(".", ",")
    name = {"kg": "kilo", "piece": "pièce", "box": "colis", "dozen": "douzaine", "liter": "litre"}.get(unit, unit)
    qty = f"{offer.qty:g}".replace(".", ",")
    return f"Je peux vous proposer {qty} {unit} de {product} à {price} € par {name}. Cela vous conviendrait ?"


def examples(plan, setup, seed, detail=False):
    rng = random.Random(seed)
    remaining = plan["atRisk"]
    calls = []
    revenue = cost = qty = 0.0
    count = 0
    for buyer in plan["buyers"][: setup.limit]:
        options = [Offer(**o) for o in buyer["options"] if o["qty"] <= remaining]
        if not options:
            continue
        index = rng.randrange(len(PROFILES))
        offer = options[0]
        counters = []
        if index == 1:
            while (counter := next_offer(offer, options)) is not None:
                counters.append(counter)
                offer = counter
        chance = min(
            0.86,
            0.22
            + 0.12 * bool(buyer["orders"])
            + min(0.15, buyer["orders"] * 0.005)
            + offer.discount * 0.007
            + (0.12, -0.03, -0.12, -0.10, 0.15, -0.02)[index],
        )
        draw = rng.random()
        outcome = (
            "sans réponse"
            if draw < 0.10
            else "mauvais numéro"
            if draw < 0.12
            else "opposition"
            if draw < 0.14
            else "rappel"
            if draw < 0.25
            else "accepté"
            if rng.random() < chance
            else "refusé"
        )
        count += 1
        if outcome == "accepté":
            remaining -= offer.qty
            qty += offer.qty
            revenue += offer.total
            cost += offer.qty * plan["cost"]
        if detail:
            lines = []
            if outcome != "sans réponse":
                lines = [Moment(who="agent", text=opening(plan["product"], setup.persona), tag="ouverture")]
                if outcome in ("accepté", "refusé"):
                    lines.extend(
                        [
                            Moment(who="client", text=REACTIONS[index], tag="objection" if index in (1, 3, 5) else ""),
                            Moment(who="agent", text=pitch(options[0], plan["unit"], plan["product"]), tag="offre"),
                        ]
                    )
                    previous = options[0]
                    for step, quote in enumerate(counters):
                        objection = ("C’est encore trop cher.", "Vous pouvez descendre un peu ?", "Et un format plus petit ?")
                        lines.append(Moment(who="client", text=objection[min(step, 2)], tag="objection"))
                        lines.append(Moment(who="agent", text=counter_line(previous, quote, plan["unit"], first=step == 0), tag="objection"))
                        previous = quote
                lines.extend(
                    [
                        Moment(who="client", text=OUTCOMES[outcome], tag=outcome),
                        Moment(who="agent", text=CLOSINGS[outcome]),
                    ]
                )
            key = hashlib.sha256(
                f"{setup.model_dump_json()}:{seed}:{buyer['clientId']}:{plan['product']}:{lines}".encode()
            ).hexdigest()[:32]
            calls.append(
                Sample(
                    id=key,
                    product=plan["product"],
                    unit=plan["unit"],
                    profile=PROFILES[index],
                    offer=offer,
                    outcome=outcome,
                    lines=lines,
                    seed=seed,
                )
            )
    return calls, count, qty, revenue, cost


def forecast(plan, setup: Setup):
    calls, count, qty, revenue, cost = examples(plan, setup, setup.seed, True)
    expenses = count * (setup.api_cost + setup.phone_cost)
    net = revenue - cost - expenses
    draws = []
    for seed in range(setup.seed, setup.seed + 100):
        _, n, _, sales, purchase = examples(plan, setup, seed)
        draws.append(round(sales - purchase - n * (setup.api_cost + setup.phone_cost), 2))
    draws.sort()
    return Forecast(
        calls=calls,
        revenue=round(revenue, 2),
        margin=round(revenue - cost, 2),
        recovered_qty=round(qty, 3),
        avoided_cost=round(cost, 2),
        api_cost=round(count * setup.api_cost, 2),
        phone_cost=round(count * setup.phone_cost, 2),
        net=round(net, 2),
        roi=round(net / expenses, 2) if expenses else 0,
        interval=[draws[4], draws[94]],
        unit=plan["unit"],
    )
