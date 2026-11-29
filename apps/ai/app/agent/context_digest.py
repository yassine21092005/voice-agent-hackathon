"""
Compact versions of the two biggest company context files, for the always-on system prompt.

    *entreprise*.md  → company in one sentence, team and suppliers one line each, competitors in one line,
                       "Règles de la maison" and "Situation au …" kept in full (today's stockouts, blocked accounts)
    *glossaire*.md   → nicknames only: "chapon → Rascasse rouge de roche". An alias that is just the name or part of it
                       ("rascasses", "rascasse rouge") is dropped: the fuzzy search already finds it. No prices
                       (prices come from the tools: the night desk must never read a tuna list price from the prompt);
                       the "ambiguous aliases", usual substitutions and seasons kept in full

Both are computed from the Markdown on each turn, so editing data/context/*.md still works live.
If a file doesn't have the expected shape, the digest is empty and the caller falls back to the full file.
"""

import re
import unicodedata

FULL_SECTIONS = ("règles de la maison", "situation")  # kept verbatim from *entreprise*.md
GLOSSARY_FULL_SECTIONS = ("alias ambigus", "substitutions", "saisonnalité")


def sections(text: str) -> tuple[str, list[tuple[str, str]]]:
    """(text before the first "## ", [(heading, body), …])."""
    parts = re.split(r"^## +(.+)$", text, flags=re.M)
    head, rest = parts[0], parts[1:]
    return head, [(rest[i].strip(), rest[i + 1].strip()) for i in range(0, len(rest), 2)]


def table_rows(body: str) -> list[list[str]]:
    """Data rows of the first Markdown table in `body` (header and separator skipped)."""
    rows = [line for line in body.splitlines() if line.lstrip().startswith("|")]
    cells = [[c.strip() for c in row.strip().strip("|").split("|")] for row in rows]
    return [r for r in cells[2:] if any(r)]


def paragraphs(text: str) -> list[str]:
    """Plain paragraphs (no heading, table, list or quote)."""
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text)]
    return [b for b in blocks if b and not b.startswith(("#", "|", "-", ">", "*"))]


def first_sentences(text: str, n: int) -> str:
    return " ".join(re.split(r"(?<=[.!?])\s+", text.strip())[:n])


def digest_company(text: str) -> str:
    head, secs = sections(text)
    out: list[str] = []
    paras = paragraphs(head)
    if paras:
        out.append(f"Entreprise : {first_sentences(paras[0], 1)}")
    for title, body in secs:
        t = title.lower()
        if t.startswith("équipe"):
            rows = [r for r in table_rows(body) if len(r) >= 3]
            out.append("Équipe :\n" + "\n".join(f"- {r[0]}, {r[1]} : {r[2]}" for r in rows))
        elif t.startswith("fournisseurs"):
            rows = [r for r in table_rows(body) if len(r) >= 5]
            out.append("Fournisseurs :\n" + "\n".join(f"- {r[1]} ({r[2]}), {r[4]}" for r in rows))
        elif t.startswith("concurrents"):
            names = [line.lstrip("-* ").strip() for line in body.splitlines() if line.strip().startswith(("-", "*"))]
            out.append(f"Concurrents : {', '.join(names)}.")
        elif t.startswith(FULL_SECTIONS):
            out.append(f"{title} :\n{body}")
    return "\n\n".join(out) if len(out) > 2 else ""


def digest_glossary(text: str) -> str:
    _, secs = sections(text)
    products: list[str] = []
    kept: list[str] = []
    for title, body in secs:
        t = title.lower()
        if t.startswith(GLOSSARY_FULL_SECTIONS):
            kept.append(f"{title} :\n{body}")
            continue
        for r in table_rows(body):
            if len(r) < 3:
                continue
            _, name, said = r[:3]  # | id | Produit | On dit | Unité | Prix | DLC |
            name = name.replace("_(hors saison)_", "(hors saison)").strip()
            if nicknames := [a for a in (x.strip() for x in said.split(",")) if a and not covered(a, name)]:
                products.append(f"{', '.join(nicknames)} → {name}")
    if not products:
        return ""
    head = "Surnoms des produits (ce que dit le client → produit ; prix : toujours via les outils) :"
    return "\n\n".join([head + "\n" + " ; ".join(products), *kept])


def fold(s: str) -> str:
    """Lowercase, no accents, no punctuation: "Saint-Pierre d'élevage" → "saint pierre d elevage"."""
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


def covered(alias: str, name: str) -> bool:
    """True when every word of the alias (singular) is in the product name: the fuzzy search finds it alone."""
    words = set(fold(name).split())
    return all(w in words or w.rstrip("sx") in words for w in fold(alias).split())


DIGESTS = {"entreprise": digest_company, "glossaire": digest_glossary}


def digest_for(file_name: str):
    """The digest function for a context file name, or None to include the file in full."""
    return next((fn for key, fn in DIGESTS.items() if key in file_name.lower()), None)
