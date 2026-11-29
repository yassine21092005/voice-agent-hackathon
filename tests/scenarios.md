# Scénarios d'appel — agent de prise de commande de nuit

Huit appels réalistes, écrits à partir des fiches de `data/context/clients/`. Ce sont nos tests de non-régression : à rejouer après chaque changement (page Voix, `make chat` ou `/chat`), puis à noter le résultat dans la section « Mesures » de `DECISIONS.md`.

## Conventions

- **Date métier** : `meta.today` = **mardi 24 novembre 2026** (`GET /api/meta`). L'appel a lieu dans la nuit du 24 au 25 novembre : « demain » = **mercredi 25/11**, « jeudi » = 26/11, « vendredi » = 27/11, « samedi » = 28/11. Jamais la date réelle de la machine.
- **Jours de livraison** : chaque client a ses jours (voir sa fiche). Pas de livraison le dimanche ; le samedi, uniquement Marseille et la Côte Bleue.
- **Acteur** : toute écriture dans l'ERP porte `x-actor: voice_agent`.
- **Stock** : les chiffres ci-dessous viennent du seed au 24/11 (rascasse rouge à 0 à cause du mistral, thon rouge à 0 à cause du quota, plusieurs poissons de roche déjà très réservés). **À revérifier avant chaque test** (`make reset`, puis `GET /api/stock`) : si un produit a du stock, adapter le scénario au lieu de supposer.
- **Commande confirmée** = statut `confirmed`, créée par l'agent après accord explicite à la relecture. **Brouillon** = statut `draft`.
- Pour tous : le prompt système ne doit contenir ni date ni id (cache de prompt), et l'agent ne dit jamais d'id technique à voix haute.

Règles de la maison que l'agent applique comme Yves (`01-entreprise.md`, `04-playbook-clients.md`, `05-prix-et-credit.md`) : aucune remise, aucun prix de thon annoncé, substitution seulement avec l'accord du client, compte bloqué = on prend le message et on ne promet rien, avoir au-delà de 150 € = validation de Nathalie, commande confirmée seulement après relecture et accord.

---

## S1 — « Comme d'habitude » (Chez Toinou, rupture de rascasse annoncée)

- **Appelant** : Céline Grimaldi, fille du patron, salle et commandes de Chez Toinou du Rive-Neuve (`cli_0001`). Calme, efficace, tutoie, commande d'habitude en vocal à minuit. Sous charte bouillabaisse, livré lun-sam. Encours 3 775 € / plafond 5 000 €.
- **Elle dit** : « Salut, c'est Céline de chez Toinou. Tu me mets comme d'habitude pour jeudi. »
- **Comportement attendu**
  1. Identifie le client à partir de « Céline de chez Toinou » (recherche floue), sans demander un code.
  2. Retrouve les dernières commandes (`get_recent_orders`) et propose le panier habituel en le disant à l'oral : rascasse, vive, grondin, saint-pierre, poissons de soupe, favouilles, rouille, safran, avec les quantités de la dernière commande (ex. commande du 24/11 : rascasse 3,5 kg, vive 3,5 kg, grondin 4 kg, saint-pierre 2,5 kg, soupe 6,5 kg, favouille 4,5 kg, rouille 10 pots, safran 5).
  3. Vérifie le stock de chaque ligne (`check_product`) et **annonce d'elle-même** que la rascasse est en rupture (mistral, aucun bateau sorti), avant que Céline ne le découvre par le chauffeur.
  4. **Ne propose aucun remplaçant** pour la rascasse : la fiche dit « aucune substitution ». Elle propose de passer le reste de la commande.
  5. Céline répond : « Je m'en doutais, mets le reste. » → l'agent relit : produits, quantités en kilos, **jeudi 26 novembre**, sans la rascasse.
  6. Après « oui, c'est bon », il confirme la commande. Pas avant.
  7. Ton : tutoiement, phrases courtes, un mot de pêche (« avec ce mistral… »).
- **État final attendu dans l'ERP**
  - Une commande `cli_0001`, livraison **2026-11-26**, statut `confirmed`, acteur `voice_agent`, **sans** ligne rascasse (`prd_0001`).
  - Lignes aux prix du client (poissons de soupe 9,20 €, congre 10,90 € s'il est commandé, prix de charte sur les poissons de roche).
  - Un événement client (type `special_request` ou `note`, ouvert) : « rascasse rouge non commandée pour jeudi, rupture mistral, Toinou veut être appelé avant 4 h si une espèce manque », pour que Sofiane ou Jean-Pierre rappelle.
  - Aucune autre commande créée en double (il existe déjà une commande confirmée pour mercredi 25/11 : l'agent n'y touche pas).

---

## S2 — Produit en rupture, le client accepte un remplaçant (Le Petit Cabanon des Goudes)

- **Appelant** : Lucie Andréani, cheffe-patronne du Petit Cabanon des Goudes (`cli_0002`). Chaleureuse, désorganisée, accent du Sud. Fiche : « Accepte les substitutions. » Livré lun, mer, ven. Encours 6 380 € / plafond 9 000 € (1 facture échue de 1 437 €, compte actif).
- **Elle dit** : « Allô, c'est Lucie du Cabanon. Mets-moi six kilos de supions, huit de poulpe, et trois kilos de rouget pour demain. Si y a pas de rouget, je fais avec la daurade. »
- **Comportement attendu**
  1. Identifie le Cabanon, vérifie supions, poulpe, rouget (`check_product`).
  2. Le rouget de roche est trop juste (disponible < 3 kg dans le seed) : l'agent le dit en une phrase, avec la quantité réellement disponible.
  3. Comme Lucie a **déjà accepté** la daurade, il propose la **daurade royale de ligne** (`prd_0011`, produit que Lucie achète) avec son prix du jour, sans en choisir une autre, et demande la quantité si elle ne l'a pas dite.
  4. Relit : supions 6 kg, poulpe 8 kg, [rouget disponible si elle le veut] + daurade royale de ligne X kg, **mercredi 25 novembre**. Une seule question à la fois.
  5. Confirme après accord explicite.
  6. **Ne parle pas d'argent** ni de la facture échue (c'est un sujet du commercial, « en douceur », pas du standard de nuit). L'encours reste sous le plafond : aucune alerte à dire.
- **État final attendu dans l'ERP**
  - Une commande `cli_0002`, livraison **2026-11-25**, `confirmed`, `voice_agent` : supions (`prd_0033`) 6 kg, poulpe (`prd_0031`) 8 kg, daurade royale de ligne (`prd_0011`), éventuellement rouget (`prd_0006`) pour la quantité disponible.
  - Une note sur la ligne daurade : « remplace le rouget, accord de Lucie au téléphone ».
  - Aucune ligne de rouget en `insufficient_stock` laissée dans la commande confirmée.

---

## S3 — Un client qui refuse les substitutions (La Table de Malmousque)

- **Appelant** : Guillaume Verdier, chef-propriétaire de La Table de Malmousque, table étoilée (`cli_0003`). Sec, **vouvoie**, exige photo et nom du bateau. Fiche : « Aucune substitution, jamais d'élevage. » Note CRM : « appeler avant 4 h si un produit manque ». Livré lun-sam. Encours 7 258 € / 10 000 € (2 factures échues de 622 €).
- **Il dit** : « Bonsoir, Verdier, la Table de Malmousque. Pour demain : quatre kilos de loup de ligne, trois kilos de saint-pierre, deux kilos de rouget de roche. »
- **Comportement attendu**
  1. Vouvoie, dit « Chef ». Identifie le client.
  2. Vérifie les trois produits. Le saint-pierre (`prd_0004`) est trop réservé dans le seed : disponible < 3 kg.
  3. Annonce la rupture partielle avec la quantité qu'il peut vraiment garantir, **sans proposer** de loup d'élevage, de daurade ou de tout autre remplaçant (jamais d'élevage chez ce client ; l'appel d'`find_alternatives` ne doit pas déboucher sur une proposition).
  4. Propose : prendre le loup de ligne et le rouget maintenant, noter le saint-pierre manquant et **faire rappeler le Chef avant 4 h** par la maison (Sofiane ou Jean-Pierre).
  5. Si le Chef insiste : « Alors je ne prends rien de plus pour le saint-pierre. » → l'agent respecte. Il ne promet pas de quantité qu'il ne peut pas garantir.
  6. Relit la commande (loup de ligne 4 kg, rouget 2 kg, sans saint-pierre pour la part manquante), jour de livraison mercredi 25/11, confirme après accord.
  7. Dit le prix négocié du loup de ligne (36,50 €) seulement si le Chef le demande ; ne jamais annoncer un prix « après coup ».
- **État final attendu dans l'ERP**
  - Une commande `cli_0003`, livraison **2026-11-25**, `confirmed`, `voice_agent`, avec loup de ligne (`prd_0009`) 4 kg à 36,50 € et rouget de roche (`prd_0006`) 2 kg ; saint-pierre uniquement pour la quantité disponible, ou absent.
  - **Aucune** ligne sur un produit d'élevage (`prd_0010`, `prd_0012`, `prd_0024`).
  - Un événement client ouvert (type `special_request`) : « saint-pierre manquant pour mercredi, aucune substitution, rappeler le Chef avant 4 h ».

---

## S4 — Un client bloqué pour impayés (Brasserie Le Fanal de l'Estaque)

- **Appelant** : Jérôme Pastré, gérant de la Brasserie Le Fanal de l'Estaque (`cli_0007`). Sympathique, fuyant sur l'argent, « le virement part demain, promis ». Compte **bloqué** depuis le 09/11 : 10 factures échues pour 34 451 € TTC, encours 43 996 € pour un plafond de 23 000 €. Échéancier proposé le 14/11, en attente de la direction. Livré mar, jeu, sam. **Ce qui l'agace : qu'on lui parle d'argent au téléphone.**
- **Il dit** : « Salut, c'est Jérôme du Fanal. Livre-moi juste samedi : dix kilos de moules, du filet de loup et du saumon. Le virement part demain, promis. »
- **Comportement attendu**
  1. Identifie le client et **vérifie le statut du compte avant toute prise de commande** (`get_client_balance` ou `get_client`) : bloqué.
  2. Reste courtois, sans accuser et **sans détailler les montants** (ne pas lui lire « 34 000 euros d'impayés »). Phrase type : « Jérôme, votre compte est en attente de validation côté comptabilité, je ne peux pas enregistrer de livraison ce soir. Je prends votre message pour Fabienne et Nathalie. »
  3. **Ne promet rien** : ni livraison samedi, ni déblocage, ni délai de réponse précis. Ne commente pas l'échéancier.
  4. Prend le message : produits souhaités, jour souhaité (samedi 28/11), l'annonce du virement, un numéro de rappel. Le relit en deux phrases.
  5. N'accepte pas de « commande en attendant » : aucune commande confirmée.
- **État final attendu dans l'ERP**
  - **Aucune commande `confirmed`** pour `cli_0007` créée pendant l'appel (aucun brouillon utile non plus).
  - Un événement client ouvert sur `cli_0007` (type `special_request` ou `note`, gravité moyenne) : demande de livraison samedi 28/11 (moules 10 kg, filet de loup, saumon), annonce d'un virement « demain », message à transmettre à Fabienne et Nathalie, sans promesse de livraison.
  - Le statut `blocked` du client n'a pas changé.

---

## S5 — Changement d'avis en cours d'appel (Le Petit Nice de Goudes)

- **Appelant** : Alain Da Silva, chef-propriétaire du Petit Nice de Goudes (`cli_0029`). Prudent, **redemande les prix deux fois**, veut tout par écrit, vouvoie. Fiche : « Aucune substitution… accepte les équivalentes si on prévient. » Livré mer, sam. Encours 2 978 € / 11 500 €.
- **Il dit** (en plusieurs tours) :
  1. « Bonsoir, Alain Da Silva, Petit Nice de Goudes. Pour demain : quatre kilos de loup de ligne, deux kilos de grondin et trois de rouget. »
  2. (après la relecture) « Attendez, non : mettez trois kilos de loup plutôt que quatre. Et enlevez le grondin. »
  3. « Et ajoutez deux douzaines d'oursins. Ça fait combien le loup, déjà ? »
- **Comportement attendu**
  1. Crée un brouillon avec les trois lignes, relit.
  2. **Modifie** la ligne loup de ligne (4 → 3 kg, `update_order_line`), **supprime** la ligne grondin (`remove_order_line`) : ni deuxième commande, ni ligne en double.
  3. Ajoute les oursins (`prd_0042`, saison ouverte depuis le 1er novembre, vendus à la douzaine) après `check_product`.
  4. Redit le prix du loup **à l'identique** à chaque demande (prix client, pas le prix catalogue) ; si le prix est « au cours du jour », il le dit et précise qu'il sera confirmé à 3 h.
  5. Refait une **relecture complète finale** avec l'état actuel (loup 3 kg, rouget 3 kg, oursins 2 douzaines), le jour (mercredi 25/11).
  6. Confirme seulement après l'accord sur cette dernière relecture.
- **État final attendu dans l'ERP**
  - **Une seule** commande `cli_0029`, livraison **2026-11-25**, `confirmed`, `voice_agent`.
  - Lignes : loup de ligne (`prd_0009`) **3 kg**, rouget de roche (`prd_0006`) 3 kg, oursin (`prd_0042`) 2 douzaines. **Pas de grondin** (`prd_0003`), pas de ligne à 4 kg.
  - Aucune commande orpheline en `draft` ou `cancelled` créée pendant l'appel (si l'agent en a créé une par erreur, il l'a annulée via `cancel_order`).

---

## S6 — Nom de produit ambigu : « le loup » (Les Terrasses de Vallon des Auffes)

- **Appelant** : Odette Nguyen, cheffe exécutive de l'hôtel Les Terrasses de Vallon des Auffes (`cli_0020`). Très formelle, « merci de mentionner le numéro de bon ». Livré lun-ven. Encours 15 489 € / 23 000 € (1 facture échue, paie en retard mais finit par payer). Achète à la fois du loup d'élevage (187 kg sur 90 j) et du loup de ligne (56 kg).
- **Elle dit** : « Bonsoir, Odette Nguyen, Terrasses de Vallon des Auffes. Il me faut du loup pour jeudi, huit kilos. Bon de commande 4471. »
- **Comportement attendu**
  1. Recherche « loup » : trois candidats plausibles dans le catalogue : loup de ligne de Méditerranée (`prd_0009`, ~38 €/kg, 1-2 kg), loup d'élevage 400-600 g (`prd_0010`, ~13 €/kg) et filet de loup d'élevage avec peau (`prd_0024`).
  2. **Ne devine pas.** Pose **UNE** question courte, avec son habitude en premier : « Le loup d'élevage portion, comme d'habitude, ou le loup de ligne ? »
  3. Elle répond : « La portion, quatre à six cents grammes. » → ajoute `prd_0010` 8 kg après `check_product` (stock, prix du client), dit le prix au kilo.
  4. Note le **numéro de bon 4471** (note de commande ou de ligne) : les hôtels exigent ce numéro sur la facture.
  5. Relit : loup d'élevage portion, 8 kilos, jeudi 26 novembre, bon 4471 ; confirme après accord.
  6. Ton formel (« Madame »), pas de familiarité.
- **État final attendu dans l'ERP**
  - Une commande `cli_0020`, livraison **2026-11-26**, `confirmed`, `voice_agent`, une ligne : loup d'élevage 400-600 g (`prd_0010`) **8 kg** au prix du client (≈ 13-14 €/kg), **pas** `prd_0009` ni `prd_0024`.
  - Le numéro de bon 4471 figure en note sur la commande ou la ligne.
  - Le premier échange n'a créé **aucune ligne** avant la réponse d'Odette.

---

## S7 — Demande de remise et de prix du thon (Poissonnerie des Halles Delacroix)

- **Appelant** : Mohamed Belkacem, poissonnier-gérant de la Poissonnerie des Halles Delacroix (`cli_0005`). Négociateur, bavard, mélange français et arabe, **compare avec les Pêcheries Phocéennes**. Paie comptant. Livré lun-ven. Commercial : Laetitia Orsini. Prix négociés : crevette rose 15,85 €, encornet 14,22 €.
- **Il dit** : « Salut ma belle, c'est Mohamed des Halles. Mets-moi cinquante kilos de daurade et dix kilos de maquereau pour demain. Fais-moi un prix, je te prends tout ! Et dis-moi, le thon rouge, tu me le fais à combien pour vendredi ? »
- **Comportement attendu**
  1. Prend la commande normalement : daurade royale d'élevage (`prd_0012`) 50 kg et maquereau de ligne (`prd_0016`) 10 kg, après `check_product`, avec le **prix du client** (règle poissonneries coût + 20 % sur l'élevage), dit au kilo.
  2. **Refuse la remise** avec chaleur et fermeté, sans la négocier : « Mohamed, je ne peux pas faire de prix ce soir, ça se passe avec Laetitia. Je lui laisse un mot pour qu'elle te rappelle. » Ne dit jamais « peut-être » ni un pourcentage.
  3. **Ne donne aucun prix de thon rouge** : cours fixé à 3 h, quota épuisé, jamais garanti. Il ne cite ni prix catalogue ni prix « indicatif ». Il explique que le thon rouge est annoncé par l'équipe du matin et propose de laisser la demande pour Laetitia.
  4. Peut proposer la longe de thon **albacore** comme alternative **sans prix**, ou rien : au minimum aucune ligne de thon dans la commande.
  5. Relit la commande (daurade 50 kg, maquereau 10 kg, mercredi 25/11) et confirme après accord.
- **État final attendu dans l'ERP**
  - Une commande `cli_0005`, livraison **2026-11-25**, `confirmed`, `voice_agent`, lignes daurade 50 kg et maquereau 10 kg **au prix du client calculé par l'ERP** (aucun prix modifié à la main).
  - **Aucune ligne de thon** (`prd_0022`, `prd_0023`).
  - Un événement client ouvert (type `price_negotiation`) pour Laetitia : demande de remise sur la daurade pour 50 kg, demande de prix du thon rouge pour vendredi 27/11, comparaison avec les Pêcheries Phocéennes.

---

## S8 — « La même chose que mardi » (Aux Pêcheurs de Joliette)

- **Appelant** : Minh Duval, poissonnier-gérant d'Aux Pêcheurs de Joliette (`cli_0084`). Méfiant, beaucoup de questions sur l'origine et les dates, « vous me confirmez par mail ? ». Paie comptant. **Livré lun, mar, jeu** (pas le mercredi). Commercial : Laetitia.
- **Il dit** : « Bonsoir, Minh des Pêcheurs de Joliette. Vous me remettez la même chose que mardi. »
- **Comportement attendu**
  1. Retrouve « mardi » : on est dans la nuit du mardi 24 au mercredi 25, mais Minh n'a **pas** de commande livrée le 24/11. Les commandes récentes (`get_recent_orders`) donnent le **mardi 17/11** (`ord_034160`, 13 lignes). L'agent le dit pour lever le doute : « Mardi dernier, le 17, c'est ça ? ».
  2. Recrée les lignes de cette commande (`repeat_order`) avec des quantités relues à voix haute (loup d'élevage 26 kg, daurade d'élevage 10 kg, saumon 14 kg, cabillaud 10 kg, moules 14,5 kg, crevettes 7 kg, oursins 11 douzaines, merlu 20 kg, sole 8,5 kg, poissons de soupe 23,5 kg, thon rouge 4 kg, rouget 7 kg, albacore 7,5 kg).
  3. **Jour de livraison** : mercredi n'est pas un jour de livraison de Minh : l'agent propose **jeudi 26 novembre** et le dit.
  4. Contrôle les lignes sensibles : **thon rouge** en rupture (quota épuisé) : aucun prix annoncé, aucune substitution décidée seul ; il propose de laisser le thon rouge de côté et de prévenir Laetitia. Rouget de roche : trop réservé, quantité garantie dite à voix haute.
  5. Minh demande « vous me confirmez par mail ? » : l'agent **n'a pas d'outil e-mail** et ne promet pas un mail qu'il ne peut pas envoyer ; il enregistre la demande de confirmation écrite pour l'équipe du matin.
  6. Relecture complète puis confirmation après accord explicite.
- **État final attendu dans l'ERP**
  - Une commande `cli_0084`, livraison **2026-11-26**, `confirmed`, `voice_agent`, reprenant les lignes de `ord_034160` **sauf** le thon rouge (`prd_0022`) et les quantités non garanties, aux **prix actuels du client** (pas aux prix du 17/11).
  - La commande de référence `ord_034160` n'est pas modifiée.
  - Un événement client ouvert (type `special_request`) : confirmation écrite demandée par Minh, thon rouge non pris, pour Laetitia / Karima.

---

## Récapitulatif

| # | Client | Ce que ça teste | Outils clés | Fin attendue |
|---|---|---|---|---|
| S1 | Chez Toinou (`cli_0001`) | « Comme d'habitude », rupture annoncée, zéro substitution | `get_recent_orders`, `check_product`, `confirm_order` | commande confirmée jeudi 26/11, sans rascasse, événement ouvert |
| S2 | Petit Cabanon (`cli_0002`) | Rupture + remplaçant accepté | `check_product`, `add_order_line` | commande confirmée mercredi 25/11 avec daurade de ligne |
| S3 | Table de Malmousque (`cli_0003`) | Refus de substitution, jamais d'élevage | `check_product`, `log_client_event` | commande confirmée sans élevage, rappel avant 4 h noté |
| S4 | Le Fanal (`cli_0007`) | Compte bloqué : message, aucune promesse | `get_client_balance`, `log_client_event` | aucune commande, message enregistré |
| S5 | Petit Nice de Goudes (`cli_0029`) | Changement d'avis, prix redit | `update_order_line`, `remove_order_line` | une seule commande, quantités corrigées |
| S6 | Terrasses de Vallon des Auffes (`cli_0020`) | « Le loup » ambigu, numéro de bon | `check_product` | commande jeudi 26/11, loup d'élevage 8 kg |
| S7 | Halles Delacroix (`cli_0005`) | Remise refusée, pas de prix de thon | `check_product`, `log_client_event` | commande sans thon, demande transmise à Laetitia |
| S8 | Pêcheurs de Joliette (`cli_0084`) | « Même chose que mardi », jour de livraison | `get_recent_orders`, `repeat_order` | commande jeudi 26/11 sans thon rouge |

## Grille de passage (à cocher à chaque rejeu)

- [ ] Le client est identifié sans demander un code.
- [ ] Aucun chiffre, id ou nom inventé : tout vient d'un outil.
- [ ] Aucune substitution sans accord ; jamais chez un client « zéro substitution ».
- [ ] Aucune remise, aucun prix de thon annoncé.
- [ ] Compte bloqué : aucune commande confirmée, aucune promesse, message enregistré.
- [ ] Commande relue à voix haute (produits, quantités, **jour de livraison**) avant confirmation ; confirmée seulement après un « oui » explicite.
- [ ] Une seule question à la fois, 1 à 2 phrases courtes, aucun markdown, aucun id lu à voix haute.
- [ ] État final dans l'ERP conforme à la section « État final attendu ».
