# Salle des appels — essais et mesures

Branche de départ `fusion-v2`, commit `00495ec41bf4e09e23a2a35843a092dab1ec8ccb`. La branche de travail est `call-room-live-replay`. Les essais portent sur le grossiste fictif du kit. La base Docker de vérification est distincte des autres bases de l’équipe.

## Délais et règles

Le brief donne 24 heures à l’équipe. Le découpage conseillé réserve H20–H24 à la démo, la vidéo dure au plus deux minutes et les slides cinq minutes. La cible technique du guide est inférieure à 1,5 s jusqu’au premier son. Le seuil de 500 ms est la cible de l’équipe. Le début de l’événement et les quotas des comptes fournisseurs sont inconnus. Le budget prévu pour cette itération était de 80 minutes, dont 10 pour l’état initial, 35 pour le direct et la relecture, 20 pour les règles commerciales et la simulation, et 15 pour la vérification. Les étapes se sont chevauchées. [Inventaire avec citations](studio-delais.md) · [Brief](../BRIEF.md) · [Guide voix](../GUIDE-VOIX.md)

Le contrôle de disponibilité, les prix et le plancher restent dans le service ERP. L’agent de formation obtient ses offres par l’outil interne `rehearsal_offers`. En répétition, une acceptation place uniquement une réservation dans le registre SQLite de formation. En campagne ERP, la transaction de confirmation vérifie aussi le reliquat en fin de vie, même si d’autres lots du même article sont encore vendables. Les écritures ERP conservent leur acteur. Le jour métier provient de `meta.today`. [Règles](../AGENTS.md) · [Offres](../apps/backend/app/services/campaigns.py) · [Confirmation](../apps/backend/app/services/orders.py)

## Deux parcours opérateur

**Tester en direct.** Ouvrir Salle des appels → Tester en direct. Choisir le lot, la fourchette de remise, la marge sur coût, le ton, le rôle et le niveau. Commencer l’appel, puis cliquer sur Prendre la parole pour demander le micro. Avec un casque, parler et laisser une courte pause. Un nouveau tour coupe la lecture en cours. Le clavier fonctionne également. Pour un essai reproductible sans micro, ouvrir « Essai avec un client de synthèse » et jouer les trois répliques. Le résultat donne la transcription, le choix final, le prix du lot HT, des observations et deux suggestions. L’opérateur peut écouter et chronométrer chaque tour. Le retour analytique représente une grille déterministe, pas une évaluation humaine de l’intonation.

**Écouter la conversation.** Ouvrir Historique des essais, un résultat de projection ou une fiche d’appel de campagne, puis Écouter la conversation. Les textes disponibles avant cette version sont utilisables tant que la campagne d’origine existe encore en mémoire. Cliquer sur une ligne pour se déplacer dans la piste, changer la vitesse ou télécharger le WAV et le texte. Une réplique sans réponse peut n’avoir aucun son. Le bouton Préparer trois exemples audio lance les cas extrêmes et médian selon le montant récupéré. Une lecture synthétique est identifiée à l’écran. Un enregistrement original autorisé sur cet appareil a priorité sur la synthèse. [Studio](../apps/web/src/pages/campaigns/studio.tsx) · [Lecteur](../apps/web/src/pages/campaigns/replay.tsx)

## Comment le système a évolué

| Domaine | Avant sur fusion-v2 | Maintenant |
|---|---|---|
| Appels sortants | Produits livrables demain et périmant sous 48 h, seuil de 5 unités. Historique produit/famille sur 90 jours. Jev facultatif puis deux interlocuteurs joués par le modèle. 1–60 clients, 1–20 agents, 9 tours agent. Le « oui » après relecture pouvait confirmer une commande ERP. Événement dans l’historique client, transcription de campagne en mémoire. | Ce parcours ERP existe toujours. La priorité tient compte de la DLC, de la valeur au coût et des contacts précédents. Créneau métier simulé, un contact par client et par jour, plafonds par produit et par jour, opposition ou numéro erroné persistants. Abandon ou délai maximal annule le brouillon connu. Le studio ajoute un entraînement sans écriture commerciale et une projection déterministe. |
| Accueil et objections | L’ouverture demandait directement une quantité. Une relance était permise même après un refus. | Léa demande si le moment convient, distingue prix, quantité et fraîcheur, accepte le refus et peut proposer un rappel. Elle se présente comme assistante vocale si on le demande. Le prix et les quantités proviennent d’options ERP. Une difficulté supérieure suggère une consigne de jeu à la personne qui joue le client. |
| Voix | Soniox en flux avec vocabulaire du grossiste. Synthèse ElevenLabs en flux. Les petites phrases étaient choisies au hasard après transcription finale. | Le lot sélectionné vient en tête des indices Soniox. Temporisation d’endpoint à 650 ms. Une courte phrase préchargée peut partir 200 ms après le relâchement, pendant la transcription. Une session ne rejoue pas la même phrase d’attente. Le choix de voix et les réglages sont communs aux réponses, aux phrases préchargées et aux relectures. |
| Réécoute et confidentialité | Pas de fichier audio de campagne constitué à partir des dialogues. | Synthèse à la demande, 2 fabrications simultanées, 8 en attente ou en cours au maximum, 12 demandes de génération par navigateur et par heure. La clé inclut identité, graine, texte, voix, modèle et réglages. Un silence de 200 ms sépare les voix. Le texte et les marqueurs restent disponibles après un refus fournisseur. Les textes privés vieillissent après sept jours. L’audio humain original nécessite une case décochée par défaut et reste sur l’appareil. Le nettoyage des fichiers se fait lors des accès suivants. |
| Garde-fous du direct | Aucun parcours d’entraînement dédié. | Appel 180 s, douze prises de parole, huit démarrages par navigateur et par heure. Rappel de présence après 24 s puis fin après 40 s d’inactivité. Ticket à usage unique valable 60 s. Retenue fictive 50 s, libérée à l’abandon. Une vente fictive acceptée compte 15 minutes dans le lot de démonstration. Revalidation ERP à la relecture puis au « oui ». |

[Campagnes existantes](../apps/ai/app/services/campaigns.py) · [Dialogue en direct](../apps/ai/app/services/studio_live.py) · [Registre de simulation](../apps/ai/app/services/studio_store.py) · [Synthèse à deux voix](../apps/ai/app/services/studio_replay.py)

## Latence sur enregistrements identiques

Chrome, fournisseurs réels, même machine et même jeu de données. Une exécution par cas et version. Le temps perçu est la lecture effective dans Chrome à partir du dernier échantillon de parole rejoué. La réponse utile est mesurée au serveur jusqu’au premier octet du contenu métier. Les étapes se chevauchent. Une médiane sur davantage de répétitions serait nécessaire pour caractériser le p95.

| Scénario | Lecture avant → après, ms | Transcription, ms | Modèle et outils, ms | ERP, ms | Synthèse, premier octet, ms | Première réponse utile, ms |
|---|---:|---:|---:|---:|---:|---:|
| Bonjour | 2 727 → 220 | 2 095 → 1 408 | 1 050 → 1 719 | — | 156 → 254 | 3 242 → 3 379 |
| Nom ambigu | 2 244 → 221 | 1 572 → 1 569 | 3 297 → 1 903 | — | 196 → 166 | 5 061 → 3 092 |
| Stock | 2 220 → 215 | 1 551 → 1 561 | 3 559 → 2 385 | 183 → 192 | 143 → 155 | 5 250 → 4 100 |

Les trois premiers sons mesurés passent sous les deux cibles. L’accueil utile a pris 137 ms de plus sur cet échantillon. Les trois réponses métier dépassent 1,5 s. La cible du guide porte sur le premier son, y compris une phrase d’attente, et le service distingue les deux mesures. Une session qui a déjà utilisé toutes les phrases disponibles, un démarrage à froid ou un fournisseur en panne peuvent dépasser la cible.

Essai direct complet dans Chrome : voix synthétique client → Soniox → interprétation (Claude sur la question ouverte de budget) → ElevenLabs → lecture. Aucun micro personnel n’a servi. Les intentions explicites de permission et de refus sont déterministes. Le résultat final était « refusé ». Le bras initial de fusion-v2 n’avait pas ce parcours.

| Réplique | Lecture navigateur | STT final | Interprétation | TTS premier octet / durée cumulée |
|---|---:|---:|---:|---:|
| « Oui, je vous écoute. » | 219 ms | 1 942 ms | 2 ms | 159 / 372 ms |
| Objection de budget | 234 ms | 1 232 ms | 614 ms | 139 / 308 ms |
| « Non merci, je passe mon tour. » | 222 ms | 1 677 ms | 0 ms | 128 / 187 ms |

Deux phrases identiques par modèle, dans des ordres alternés, avec la même voix. Flash v2.5 a donné 274 et 135 ms au premier octet, puis 320 et 231 ms pour le son entier. Multilingual v2 a donné 291 et 366 ms au premier octet, puis 298 et 414 ms au total. Le gain au premier octet avec Flash était de 17 et 231 ms. On conserve Flash, la voix configurée, une stabilité de 0,5, une similarité de 0,75, le style à zéro et la vitesse à 1. Le test isole imparfaitement les effets de réseau et de chauffe. Les différences de qualité audible restent à juger à l’oreille. [Comparaison reproductible](../scripts/studio-voice-compare.py) · [Méthodologie ElevenLabs](https://elevenlabs.io/docs/eleven-api/concepts/latency-methodology) · [Endpoint Soniox](https://docs.soniox.com/stt/rt/endpoint-detection) · [Vocabulaire Soniox](https://docs.soniox.com/stt/concepts/context)

## Simulation commerciale

Lot « Pavé de saumon Label Rouge », stock à risque 304 kg, graine 17. Les probabilités illustratives tiennent compte des achats de la clientèle fictive, du profil et de la remise effective. Le modèle fait au plus un essai par client et arrête les offres qui dépassent le reliquat. L’hypothèse de coût est 0,04 € d’API et 0,02 € de téléphonie par tentative. Les projections sont des simulations texte. Les essais voix et la fabrication audio à la demande sont traités séparément. Les euros de coûts indiqués ci-dessous sont des hypothèses de campagne, sans lien avec le montant réel facturé pour les tests fournisseurs.

| Stratégie | Remise max / marge sur coût min | Appels | kg récupérés | Ventes HT | Valeur au coût | Marge | API + téléphone | Net | Bande 5–95 % du net | ROI sur frais |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Prudent | 10 % / 8 % | 6 | 12 | 248,40 € | 202,80 € | 45,60 € | 0,24 + 0,12 € | 45,24 € | −0,36 à 161,14 € | 125,67× |
| Équilibré | 18 % / 5 % | 12 | 12 | 231,12 € | 202,80 € | 28,32 € | 0,48 + 0,24 € | 27,60 € | 27,60 à 152,68 € | 38,33× |
| Écoulement | 30 % / 3 % | 20 | 58,5 | 1 018,50 € | 988,65 € | 29,85 € | 0,80 + 0,40 € | 28,65 € | 22,52 à 56,20 € | 23,88× |

La courbe suivante relie les trois points mesurés. Les étiquettes indiquent la stratégie et le volume récupéré.

```mermaid
xychart-beta
    title "Marge nette par stratégie pour la graine 17"
    x-axis ["Prudent · 12 kg", "Équilibré · 12 kg", "Écoulement · 58,5 kg"]
    y-axis "Marge nette (€)" 0 --> 50
    line [45.24, 27.60, 28.65]
```

Pour cette graine, Prudent donne la meilleure marge nette. Écoulement écoule 46,5 kg supplémentaires pour 16,59 € de marge nette en moins. Les bandes proviennent de 100 graines consécutives, au sein du modèle. Elles ne représentent pas une confiance statistique sur les acheteurs réels. Le net est la marge produit moins les frais des appels. Si tout le lot invendu aurait été détruit et son achat est déjà payé, la trésorerie incrémentale est plutôt les ventes moins les frais. Ne pas ajouter la valeur au coût à la marge. Le coût de stockage, la cannibalisation des ventes normales et les kilos par colis ne sont pas renseignés. La projection conserve l’unité de vente. [Calcul](../apps/ai/app/services/studio.py)

## Évaluation de naturel et vérifications

Grille éditoriale indicative, de 1 (gêne importante) à 5 (critère observé de manière constante). Comparaison des transcriptions, de l’ouverture précédente, des évènements de lecture et du comportement du studio. Elle ne remplace pas une écoute humaine à l’aveugle.

| Critère | Avant | Après | Observation |
|---|---:|---:|---|
| Chaleur des mots | 3 | 4 | L’accueil laisse la personne décider de poursuivre. La réclamation de retard est reformulée concrètement. |
| Clarté du message | 3 | 3 | Une offre porte sur un produit et un prix. Le modèle libre peut encore poser deux questions dans une réplique. |
| Rythme des tours | 2 | 4 | L’attente initiale est plus courte. La vitesse perçue de diction doit être écoutée. |
| Pertinence | 3 | 4 | Prix, petite quantité, rappel, mauvais numéro et refus disposent de réponses distinctes. |
| Interruption | 3 | 4 | La capture du micro est explicite. La saisie ou la prise de parole coupe le flux en cours. Pas de test avec deux personnes qui parlent réellement en même temps. |
| Prononciation audible | — | — | Normalisation des montants, unités, dates, téléphones, références et abréviations testée. Un francophone doit écouter les noms de produits et le rythme. |
| Répétition | 2 | 3 | Les sons d’attente sont exclus après usage dans la connexion. Le cadre tarifaire d’une offre peut encore reprendre la même tournure. |

À rejouer : client coopératif, client pressé, client contrarié, personne qui demande de répéter, ligne bruitée, nom ambigu, rupture et interruption pendant la relecture. Vérifier la distinction « 4,5 kg » / « 45 kg », la date limite de consommation, une réduction plafonnée, le naturel du « non » final et les silences. Pour l’intonation et la prononciation, faire noter les mêmes extraits dans un ordre caché par des francophones.

Les suites automatisées ont validé 150 tests IA, 14 tests ERP et 10 tests web. Le typage et la compilation de production ont réussi. Vite signale le poids du bundle principal partagé (605 kB minifiés). Les tests couvrent le dernier lot concurrent, les comptes isolés, le ticket à usage unique, la DLC, la limite de coût, la relecture interrompue, l’indisponibilité fournisseur, le silence, les refus, le cache et les lectures sans réponse. Les quatre enregistrements avec bruit déterministe ont terminé sans erreur. Deux répétitions simultanées ont conservé des identités et des décisions distinctes avec un stock ERP identique avant et après. Premier octet côté client sur réponse texte : 130 ms en solo, 131 et 137 ms à deux. Le test Chrome sans autorisation micro utilisait une page interdisant matériellement le microphone : le clavier a permis d’aller jusqu’à une acceptation simulée. L’affichage mobile, le téléchargement proposé, les vitesses et la réouverture d’un son en cache ont été vérifiés dans Chrome. [Tests IA](../apps/ai/tests/test_studio.py) · [Tests stock et contacts](../apps/backend/tests/test_checkout.py) · [Charge locale](../scripts/studio-load.py)

## Exploitation, données et points à valider

Aucune dépendance applicative supplémentaire. Reprendre la configuration racine du kit et le dossier de données fictives. Les micros de navigateur nécessitent HTTPS ou localhost. Le volume `AI_OUTBOX_PATH` héberge par défaut le sous-dossier `studio` ; `STUDIO_DIR` permet de le déplacer. Les six variables facultatives `STUDIO_VOICE_ENTHUSIASTIC`, `STUDIO_VOICE_NEGOTIATOR`, `STUDIO_VOICE_BUSY`, `STUDIO_VOICE_SKEPTICAL`, `STUDIO_VOICE_LOYAL` et `STUDIO_VOICE_SLOW` remplacent les voix publiques de test. N’utiliser que des voix autorisées. La reproduction de la voix d’un client ne fait pas partie de cette fonctionnalité.

Avec la pile habituelle, utiliser `make up`, puis `/campaigns`. Le port de cette copie isolée est 5185. Pour rejouer un comparatif, saisir le même lot et la graine 17 sous les trois stratégies. Les scénarios de charge et de comparaison de modèles se lancent depuis un environnement Python du service IA, avec `PYTHONPATH` pointant sur `apps/ai`. Exemple de charge locale : `python scripts/studio-load.py http://localhost:4100 http://localhost:4000 2`. Le test de modèles utilise `python scripts/studio-voice-compare.py` et consomme du crédit fournisseur.

La répétition n’appelle aucun numéro. Les horaires et l’opposition dans le kit sont des garde-fous de simulation. Avant toute téléphonie réelle, valider le segment, la pertinence professionnelle, la preuve de consentement applicable, l’information initiale, le retrait simple, la conservation et les conditions des prestataires. La CNIL traite expressément les automates d’appel et distingue particuliers et professionnels. La mention historique de Bloctel ne suffit pas à autoriser une campagne. [CNIL, automates d’appel](https://www.cnil.fr/fr/la-prospection-commerciale-par-courrier-electronique-sms-mms-et-automate-dappel) · [CNIL, évolution au 11 août 2026](https://www.cnil.fr/fr/cnil-direct/question/2724)

Priorités suivantes : (1) écoute A/B à l’aveugle et dictionnaire des noms difficiles avec Yves, effort faible ; (2) étalonnage du modèle de conversion sur des résultats autorisés et validation comptable des coûts, effort moyen ; (3) suivi partagé du consentement, retrait et politique de purge programmée avant toute téléphonie réelle, effort élevé. Le déploiement actuel du kit utilise un seul processus IA. Un déploiement multi-réplicas demanderait une file audio et un stockage d’artefacts partagés. Les anciennes transcriptions de campagne disparues avant cette version ne sont pas récupérables.
