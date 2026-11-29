# Hypothèses de travail

## Copie fidèle de la page originale

- Aucune correspondance publique autonome « previsions » n’apparaît sur le compte indiqué. La branche `team17/prevision`, plus récente que `prevision-ancienne`, contient les deux écrans et le moteur demandés. La référence locale est propre et épinglée à `ed5e369`.
- La version à conserver est la branche locale `feature/previsions-simulation` à `1b65cd2`. La destination est le dépôt local `ayoub_website`. Cette livraison reste sur une nouvelle branche locale.
- Le site hôte conserve son point d’entrée Stocks, sa barre latérale et son en-tête mobile. La comparaison porte sur la page et les résultats métier. Le modèle utilise les données ERP fictives de l’équipe et sa date métier.
- Les scénarios de l’original sont les combinaisons produit/date/horizon et le rejeu historique. Un historique inutilisable déclenche le message vide déjà prévu dans la page originale.
- Le test de la salle des appels s’arrête à l’écran précédant le micro et l’appel. Un appel réel aurait créé une trace et sollicité des fournisseurs externes.
- Les phases H0–H24 et la durée des livrables viennent du brief du hackathon. Aucune nouvelle heure de remise n’est documentée pour cette branche. Les budgets et délais vocaux restent ceux de la version sauvegardée.

## Historique des versions précédentes

### Périmètre et calendrier

- Base retenue : les 438 fichiers de travail de `team17-fusion` sur `call-room-live-replay`, avec les changements locaux de Léa. Le dossier source conserve la sauvegarde complète. La copie de livraison a un historique neuf sur `feature/previsions`.
- Le profil GitHub montre deux dépôts. `prevision` est une branche de `team17` au commit `ee20f7e`. Son fichier `forecast_model.py` est repris à l’identique. Le contrat de risque, l’écran et le service de lecture sont adaptés au besoin achats.
- Le projet accorde 24 h et conseille les phases H0–H2, H2–H3, H3–H8, H8–H20 et H20–H24. Le brief limite la vidéo à 2 min et les slides à 5 min. Aucun horaire de départ ni échéance absolue n’est documenté. Le temps restant dans l’événement ne peut donc pas être certifié. Les 80 minutes des anciennes mesures concernaient une itération antérieure.
- Les cibles vocales (< 1,5 s dans le guide, 500 ms dans le plan d’équipe), délais d’outils, quotas, durée d’appel et tours restent du ressort du service vocal. Prévisions utilise un processus indépendant et n’effectue aucun appel vocal. [Brief](BRIEF.md) · [Inventaire des délais et citations](docs/studio-delais.md)
- Une entrée sur la page Stocks satisfait le besoin de navigation et évite tout changement dans la barre latérale, le routeur partagé ou la salle des appels. Le site de vérification est exposé sur le port 5186 ; l’original reste sur 5185.

## Demande, stock et réassort

- L’origine est `meta.today`, en fin de journée métier. Les quantités **demandées** des commandes livrées ou facturées alimentent l’historique. Une vente refusée sans commande est invisible. Les lignes provisoires, annulées et les dates futures sont exclues de l’apprentissage.
- La grille de livraison et les fermetures fixes reprennent la branche source (lundi–samedi ; 1er janvier, 1er mai, 25 décembre). Les commandes déjà confirmées restent honorées dans la simulation même hors grille. Une journée ouverte avec activité dans le reste du catalogue et aucune vente du produit vaut zéro. Une journée sans activité pour tout le catalogue est traitée comme manquante. La vie observée d’un article commence à sa première vente ou réception connue.
- Le modèle HAR de la branche utilise le jour, 6 et 26 jours de livraison, le jour de semaine et la saison annuelle lorsque disponible. Une moyenne courte prend le relais en historique insuffisant. Les extrêmes sont plafonnés pour l’ajustement en utilisant le passé disponible. Les observations de validation restent brutes.
- La vue couvre 21 jours calendrier. La probabilité principale porte sur sept jours. Une seconde probabilité porte sur les jours strictement antérieurs au premier réassort possible si un achat est lancé aujourd’hui. Le score prend le maximum des deux (25/50/75 %). L’absence de stock vendable aujourd’hui est une rupture constatée. Certaines ruptures imposées par des quantités déjà promises sont certaines sous les hypothèses de livraison.
- Les scénarios rejouent jusqu’à 24 semaines complètes d’erreurs hors entraînement. La première semaine est examinée exhaustivement ; les suivantes sont tirées avec une graine fixe de 17024 et l’identifiant stable de l’article. La bande de stock est P10–P90. L’intervalle de Wilson à 90 % autour de la probabilité est indicatif, les semaines pouvant être corrélées. Il ne couvre pas les changements de régime. Avec moins de quatre jours de ventes ou quatre blocs, la probabilité empirique reste indéterminée.
- Le stock initial agrège les lots reçus et encore consommables après réservations dues. Le jour venu, la demande est le maximum entre projection et commandes confirmées ou préparées. Les lots les plus proches de la DLC partent en premier. Les arrivages envoyés ou partiellement reçus sont supposés arriver en début de journée ; leur reliquat compte une fois. Un achat brouillon ou déjà en retard ne compte pas comme une livraison certaine. Le stock après rupture reste à zéro et les ventes manquées ne sont pas reportées.
- Le délai du fournisseur principal est exprimé en jours calendaires avec report au prochain jour de livraison. Le délai manquant reste inconnu. Pour un lot encore en transit, la DLC est estimée avec la durée de vie du produit. Le pack ne contient pas de seuil de sécurité produit explicite ; le calcul utilise zéro par défaut et sait lire `safetyStock`.
- Pour engager l’achat, le modèle regarde le premier épuisement dans le cinquième le plus défavorable des scénarios, ou la consommation du stock de sécurité. La quantité couvre le 80e percentile du manque après la livraison sur une fenêtre limitée à sept jours et à la durée de vie. Les unités indivisibles sont arrondies à l’unité, kg et litres au dixième supérieur. Une couverture suffisante donne une surveillance. Le minimum financier fournisseur, les quotas, la météo et la disponibilité à la criée demandent l’avis de l’acheteur. Aucune commande n’est créée.
- Les coefficients du backtest sont figés avant la période de test ; les origines avancent d’une semaine et une semaine de prévisions est produite sans lire ses résultats futurs. La métrique est la médiane des WAPE par produit sur les huit dernières semaines observables. Cela évite d’additionner les kilos et les pièces. Les ruptures et ventes perdues ne sont pas étiquetées exhaustivement, donc cette mesure évalue la demande et ne valide pas la calibration des probabilités de rupture.

## Exploitation et publication

- Un instantané SQLite cohérent en lecture seule, dans un processus séparé, est renouvelé toutes les cinq minutes. Les achats doivent revérifier le disponible avant de commander. Un échec de rafraîchissement conserve le dernier calcul et signale son ancienneté. En l’absence d’instantané, l’API répond par une indisponibilité temporaire.
- Les vérifications navigateur utilisent des lectures et l’ouverture du panneau de configuration. Aucun appel, scénario téléphonique ou ordre commercial n’a été lancé. Les contrôles de régression utilisent des fournisseurs simulés et une base temporaire.
- Le destinataire est exclusivement le compte personnel demandé, avec visibilité privée. Les propriétaires proposés par la session GitHub sont différents. Le repli choisi est le dépôt local et les commandes dans [PUSH_INSTRUCTIONS.md](PUSH_INSTRUCTIONS.md). Aucun secret, fichier d’environnement réel, pack privé de seed, enregistrement de conversation ou volume SQLite n’est publié.

- L’installation neuve a été testée avec le jeu embarqué de six articles, des ports locaux temporaires, les fournisseurs simulés et des volumes distincts. Les mesures de précision proviennent de l’aperçu sur le pack équipe de 56 articles.

## Deuxième tour · simulation et rejeu

- Source publique épinglée à ed5e369, branche prevision de team17. Version précédente ee20f7e. La sauvegarde locale est feature/previsions à 4ab47de. Les autres dépôts privés éventuels ne sont pas observables.
- Le format de référence est un rejeu sans curseurs. Les hypothèses de demande, livraison et sécurité sont une extension distincte pour les acheteurs.
- Le rejeu reconstitue l’ERP la veille à 4 h. Une ligne livrée préparée à moins de 50 % du demandé est la définition observable de la rupture. Quelques dates de mouvements et transitions de statut sont connues à la journée seulement. Les causes et les ventes refusées avant saisie restent inconnues.
- L’erreur médiane par produit sur huit semaines et l’erreur pondérée agrégée sur dix produits fréquents pendant six mois ont des périmètres distincts. La cohorte du second protocole est choisie rétrospectivement. Un historique trop court pour cette comparaison annuelle reste indéterminé.
- La demande simulée respecte les engagements clients. Le retard décale les arrivages confirmés et le délai d’un nouvel achat. La part reçue concerne les achats déjà programmés pour le produit, tous fournisseurs confondus. Le seuil de sécurité supplémentaire et la demande non servie s’expriment dans l’unité du produit. Il n’existe pas d’estimation de chiffre d’affaires perdu.
- Le scénario neutre partage les tirages reproductibles de la base (17024 et l’identifiant stable du produit). L’intervalle de probabilité est conditionnel à l’historique et au scénario. Le rejeu historique est déterministe.
- Les deux emplacements enregistrent les hypothèses sur cet appareil et par produit. À chaque réouverture, les colonnes utilisent un instantané commun. Les mesures de vitesse concernent des réponses locales chaudes. Aucun appel réel n’a été passé.
- Le worker conserve une heure le rejeu à la demande et cinq minutes l’instantané courant. Le brief fixe une durée événementielle relative ; aucun départ absolu ne permet de vérifier le temps restant.
