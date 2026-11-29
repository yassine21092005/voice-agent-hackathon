# Comparaison des sources de Prévisions

Référence du premier tour `ee20f7e` et version intégrée `ed5e369` (24 novembre 2026 à 07 h 50, heure de Paris). L’API GitHub du propriétaire listait deux dépôts publics. Les deux versions de Prévisions sont des branches de `team17`. L’inventaire ci-dessous porte sur ce qui était accessible à la vérification. [Différence des cinq commits](https://github.com/aymanebouhsain-lgtm/team17/compare/ee20f7e...ed5e369)

## Dépôts et branches

| Dépôt ou branche | Tête | Ce qu’elle apporte |
|---|---|---|
| team17 / prevision | ed5e369 | Branche la plus récente. Source des alertes et du rejeu. |
| team17 / prevision-ancienne | ee20f7e | Modèle HAR, outils et page du premier tour. |
| team17 / fusion-v2 | 00495ec | Fusion du panier, de la voix, de Jev et de la salle des appels. Antérieure aux deux versions de Prévisions. |
| team17 / voice-erp-kit-import | 8c92986 | Import sous un sous-dossier, fiches clients, anciennes versions du kit. |
| team17 / main et ayoub_web | 03cb95e | Même commit du standard de nuit. |
| crossasset-vol / main | 1cdfaa8 | Variance de cinq classes d’actifs financiers. Derniers changements de présentation des notebooks et de documentation de data.py. |

## Les cinq commits amont

| Commit | Modification principale |
|---|---|
| a205248 | Parcours Haiku, contexte d’appelant, comptes bloqués, actions et messages courts, dates, contrôles de commande et tests. |
| 35f27bd | Suppression de la narration des étapes internes par le modèle et tests dédiés. |
| 4f58fd5 | Rejeu et diagnostic des alertes, signaux de rupture, types et tableaux web, figures, règles des outils vocaux. |
| a0c0a77 | Explication de l’hypothèse d’achat et suppression des noms d’outils dans les réponses. |
| ed5e369 | Corrélation présentée avec prudence, signaux connus surlignés, corrections de trois figures et documentation d’Aymane. |

## Décisions d’intégration

| Décision | Changement et portée | Motif |
|---|---|---|
| ADOPT | Rejouer six mois, la veille à 4 h, avec la règle de rupture observée « ligne servie à moins de 50 % ». Trois indicateurs, tableau des six signaux, causes et déclencheurs. | Permet d’estimer le coût des fausses alertes à partir de commandes livrées. Le calcul reste dans le worker achats. |
| ADOPT | Fréquence de réception et règle d’effondrement des arrivages limitée aux produits livrés au moins 90 % des jours ouverts sur 78 jours de livraison. Comparaison avec l’ancienne règle. | Évite de pénaliser les fournisseurs dont le calendrier est naturellement espacé. Les autres coefficients, seuils, ratios de demande et de stock de la règle amont sont disponibles pour reproduire le rejeu. |
| ADOPT | Diagnostic de demande HAR, moyennes simples, jour de semaine et saison, aux horizons 1, 6 et 12 jours. Comparaison hebdomadaire, couverture des bandes et observations sur les poissons de roche. | Un acheteur peut distinguer une erreur de demande d’une erreur d’alerte. Le score sur dix produits est présenté avec son protocole propre. |
| ADAPT | Présentation « Risques / Méthode », formulation prudente, arrivages supposés signalés, colonnes pour les seuls jours avec une commande et signal combiné mis en évidence. | Préserve les commandes confirmées, les quatre niveaux de risque, la DLC, les dates de réassort et les intervalles de la version locale. Les tableaux sont calculés sur l’ERP ouvert. |
| ADAPT | Nouveaux champs du rejeu, origine et fin, journées-produit, ruptures, semaines, taux de base, niveaux, précision, rappel, faux positifs hebdomadaires, déclencheurs, signaux et jours commandés, catégories observées et résultats par produit. | Contrats de données dédiés au service en lecture seule. Ajout local d’un intervalle de Wilson à 90 % pour les alertes élevées. |
| ADAPT | Simulation d’hypothèses achats demandée en complément. La source a un rejeu fixe dans Prévisions et un simulateur de **prix** indépendant dans `pages/prices/simulator.tsx`. | Un onglet distinct permet de tester la demande, les livraisons et le seuil d’achat, de conserver deux hypothèses et d’exporter. Les résultats de simulation restent séparés de la validation sur le passé. |
| SKIP | Application de l’hypothèse « l’acheteur couvre la demande » au tableau des achats et conversion de `signals` / `knownShortage` en alertes clients. | L’hypothèse est intégrée au rejeu de référence. L’appliquer au stock réellement attendu ferait passer des réceptions hypothétiques pour des engagements ; les communications vocales sont protégées. |
| SKIP | Huit PNG pour le jury (méthodes, semaine, demande/arrivages les jours de rupture, saison, rouget, carte, précision/rappel) et le script Matplotlib pour les reproduire. | Figures consultables dans la source. Les charger ici figerait les chiffres et augmenterait le poids du site. Aucun manifeste ou verrou de dépendances amont n’a changé. |
| SKIP | Haiku, réglages LLM et streaming, narration, fillers, contexte d’appelant, refus d’un compte bloqué, vérification d’affirmations ERP, suppression des noms d’outils, calendrier, appariement de l’historique et outils à réponse courte, avec leurs tests. | Touchent la salle, ses contrats ou le chemin vocal. L’évaluation amont portait sur un petit nombre de tours. |
| SKIP | Nouvelle route de vérification du stock d’une commande et intégration dans les outils d’appel. | Le rejeu travaille sur le passé et les hypothèses achats n’engagent aucun stock. Cette nouvelle route élargirait le périmètre partagé. |
| SKIP | Fusion du panier, campagnes, acheteur, rappels, composants partagés, Jev et import de contexte plus anciens. | Les fonctions utiles sont déjà dans la base locale ou dans le périmètre protégé. Réimporter écraserait des améliorations plus récentes. |
| SKIP | Modèles et notebooks de volatilité de crossasset-vol. | Portent sur des prix financiers, sans données sur les colis, réceptions ou DLC de l’ERP. |

## Comparaison directe

Les deux versions utilisent les mêmes caractéristiques de demande. L’amont ajoute surtout la mesure d’un signal sur le lendemain. La version locale disposait déjà de la projection de lots par DLC, des engagements, des délais fournisseurs, d’un risque avant réassort, d’une recommandation chiffrée, des scénarios de résidus à graine fixe et de l’export des achats du jour. Elle conservait aussi un état indéterminé en historique insuffisant. Le deuxième tour conserve ces fonctions, récupère l’évaluation rétrospective et ajoute les variations d’hypothèses en lecture seule.

L’amont affiche également une carte par jour et des graphiques saisonniers préexistants. La demande de ce tour visait les nouveautés depuis `ee20f7e`. La réplication complète de ces anciennes vues reste une option. La source ne propose ni curseur achat, ni présélection de promotion, ni sauvegarde de scénarios de rupture.

## Inventaire fichier par fichier des différences amont

| Fichier | État | Décision |
|---|---|---|
| `DECISIONS.md` | Modification | ADAPT · attribution, protocole, résultats et limites documentés. |
| `apps/ai/app/agent/blocked.py` | Ajout | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/app/agent/caller.py` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/app/agent/checkout.py` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/app/agent/loop.py` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/app/agent/prompts.py` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/app/agent/voice_guard.py` | Ajout | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/app/clients/__init__.py` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/app/clients/anthropic.py` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/app/clients/base.py` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/app/clients/openai.py` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/app/schemas/chat.py` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/app/services/fillers.py` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/app/services/voice_session.py` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/app/tools/__init__.py` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/app/tools/calls.py` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/app/tools/catalog.py` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/app/tools/dates.py` | Ajout | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/app/tools/forecast.py` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/app/tools/history.py` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/app/tools/orders.py` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/app/tools/registry.py` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/tests/test_clients.py` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/tests/test_forecast_tool.py` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/tests/test_guard_erp_truth.py` | Ajout | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/tests/test_haiku_discipline.py` | Ajout | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/tests/test_history_pairing.py` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/tests/test_short_turns.py` | Ajout | SKIP · API commande ou chemin vocal protégé. |
| `apps/ai/tests/test_step_narration.py` | Ajout | SKIP · API commande ou chemin vocal protégé. |
| `apps/backend/app/routers/orders.py` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `apps/backend/app/schemas/views.py` | Modification | ADAPT · écran, signaux ou contrat du rejeu dans Prévisions. |
| `apps/backend/app/services/forecast.py` | Modification | ADAPT · écran, signaux ou contrat du rejeu dans Prévisions. |
| `apps/backend/app/services/forecast_backtest.py` | Modification | ADOPT · règles de référence et validation historique. |
| `apps/backend/app/services/forecast_model.py` | Modification | ADOPT · règles de référence et validation historique. |
| `apps/backend/app/services/orders.py` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `apps/backend/tests/test_forecast.py` | Modification | ADAPT · tests des seuils, parité et données limites. |
| `apps/web/src/pages/forecast/index.tsx` | Modification | ADAPT · écran, signaux ou contrat du rejeu dans Prévisions. |
| `apps/web/src/pages/forecast/method-charts.tsx` | Modification | ADAPT · écran, signaux ou contrat du rejeu dans Prévisions. |
| `docs/DECISIONS-aymane.md` | Ajout | ADAPT · attribution, protocole, résultats et limites documentés. |
| `docs/forecast/a-erreur-par-methode.png` | Ajout | SKIP · figure ou script hors ligne disponible dans la source. |
| `docs/forecast/b-erreur-jour-semaine.png` | Ajout | SKIP · figure ou script hors ligne disponible dans la source. |
| `docs/forecast/c-demande-jours-de-rupture.png` | Ajout | SKIP · figure ou script hors ligne disponible dans la source. |
| `docs/forecast/d-arrivages-jours-de-rupture.png` | Ajout | SKIP · figure ou script hors ligne disponible dans la source. |
| `docs/forecast/e-saisonnalite.png` | Ajout | SKIP · figure ou script hors ligne disponible dans la source. |
| `docs/forecast/f-prevision-rouget.png` | Ajout | SKIP · figure ou script hors ligne disponible dans la source. |
| `docs/forecast/g-carte-des-risques.png` | Ajout | SKIP · figure ou script hors ligne disponible dans la source. |
| `docs/forecast/h-alertes-precision-rappel.png` | Ajout | SKIP · figure ou script hors ligne disponible dans la source. |
| `packages/shared/src/ai.ts` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `packages/shared/src/api.ts` | Modification | SKIP · API commande ou chemin vocal protégé. |
| `packages/shared/src/forecast.ts` | Modification | ADAPT · écran, signaux ou contrat du rejeu dans Prévisions. |
| `scripts/forecast_figures.py` | Ajout | SKIP · figure ou script hors ligne disponible dans la source. |
