"""Phase 3: compact context digests, a static system prompt, and the "Client en ligne" preload after it."""

import dataclasses

import httpx

from app.agent import caller as caller_module
from app.agent import loop as loop_module
from app.agent import prompts
from app.agent.caller import CallerState, build_caller_block
from app.agent.context_digest import covered, digest_company, digest_glossary
from app.agent.loop import run_agent
from app.clients import LLMClient, LLMRequest, LLMText, LLMToolCall
from app.clients.anthropic import AnthropicLLM
from app.clients.openai import OpenAILLM
from app.schemas import ChatMessage, DoneEvent, ToolCall, ToolResultEvent
from app.tools.erp import ErpClient
from app.tools.registry import TOOLS, ToolContext, tool

COMPANY_MD = """# Marée Test — présentation

Mareyeur de test installé au port. Deuxième phrase longue sur l'histoire.

Adresse, capital, standard.

## Chiffres clés

- 93 clients, beaucoup de chiffres.

## Histoire

- 1972 : fondation.

## Équipe

| Personne | Rôle | À savoir |
|---|---|---|
| Nathalie | Gérante | Valide les avoirs au-delà de 150 €. |
| Yves | Standard de nuit | Ne peut accorder aucune remise ni annoncer un prix de thon. |

## Fournisseurs

| id | Fournisseur | Ville | Familles | Délai | Paiement | Minimum |
|---|---|---|---|---|---|---|
| sup_1 | Criée du port | Marseille | poissons, crustacés, coquillages | J+1 | 7 j | 0 € |

## Concurrents

- Pêcheries Phocéennes
- Marée Provence

## Règles de la maison

- Le thon rouge est sous quota.

## Situation au 24/11 (à connaître)

- **Rupture** : rascasse à zéro.
"""

GLOSSARY_MD = """# Glossaire produits

Les prix sont les prix liste du jour.

## Poissons de roche

| id | Produit | On dit | Unité | Prix | DLC |
|---|---|---|---|---|---|
| prd_0001 | Rascasse rouge de roche | rascasse, rascasses, chapon, rascasse rouge | kg | 34,00 € | 2 j |
| prd_0022 | Longe de thon rouge de Méditerranée | thon rouge, thon, longe de thon | kg | 46,00 € | 3 j |
| prd_0014 | Sardine de Méditerranée _(hors saison)_ | sardines, sardinettes | kg | 6,40 € | 2 j |

## Alias ambigus : toujours lever le doute

- « loup » : de ligne ou d'élevage ?

## Substitutions habituelles

- Rascasse → Grondin

## Saisonnalité

- Sardine : hors saison.
"""


# ── context digests ──


def test_company_digest_keeps_rules_and_situation_drops_history():
    d = digest_company(COMPANY_MD)
    assert d.startswith("Entreprise : Mareyeur de test installé au port.")
    assert "Deuxième phrase" not in d and "Adresse" not in d
    assert "- Nathalie, Gérante : Valide les avoirs au-delà de 150 €." in d
    assert "- Criée du port (Marseille), J+1" in d
    assert "Concurrents : Pêcheries Phocéennes, Marée Provence." in d
    assert "Règles de la maison :\n- Le thon rouge est sous quota." in d
    assert "rascasse à zéro" in d
    assert "1972" not in d and "93 clients" not in d


def test_glossary_digest_keeps_nicknames_only_and_no_price():
    d = digest_glossary(GLOSSARY_MD)
    assert "chapon → Rascasse rouge de roche" in d
    assert "rascasses" not in d  # the fuzzy search finds it alone
    assert "sardinettes → Sardine de Méditerranée (hors saison)" in d
    assert "46,00" not in d and "€" not in d  # never a list price (tuna!) in the prompt
    assert "Longe de thon rouge" not in d  # "thon rouge", "thon", "longe de thon" are all parts of the name
    assert "Alias ambigus : toujours lever le doute :\n- « loup »" in d
    assert "Substitutions habituelles" in d and "Saisonnalité" in d


def test_alias_coverage():
    assert covered("rascasses", "Rascasse rouge de roche")
    assert covered("St Pierre", "Saint-pierre de Méditerranée") is False  # abbreviation: kept as a nickname
    assert covered("chapon", "Rascasse rouge de roche") is False


def test_unknown_shapes_fall_back_to_the_full_file(tmp_path, monkeypatch):
    folder = tmp_path / "context"
    folder.mkdir()
    (folder / "01-entreprise.md").write_text("Juste un paragraphe, pas de sections.", encoding="utf-8")
    (folder / "03-glossaire.md").write_text(GLOSSARY_MD, encoding="utf-8")
    (folder / "04-playbook.md").write_text("# Playbook\n\nTout garder.", encoding="utf-8")
    monkeypatch.setattr(prompts, "settings", dataclasses.replace(prompts.settings, data_dir=tmp_path))
    text = prompts.read_context_files()
    assert "<!-- 01-entreprise.md -->\nJuste un paragraphe" in text  # digest empty → full file
    assert "<!-- 03-glossaire.md (résumé) -->\nSurnoms des produits" in text
    assert "<!-- 04-playbook.md -->\n# Playbook\n\nTout garder." in text


# ── static system prompt ──


async def test_system_prompt_is_identical_across_turns(monkeypatch):
    async def meta():
        return {"company": "Marée Test", "today": "2026-11-24"}

    monkeypatch.setattr(prompts, "get_meta", meta)
    first = await prompts.build_system_prompt("voice")
    again = await prompts.build_system_prompt("voice")
    assert first == again
    assert "mardi 24 novembre 2026 (2026-11-24)" in first  # the business date, from the ERP (mock LLM reads it)
    assert "# Client en ligne" not in first  # per-caller facts never go in the static prompt
    assert "check_product" in first and "Thon rouge : n'annonce JAMAIS de prix" in first
    assert "Aucune remise" in first and "150 euros" in first


# ── who is on the line ──


def ok(call_id: str, name: str, result) -> ToolResultEvent:
    return ToolResultEvent(call_id=call_id, name=name, ok=True, result=result, ms=1)


def test_caller_identified_by_a_client_id_argument():
    state = CallerState()
    calls = [ToolCall(id="1", name="check_product", arguments={"query": "loup", "clientId": "cli_0003"})]
    assert state.update(calls, [ok("1", "check_product", {})]) == "cli_0003"
    assert state.update(calls, [ok("1", "check_product", {})]) is None  # same client: nothing to rebuild


def test_caller_identified_by_a_clear_client_search_hit_only():
    state = CallerState()
    search = [ToolCall(id="1", name="search", arguments={"query": "malmousque"})]
    three = [{"type": "client", "id": f"cli_{i}", "score": 80} for i in range(3)]
    assert state.update(search, [ok("1", "search", three)]) is None  # three clients at 80: ask, don't guess
    weak = [{"type": "product", "id": "prd_3", "score": 43}, {"type": "client", "id": "cli_1", "score": 37}]
    assert state.update(search, [ok("1", "search", weak)]) is None  # "céline toinou": too weak
    fanal = [
        {"type": "client", "id": "cli_0007", "score": 80},
        {"type": "supplier", "id": "sup_0008", "score": 43},
        {"type": "client", "id": "cli_0017", "score": 43},
    ]
    assert state.update(search, [ok("1", "search", fanal)]) == "cli_0007"
    assert state.update(search, [ok("1", "search", [{"type": "client", "id": "cli_9", "score": 95}])]) is None  # search never switches
    assert CallerState().update(search, [ok("1", "search", [{"type": "client", "id": "cli_5"}])]) == "cli_5"  # no score: single hit


def test_failed_call_does_not_identify():
    state = CallerState()
    calls = [ToolCall(id="1", name="get_client", arguments={"clientId": "cli_0001"})]
    failed = ToolResultEvent(call_id="1", name="get_client", ok=False, result={"error": "x"}, ms=1)
    assert state.update(calls, [failed]) is None and state.client_id is None


PERSONA = """# Chez Test (C0001, `cli_0001`)

| | |
|---|---|
| Tempérament | exigeant, râleur |

## Les personnes

- **Céline Grimaldi** — Fille · 06 28 70 15 33 · celine@test.fr
  - Tics : « Comme d'habitude. » · « La même chose que mardi. »

Fiche CRM : _Aucune substitution._

## Ce qui les agace

- Toute substitution

## Comment leur parler

- Le tutoyer.
"""


async def test_caller_block(tmp_path, monkeypatch):
    clients_dir = tmp_path / "context" / "clients"
    clients_dir.mkdir(parents=True)
    (clients_dir / "c0001-chez-test.md").write_text(PERSONA, encoding="utf-8")
    monkeypatch.setattr(caller_module, "settings", dataclasses.replace(caller_module.settings, data_dir=tmp_path))

    async def meta():
        return {"today": "2026-11-24"}

    monkeypatch.setattr(caller_module, "get_meta", meta)
    client = {
        "id": "cli_0001", "code": "C0001", "name": "Chez Test", "type": "restaurant", "zone": "Vieux-Port",
        "deliveryDays": ["mon", "sat"], "salesRep": "Sofiane", "status": "blocked", "outstanding": 6000.0,
        "creditLimit": 5000.0, "overdue": 1200.5, "paymentTermsDays": 15, "preferences": "Aucune substitution.",
        "notes": [{"at": "2026-07-23T10:00:00Z", "author": "Sofiane", "text": "Appeler avant 4 h."}],
        "usual": [{"productName": "Rascasse", "unit": "kg", "avgQty": 3.9, "lastQty": 3.5}],
        "recentOrders": [
            {"id": "ord_today", "number": "CMD-1", "status": "prepared", "deliveryDate": "2026-11-24"},
            {"id": "ord_next", "number": "CMD-2", "status": "confirmed", "deliveryDate": "2026-11-25"},
            {"id": "ord_old", "number": "CMD-0", "status": "invoiced", "deliveryDate": "2026-11-20"},
        ],
    }  # fmt: skip
    events = [
        {"at": "2026-11-23T08:00:00Z", "title": "Rupture : rascasse", "status": "open", "orderNumber": "CMD-0"},
        {"at": "2026-10-01T08:00:00Z", "title": "Vieux dossier", "status": "resolved"},
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=events if request.url.path.endswith("/events") else client)

    erp = ErpClient("voice_agent", base_url="http://erp", http=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    block = await build_caller_block("cli_0001", erp)
    assert block.startswith("# Client en ligne : Chez Test (id cli_0001)")
    assert "livré lun, sam" in block
    assert "COMPTE BLOQUÉ" in block and "AU-DESSUS DU PLAFOND" in block
    assert "06 28" not in block and "celine@test.fr" not in block  # no contact details
    assert "« Comme d'habitude. » · « La même chose que mardi. »" in block  # both tics kept
    assert "Fiche CRM" not in block  # same as the ERP preferences
    assert "Rascasse 3,5 kg (moy. 3,9)" in block
    assert "CMD-2 (id ord_next) livraison 2026-11-25, confirmée" in block
    assert "ord_today" not in block and "ord_old" not in block
    assert "Rupture : rascasse (commande CMD-0)" in block and "Vieux dossier" not in block


# ── where the block goes: after the static prefix ──


def test_anthropic_puts_the_caller_after_the_cached_system_block():
    req = LLMRequest(system="STATIQUE", messages=[ChatMessage(role="user", content="allô")], context="# Client en ligne : X")
    body = AnthropicLLM("m", "k").build_body(req)
    assert body["system"] == [
        {"type": "text", "text": "STATIQUE", "cache_control": {"type": "ephemeral"}},
        {"type": "text", "text": "# Client en ligne : X"},
    ]
    without = AnthropicLLM("m", "k").build_body(LLMRequest(system="STATIQUE", messages=req.messages))
    assert without["system"] == body["system"][:1]  # same cached first block with or without a caller


def test_openai_appends_the_caller_after_the_static_prefix():
    req = LLMRequest(system="STATIQUE", messages=[], context="# Client en ligne : X")
    assert OpenAILLM("m", "k").build_body(req)["messages"][0]["content"] == "STATIQUE\n\n# Client en ligne : X"
    assert OpenAILLM("m", "k").build_body(LLMRequest(system="STATIQUE", messages=[]))["messages"][0]["content"] == "STATIQUE"


class ScriptedLLM(LLMClient):
    """Step 1: calls the tool; step 2: answers. Records every request (system and context)."""

    provider, model = "test", "test"

    def __init__(self):
        self.requests: list[tuple[str, str | None]] = []

    async def stream(self, request: LLMRequest):
        self.requests.append((request.system, request.context))
        if len(self.requests) == 1:
            yield LLMToolCall(ToolCall(id="c1", name="demo_identify", arguments={"clientId": "cli_0001"}))
        else:
            yield LLMText("Salut Céline !")


async def test_loop_preloads_the_caller_for_the_next_model_call(monkeypatch):
    @tool(name="demo_identify")
    async def demo_identify(ctx: ToolContext, client_id: str) -> dict:
        """Identify a client (test)."""
        return {"id": client_id}

    async def fake_prompt(mode, actor_name=None):
        return "STATIQUE"

    async def fake_block(client_id, erp):
        return f"# Client en ligne : {client_id}"

    monkeypatch.setattr(loop_module, "build_system_prompt", fake_prompt)
    monkeypatch.setattr(caller_module, "build_caller_block", fake_block)
    try:
        llm, state = ScriptedLLM(), CallerState()
        messages = [ChatMessage(role="user", content="c'est Céline de chez Toinou")]
        events = [ev async for ev in run_agent(messages, llm=llm, tools=[demo_identify], mode="voice", caller=state)]
        assert isinstance(events[-1], DoneEvent)
        assert llm.requests == [("STATIQUE", None), ("STATIQUE", "# Client en ligne : cli_0001")]
        assert state.client_id == "cli_0001"

        # next turn: the block is there from the first model call, the system prompt hasn't changed
        llm2 = ScriptedLLM()
        llm2.requests.append(("", None))  # skip the tool step
        messages.append(ChatMessage(role="user", content="comme d'habitude"))
        [ev async for ev in run_agent(messages, llm=llm2, tools=[demo_identify], mode="voice", caller=state)]
        assert llm2.requests[1] == ("STATIQUE", "# Client en ligne : cli_0001")
    finally:
        TOOLS.pop("demo_identify")
