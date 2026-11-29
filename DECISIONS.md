# DECISIONS — équipe 17 · Marée du Vieux-Port

Journal des décisions de l'équipe (le jury le lira). On note chaque choix important : quoi, pourquoi, ce qu'on a essayé et abandonné.

---

## 1. Le problème choisi : la prise de commande de nuit

**Un agent vocal qui prend les commandes téléphoniques du soir, à la place de (ou en renfort de) Yves Pastor, le standard de nuit (20 h – 4 h).**

### Qui appelle qui, et quand

- **Qui appelle** : les restaurants (bouillabaisse, tables de chef), les poissonneries et étals, les brasseries, les cantines et les hôtels. Souvent la personne de salle ou de cuisine, entre 22 h et 2 h, après le service (« comme d'habitude », « tu me mets la même chose que mardi »).
- **Qui répond** : Yves Pastor, seul, de 20 h à 4 h. Il saisit la commande à la main dans l'ERP.
- **Pour quand** : la livraison du lendemain matin. Le camion part avant 4 h, donc tout se joue dans la nuit : une rupture non annoncée avant le départ du camion, c'est un client qui l'apprend par le chauffeur.

### Ce que ça coûte aujourd'hui

Chiffres de `data/context/01-entreprise.md` (12 mois, 10 962 commandes livrées, 12 660 k€ HT, panier moyen ~1 155 € HT) et recalculés sur `data/seed/orders.json` (commandes livrées ou facturées depuis le 25/11/2025) :

| Constat | Chiffre | Source |
|---|---|---|
| Le téléphone est le premier canal de commande | **45 %** des commandes (4 933 commandes, ~5,0 M€ HT) | fiche entreprise + seed |
| Un seul opérateur de nuit | Yves a saisi **3 175 commandes** (~2,5 M€ HT) à lui seul | seed (`createdBy = yves`) |
| Les appels se concentrent la nuit | ~61 % des commandes téléphone sont saisies entre 19 h et 1 h UTC (≈ 20 h – 2 h, heure de Marseille) | seed (`createdAt`) |
| Yves est limité par les règles de la maison | aucune remise, aucun prix de thon annoncé | fiche entreprise, `05-prix-et-credit.md` |
| Les ruptures de poissons de roche font mal | **47 réclamations « Rupture … non livré »** sur 12 mois : rascasse (13), rouget de roche (10), saint-pierre (6), vive (4), grondin (4) | seed (`clientEvents`) |
| La charte bouillabaisse exige du poisson du jour | une dizaine de restaurants sous charte depuis 2016 : une rascasse manquante, ce sont des clients qui retirent la bouillabaisse de la carte | fiche entreprise |

Lecture : un humain seul, la nuit, avec une file d'appels qui arrivent tous entre 22 h et 1 h, une saisie manuelle et des règles à respecter de mémoire (substitutions, comptes bloqués, encours). Un appel qui sonne dans le vide est une commande qui part chez un concurrent (Pêcheries Phocéennes, Marée Provence Distribution…). Une erreur de saisie est un litige le lendemain.

### Ce que l'agent change

1. **Il décroche toujours** (plusieurs appels en parallèle, 20 h – 4 h), et il est le même à minuit qu'à 22 h.
2. **Il connaît le client** : « comme d'habitude » devient un panier proposé à partir des dernières commandes, avec ses quantités et ses prix négociés.
3. **Il vérifie avant de promettre** : stock réel, ruptures du jour (rascasse, thon rouge…), statut du compte et encours.
4. **Il annonce la rupture AVANT le départ du camion**, et respecte les clients « zéro substitution » (Chez Toinou, La Table de Malmousque, Le Petit Nice de Goudes…).
5. **Il tient les règles de la maison** comme Yves : pas de remise, pas de prix de thon, compte bloqué = on prend le message et on ne promet rien, avoir > 150 € = rappel de Nathalie.
6. **Il relit la commande à voix haute** (produits, quantités, jour de livraison) et ne confirme qu'après un accord explicite.
7. **Il écrit directement dans l'ERP** (acteur `voice_agent`) : plus de ressaisie, et l'équipe du matin (Karima, les commerciaux) voit la commande et les messages dès 6 h.

### Pourquoi celui-là et pas un autre

- C'est **le cas le plus fréquent** (le téléphone = 45 % des commandes) et **le plus répétitif** (les clients commandent presque tous les mêmes produits), donc le plus rentable à automatiser.
- C'est **un vrai métier de nuit** : un seul humain, pas de remplaçant, pas de sauvegarde. L'agent ne vole le travail de personne : il double Yves, qui reste le recours pour les cas sensibles.
- Il **couvre tous les cas difficiles du jury** : client ambigu, produit en rupture, client bloqué, changement d'avis, demande de remise.
- Le périmètre est **fermé et testable** : 8 scénarios écrits (`tests/scenarios.md`), un état attendu dans l'ERP pour chacun.

### Ce qu'on ne fait pas (hors périmètre)

Appels sortants vers les fournisseurs et les transporteurs, prospection, relances de paiement, avoirs (au-delà d'enregistrer la réclamation et de promettre un rappel).

---

## 2. Les trois axes du jury et notre réponse

| Axe | Ce qu'on vise | Comment on s'y prend |
|---|---|---|
| **Smart** | Il connaît le client et ne se trompe pas dans l'ERP. | Fiche du client chargée dès qu'il est identifié (persona, panier habituel, encours, réclamations ouvertes) ; outil composite `check_product` (recherche floue + stock + prix du client + alternatives en un appel) ; outils de modification de ligne et d'annulation pour les changements d'avis ; règles métier dans le prompt : zéro substitution sans accord, comptes bloqués, pas de remise, pas de prix de thon ; ambiguïté (« le loup ») levée par UNE question. |
| **Fast** | Pas de blanc gênant entre la fin de parole et le premier son. | Modèle rapide dédié à la voix (`VOICE_LLM_MODEL`, Haiku) ; prompt système statique pour garder le cache de prompt ; contexte allégé (résumés à la place des fiches entières) ; moins d'allers-retours grâce à `check_product` (outils lancés en parallèle) ; phrase d'attente pré-synthétisée (« Je regarde. ») seulement si la réponse tarde plus de ~600 ms ; mesures par tour dans un journal JSONL. |
| **Natural** | On oublie que c'est une machine. | Phrases courtes, une seule question à la fois ; nombres et unités dits à l'oral (« douze kilos », « dix-huit euros cinquante ») ; relecture de la commande avec le jour de livraison ; ton adapté à la fiche (tutoiement chez Toinou, « Chef » chez Malmousque, formel à l'hôtel) ; interruption (barge-in) qui coupe aussi la phrase d'attente. |

---

## 3. Choix techniques

### Phase 1 — Cadrage

- Problème retenu : la prise de commande téléphonique de nuit (section 1). Chiffres tirés de `01-entreprise.md` et recalculés sur `data/seed/`.
- 8 scénarios de test dans `tests/scenarios.md`, tous construits sur de vraies fiches clients et sur l'état réel du seed au 24/11 (rascasse et thon rouge en rupture, Le Fanal bloqué, commande de Toinou déjà prévue pour le 25/11).

### Phase 2 — Outils manquants

- **Pourquoi** : l'ERP savait déjà modifier une ligne, annuler une commande ou donner l'encours, mais l'agent n'avait pas d'outil pour le faire. Sans ces outils, un « non, mets trois kilos plutôt » finissait en deuxième commande.
- Nouveaux outils : `update_order_line`, `remove_order_line`, `cancel_order`, `get_recent_orders` (lignes résumées en une phrase : « Rascasse 3.5 kg »), `repeat_order` (« la même chose que mardi », prix recalculés par l'ERP, produits devenus inactifs écartés et signalés), `get_client_balance` (encours, plafond, factures échues, bloqué).
- **Outil composite `check_product`** : recherche floue + stock + prix du client + remplaçants en UN appel, avec stock et prix lancés en parallèle (`asyncio.gather`). Il signale `ambiguous` quand plusieurs produits sont proches (« le loup » → ligne, élevage, filet) pour que l'agent pose une question au lieu de deviner. Un stock négatif (sur-réservé) est ramené à 0 pour ne jamais dire « moins quatre kilos ».
- Aucune règle métier dans le service IA : prix, stock et crédit restent calculés par le backend. À noter : l'ERP ne bloque pas la confirmation d'un client bloqué (simple alerte), c'est donc le prompt qui l'interdit.

### Phase 3 — Prompt et contexte

- **Règles vocales réécrites** pour le standard de nuit : déroulé d'appel (identifier, proposer « comme d'habitude », `check_product`, rupture annoncée tout de suite, jour de livraison, relecture, « oui » explicite) et règles de la maison d'Yves (pas de remise, pas de prix de thon, compte bloqué = message sans promesse, avoir > 150 € = Nathalie).
- **Contexte permanent allégé** : `01-entreprise` et `03-glossaire` sont remplacés par des résumés calculés à la volée (`agent/context_digest.py`) : équipe et fournisseurs en une ligne, seulement les vrais surnoms de produits (« chapon → Rascasse »), plus aucun prix catalogue dans le prompt (le prix du thon ne peut plus fuiter). Règles de la maison et situation du jour gardées en entier. Prompt système : 36,0 k → 28,4 k caractères en vocal (≈ 9,3 k → 7,3 k tokens), 35,3 k → 24,2 k en chat.
- **Prompt statique** : mêmes octets à chaque tour et pour chaque appelant, pour que le cache de prompt fonctionne.
- **Préchargement du client en ligne** (`agent/caller.py`) : dès qu'un client est identifié (un appel d'outil avec son `clientId`, ou une recherche où un client se détache nettement par son score), l'agent reçoit un bloc « Client en ligne » : manière de parler, préférences, panier habituel, compte (bloqué ?), commandes déjà prévues, dossiers ouverts. **Placé APRÈS le prompt statique** (2ᵉ bloc système chez Anthropic, après le point de cache) et non dedans : le préfixe outils + système reste en cache pour tous les appels ; seule la partie conversation est remise en cache, une fois.
- L'outil `search` renvoie maintenant un score : une recherche ambiguë (« Malmousque » = 3 clients à 80) n'identifie personne et l'agent demande lequel.

### Phase 4 — Latence

- **`VOICE_LLM_MODEL`** : un modèle dédié au mode vocal (ex. `claude-haiku-5-5`) sur le même fournisseur, pendant que le chat garde `LLM_MODEL`. Vide = même modèle.
- **Phrase d'attente pré-synthétisée** (`services/fillers.py`) : « Je regarde. », « Un instant. », « Je vérifie. » sont synthétisées une seule fois au démarrage (en tâche de fond), puis rejouées depuis la mémoire seulement si l'agent n'a rien dit 600 ms après la transcription finale. Pas d'aller-retour TTS, pas de tokens ni d'étape modèle en plus ; le prompt n'en demande plus au modèle. Une interruption (barge-in) la coupe comme le reste de la réponse.
- **Journal par tour** (`services/turn_log.py`, `apps/ai/logs/turns-AAAA-MM-JJ.jsonl`, ignoré par git) : STT, premier token, premier son (avec la phrase d'attente) et premier son de la vraie réponse, nombre et noms d'outils, tokens (dont cache), client, ce qui a été entendu et dit. C'est la source de la section « Mesures ».

---

## 4. Ce qui a marché / pas marché

### Ce qui a marché

_(à remplir)_

### Ce qui n'a pas marché

_(à remplir)_

---

## 5. Mesures

_(à remplir : latence fin de parole → premier son, nombre d'appels d'outils, tokens et coût par appel, taux de réussite des 8 scénarios de `tests/scenarios.md`)_

Source : `apps/ai/logs/turns-*.jsonl`, une ligne par tour vocal. Champs utiles : `firstAudioMs` (fin de parole → premier son, phrase d'attente comprise : le chiffre du jury), `answerAudioMs` (→ premier son de la vraie réponse), `toolCount`, `inputTokens` / `outputTokens` / `cacheReadTokens`, `outcome` (`done`, `interrupted`, `error`). Les essais avec les fournisseurs factices (mock) ne comptent pas : seules les mesures avec les vraies clés vont ici.

## Studio anti-gaspi

La répétition vocale et les projections utilisent des offres vérifiées de l’ERP et un registre de stock fictif distinct. Les campagnes qui écrivent dans l’ERP gardent la confirmation transactionnelle. Les trois premiers sons du studio ont été lus à 219, 234 et 222 ms dans Chrome. La réponse métier dépend ensuite de Soniox et du modèle. Les trois stratégies, les mesures avant/après et la grille d’écoute figurent dans [le bilan du studio](docs/studio-mesures.md).
