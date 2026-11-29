# Commander de nuit à la Marée du Vieux-Port

Le client peut préparer un panier, choisir un remplacement et valider une livraison vérifiée par l’ERP. Yves retrouve au matin les demandes qui exigent un jugement commercial. Le parcours cible est la prise de commande. La comptabilité, les achats et le crédit restent du ressort des services métier existants.

## Objectifs du brief et plan

[BRIEF.md](BRIEF.md) définit le critère Smart par « propose des alternatives, gère l’ambiguïté, agit juste dans l’ERP ». Pour Fast, le jury observe « Délai fin de parole → premier son, nombre d’allers-retours modèle/outils, coût par appel ». [GUIDE-VOIX.md](GUIDE-VOIX.md) vise « moins de 1,5 s ». Le brief fixe 24 heures, évalue aussi le naturel et la pertinence du problème, et laisse au jury une appréciation qualitative de l’intelligence. Les grilles ci-dessous sont nos tests internes.

1. Sauvegarder le dossier sans les secrets, vérifier les règles et mesurer le système initial sur la même entreprise fictive.
2. Faire vérifier et réserver les quantités dans une transaction ERP, puis exposer une offre de remplacement commune aux deux canaux.
3. Lier l’accord à la dernière relecture, préserver les corrections, tracer les décisions et les demandes de rappel. Mesurer le premier son et la première réponse métier séparément.
4. Vérifier dans le navigateur la recherche, le panier, les remplacements, la confirmation et la consultation sur téléphone. Rejouer les tests.

Règles appliquées de [AGENTS.md](AGENTS.md), [ERP.md](ERP.md), [DESIGN.md](DESIGN.md) et [data/context/04-playbook-clients.md](data/context/04-playbook-clients.md) : Python/FastAPI/SQLite pour les règles, outils pour l’agent, acteur sur les écritures, contrats JSON camelCase alignés sur TypeScript, dates métier de l’ERP, contrôles du design system, données fictives, clés dans la configuration locale. Les alertes historiques restent consultables et un salarié peut prendre expressément la responsabilité d’une confirmation manuelle. La vue client et l’agent passent toujours par la validation stricte.

## Arbitrages

- **Stock.** Le stock promis est la somme des lots valables à la livraison, diminuée des réservations existantes. Les arrivages attendus sont exclus. Les doublons d’un même produit sont cumulés. La confirmation relit les lots et l’état du client sous verrou SQLite, compare le panier à la relecture et réserve en une transaction. Un nouvel envoi de la même confirmation reçoit le résultat déjà acquis. Une pénurie découverte lors d’une livraison vérifiée annule aussi la sortie partielle. [Commandes](apps/backend/app/services/orders.py) · [Stock](apps/backend/app/services/stock.py) · [Transactions](apps/backend/app/core/db.py)
- **Rupture.** Même famille, même unité, produit actif et volume suffisant pour la date. Dans cet ensemble, priorité au remplacement habituel du glossaire, puis calibre, caractéristiques partagées, origine et proximité du prix applicable au client. Deux propositions maximum, avec justification et choix explicite. Les contraintes « appeler avant », photo obligatoire et numéro de bon à contrôler peuvent nécessiter un humain. Les fiches client en texte libre ne constituent pas une liste exhaustive de contraintes médicales ou contractuelles. [Catalogue](apps/backend/app/services/catalog.py) · [Glossaire](data/context/03-glossaire-produits.md)
- **Voix.** Soniox transcrit, Claude résout l’intention et appelle les outils ERP, ElevenLabs produit le son phrase par phrase. Le modèle conserve le contexte de l’appel. Une relecture interrompue ou un « oui, mais » impose une nouvelle vérification. Le serveur peut rendre une réponse de stock simple directement depuis l’offre ERP, ce qui évite un second passage du modèle. Le cache porte sur le contexte stable et les connexions. L’agent n’utilise aucun cache de disponibilité pour confirmer. [Boucle](apps/ai/app/agent/loop.py) · [Accord](apps/ai/app/agent/checkout.py) · [Session](apps/ai/app/services/voice_session.py)
- **Nuit.** Aucune plage horaire dans le service. La file de rappels réunit réclamations, décisions bloquées, services indisponibles et rappels explicites. Une petite base SQLite locale conserve les tours tant que l’ERP ne les a pas reçus. La reprise déduplique sur l’identifiant de tour. Les enregistrements audio bruts ne sont pas archivés par cette fonction. Il faut un hôte allumé, les services disponibles et un accès réseau aux fournisseurs pour tenir une permanence. [Journal différé](apps/ai/app/services/voice_audit.py) · [Rappels ERP](apps/backend/app/services/calls.py) · [Écran d’Yves](apps/web/src/pages/calls/index.tsx)
- **Web.** Le commercial ouvre un brouillon et sa « Vue client ». Le lien temporaire porte sur une seule commande. Le client trouve un produit, compare la disponibilité à son volume, accepte un remplacement, relit le total et confirme. Le panier se met à jour quand la commande est modifiée par la voix. La reprise d’une ancienne livraison crée un nouveau brouillon au prix courant. Les routes internes du kit restent destinées à un réseau de démonstration de confiance. [Vue client](apps/web/src/pages/buyer/index.tsx) · [API du panier](apps/backend/app/routers/buyer.py) · [Commandes web](apps/web/src/pages/order-detail/index.tsx)

## Résultats observés

Comparaison appariée de quatre premiers tours en français, avec les mêmes fichiers WAV de synthèse, les vrais fournisseurs, le même jeu d’entreprise et un client WebSocket local. Chaque cas a été rejoué sur l’ancien service puis dans la copie isolée. L’origine des temps est l’envoi de fin de parole. La durée Claude inclut les outils du tour. Les phases se chevauchent. Le premier son inclut l’accusé d’attente, la première réponse métier l’exclut. Un octet reçu par le client WebSocket ne mesure pas le son émis par un haut-parleur.

| Indicateur | Avant | Après |
|---|---:|---:|
| Fin de parole → transcription finale, médiane | 1 493 ms | 1 507 ms |
| Premier texte Claude, médiane des tours avec texte | 1 938 ms (4) | 778 ms (2) |
| Boucle Claude et outils, médiane | 2 391 ms | 1 552 ms |
| Outils ERP, somme sur les quatre tours | 38 ms pour 3 appels | 63 ms pour 2 appels |
| Première synthèse → premier octet audio, médiane | 159 ms | 178 ms |
| Fin de parole → premier son serveur, médiane | 3 623 ms | 928 ms |
| Fin de parole → premier audio reçu, médiane | 3 625 ms | 931 ms |
| Fin de parole → première réponse métier, médiane | 3 623 ms | 2 796 ms |
| Tours sous 1,5 s au premier son | 0/4 | 4/4 |
| Comportements attendus sur ces premiers tours | 3/4 | 4/4 |
| Vente acceptée pour 1,5 kg en rupture, test direct de l’ERP | 1/1 | 0/1 |

| Scénario | Premier son avant → après (ms) | Première réponse métier avant → après (ms) | Observation |
|---|---:|---:|---|
| Stock de rascasse | 3 977 → 1 007 | 3 977 → 3 393 | Stock nul correctement annoncé |
| 1,5 kg de rascasse en rupture | 4 806 → 946 | 4 806 → 2 623 | L’ancien agent proposait entre autres le congre (1,33 kg). Le nouveau propose uniquement les poissons de soupe couvrant 1,5 kg. |
| « Loup » compris comme « lot » | 2 409 → 902 | 2 409 → 2 969 | Demande de clarification, aucune écriture. La réponse utile prend ici 560 ms de plus. |
| Réclamation de retard | 3 268 → 910 | 3 268 → 2 455 | Reconnaissance du problème, demande d’identité. Le nouveau service conserve une trace à traiter. |

La colonne « Après » rapporte le dernier passage complet avec audio métier sur les quatre cas. Un passage ultérieur a produit deux réponses audio complètes puis une réponse textuelle sans audio métier. ElevenLabs a ensuite renvoyé HTTP 401 avec un motif de quota épuisé, vérifié sur l’adaptateur TTS. Le chronomètre du premier son peut encore compter un accusé déjà émis. Le service conserve le texte, inscrit l’incident, demande la synthèse locale aux navigateurs compatibles et invalide une relecture vocale incomplète. La file d’Yves et la validation web restent utilisables. Le coût monétaire par appel et les performances continues de nuit restent à valider. Le banc de test attend maintenant la fin du tour si l’erreur de synthèse récupérable précède la transcription.

Les deux tours qui consultent le stock se terminent sur le résultat ERP. Claude n’y émet aucun premier jet de texte à chronométrer. Sur le dernier passage propre, chaque tour a réutilisé 22 631 jetons de préfixe Claude et généré respectivement 55, 79, 80 et 86 jetons. Les prix effectivement facturés par les trois fournisseurs n’ont pas été mesurés. Quatre observations ne suffisent pas à estimer un percentile de production.

## Vérification et reproduction

- Depuis la racine, avec Node 22+, `node scripts/voice-eval.mjs 4101` rejoue les quatre enregistrements dans la prévisualisation. `node scripts/voice-eval.mjs 4101 --noise` ajoute un bruit PCM déterministe. Remplacer 4101 par 4100 pour une installation standard. Les requêtes passent par les fournisseurs configurés et les tours sont journalisés. Chaque sortie JSON contient transcription, réponse, outils, temps serveur et temps reçu. [Script](scripts/voice-eval.mjs) · [Enregistrements fictifs](apps/ai/tests/fixtures/voice)
- Les critères de lecture sont respectivement stock nul, remplaçants tous livrables pour 1,5 kg, clarification sans écriture, réclamation reconnue et identité demandée. Les quatre variantes bruitées ont aussi satisfait ces critères. Le bruit ajouté est reproductible et ne simule pas toute une cuisine en activité.
- Parcours réel supplémentaire, au clavier sur le même WebSocket avec Claude et ElevenLabs : deux kilos de chair de moule et un colis de citrons, correction à cinq kilos, relecture puis accord au tour suivant. L’ERP contenait exactement deux lignes et une seule confirmation, pour 53,50 € HT.
- Depuis `apps/backend`, lancer `PYTHONPATH=. python tests/test_checkout.py -v` (shell POSIX). Le test crée sa propre base temporaire : dernier lot disputé par deux commandes, quantité excessive, unité erronée, date de péremption, client bloqué, photo exigée, stock modifié entre relecture et accord, reprise et livraison. Depuis `apps/ai`, lancer `uv run pytest`. Depuis la racine, lancer `pnpm --filter @kit/web test`, `make check` et `pnpm --filter @kit/web build`. [Tests ERP](apps/backend/tests/test_checkout.py) · [Tests de conversation](apps/ai/tests/test_checkout_voice.py)
- Vérification croisée sur la copie : le panier client CMD-2026-009993 était ouvert et vide. L’agent a ajouté un colis de citrons par le canal vocal. Le navigateur a affiché la ligne sans rechargement. La confirmation web a bien réservé ce panier pour 12,50 € HT. Sur un autre tour saisi au clavier, Chrome a signalé le début effectif de lecture à 1,1 s et le serveur le premier audio métier à 2,5 s. [Reçu du panier synchronisé](docs/verification/panier-synchronise.jpg)
- Dans la démo, ouvrir une commande brouillon puis **Vue client**. Rechercher « rascase », demander 1,5 kg, accepter les poissons de soupe, puis vérifier et confirmer. Le Petit Nice de Catalans déclenche à la place la consigne de rappel. Pour observer Yves, ouvrir **Rappels**. [Catalogue mobile](docs/verification/catalogue-mobile.jpg) · [Reçu de démonstration](docs/verification/commande-verifiee.jpg)

Vérifications finales : 12 tests ERP, 97 tests du service IA et 10 tests web réussis. Le typecheck TypeScript, la compilation Vite et le contrôle des composants web passent. Le build signale un fichier JavaScript initial de 604 kB minifié (187 kB gzip). La suite IA signale une dépréciation du client de test Starlette. Les preuves visuelles et les essais de commande ont été faits sur une base de démonstration isolée.

## Exploitation et suite

Le projet garde son démarrage Docker ou local. Compose crée le volume `voice-audit` pour les tours en attente. En local, le service IA utilise par défaut `apps/ai/data/voice-outbox.db`. Aucun paquet ni secret supplémentaire à installer. Le lien de panier expire au bout de douze heures réelles. La date commerciale reste celle de `/api/meta`.

1. Tester accents, silences, interruptions et bruit de cuisine sur de vrais appareils. Mesurer le premier son réellement joué, la réponse utile au 95e percentile et le coût par commande réussie.
2. Avant toute exposition Internet, authentifier les salariés, isoler les routes internes, convenir des règles d’accès et de rétention des conversations, gérer les liens clients et tester la restauration.
3. Raccorder un numéro de téléphone, superviser disponibilité et quotas, et valider avec Yves l’astreinte et les délais de rappel. Une permanence téléphonique réelle exige ces accords et cette infrastructure.
