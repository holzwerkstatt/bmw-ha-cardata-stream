# BMW CarData pour Home Assistant

*[Deutsch](README.md) · [English](README.en.md) · [Français](README.fr.md) · [Español](README.es.md)*

> **Remarque :** ce texte est une traduction générée par IA de la
> documentation allemande. En cas de doute, la [version allemande](README.md)
> fait foi.

Intégration Home Assistant non officielle pour **BMW CarData**. Elle lit les
données que BMW met à disposition via CarData (niveau de charge, autonomie,
portes, pression des pneus, position et plus) et crée des capteurs pour
celles-ci.

L'intégration fonctionne en lecture seule. BMW CarData ne propose aucune
commande vers le véhicule (verrouillage, climatisation, démarrage de la
charge).

## ⚠️ Utilisation à vos risques et périls

Il s'agit d'un projet personnel. Il n'a aucun lien avec BMW AG et n'est ni
soutenu ni vérifié par BMW.

* **Aucune garantie, aucune responsabilité.** Le logiciel est fourni sans
  aucune garantie. L'auteur n'est pas responsable des dommages, pertes de
  données, valeurs erronées, comptes bloqués ou de leurs conséquences.
* **Très peu testé.** Développé et utilisé avec un seul véhicule (BMW i4).
  Les autres modèles, les Mini et les véhicules thermiques ne sont pas
  testés.
* **BMW peut modifier l'interface à tout moment** ou en restreindre l'accès.
  L'intégration cessera alors de fonctionner sans préavis.
* **Les valeurs peuvent être obsolètes ou fausses.** L'intégration affiche
  la dernière valeur connue, même si BMW n'a rien envoyé de nouveau depuis
  longtemps. Ne vous y fiez pour rien d'important (par exemple « la voiture
  est verrouillée »).
* **Données personnelles.** Le numéro d'identification du véhicule (VIN), la
  position et les jetons d'accès sont stockés dans votre Home Assistant.
  L'intégration n'enregistre que les quatre derniers caractères du VIN et de
  l'identifiant de compte, y compris au niveau « debug » ; elle n'écrit ni la
  position ni la destination de navigation dans le journal. D'autres parties
  de Home Assistant peuvent malgré tout le faire. Vérifiez les journaux avant
  de les partager.
* **Quota limité.** BMW autorise 50 requêtes par jour sur l'interface REST.
  Le service `bmw_ha_cardata_stream.fetch_data` consomme ce quota.
* **Votre contrat avec BMW.** Vous utilisez BMW CarData avec votre propre
  compte BMW et votre propre identifiant client. Les conditions acceptées
  dans le portail BMW s'appliquent ; leur respect relève de votre
  responsabilité.

Si vous n'êtes pas d'accord, n'installez pas l'intégration.

### Pas d'assistance

Il n'existe aucun droit à de l'aide, à des corrections ou à des évolutions.
Je ne lis les tickets et questions sur GitHub qu'occasionnellement et n'y
réponds pas de manière fiable. Les demandes concernant d'autres modèles ne
peuvent pas être vérifiées faute de véhicule. Si vous avez besoin de quelque
chose, vous pouvez adapter le code selon la licence.

## Fonctionnalités

| Domaine | Étendue |
|---|---|
| Capteurs | les quelque 290 points de données du catalogue BMW, dont environ 70 sous forme de capteurs binaires (portes, fenêtres, charge …) |
| Position | un `device_tracker` par véhicule |
| Transmission | flux MQTT de BMW (en continu) ; l'interface REST n'est utilisée que sur demande via le service |
| Connexion | procédure par code d'appareil de BMW, aucun mot de passe dans Home Assistant |
| Plusieurs véhicules | tous les véhicules du compte BMW |

Un capteur n'est créé qu'une fois que BMW a envoyé le point de données
correspondant. Lesquels dépend du modèle.

**Points de données pris en charge.** L'intégration connaît tous les points
de données du catalogue télématique de BMW (état novembre 2026), y compris
ceux des véhicules thermiques, hybrides rechargeables et Mini. Environ 120
d'entre eux ont des noms, unités et icônes choisis à la main et ont été
vérifiés avec une BMW i4. Les autres sont générés à partir du catalogue :
leur nom découle du chemin technique (par ex. « Drivetrain Fuel System
Remaining Fuel »), unité et type proviennent du catalogue. Ils ne sont pas
testés.

Si BMW envoie un point de données qui ne figure dans aucune liste,
l'intégration crée un simple capteur texte. Les nouvelles données de BMW
apparaissent ainsi sans mise à jour.

## Prérequis

* Home Assistant 2025.3 ou plus récent (utilisé avec 2026.11, tests
  automatiques avec 2026.2). L'icône de l'intégration s'affiche à partir de
  2026.3.
* Une BMW ou Mini avec un contrat ConnectedDrive actif dans l'UE
* Un compte BMW dans lequel vous êtes enregistré comme utilisateur principal
  du véhicule
* Connexions sortantes de Home Assistant vers `customer.bmwgroup.com`,
  `api-cardata.bmwgroup.com` (port 443) et
  `customer.streaming-cardata.bmwgroup.com` (port 9000)

## Installation

En installant, vous confirmez avoir lu la section « Utilisation à vos
risques et périls ».

### Passer d'une autre intégration BMW

BMW n'autorise qu'une seule connexion au flux par compte BMW. Si une autre
intégration utilise le flux CarData (par exemple BMW Cardata, BavarianData
ou une autre intégration BMW CarData), les deux se déconnectent
mutuellement. Supprimez donc d'abord l'ancienne intégration :

1. Paramètres → Appareils et services → ancienne intégration →
   **Supprimer**. Si elle a été installée avec HACS, la supprimer aussi
   dans HACS.
2. Installer cette intégration et la configurer comme décrit ci-dessous.
   Si BMW refuse la connexion avec l'identifiant client existant, créer un
   nouveau client CarData dans le portail BMW.
3. Les entités de cette intégration ont leurs propres identifiants.
   Adapter les automatisations, scripts et tableaux de bord aux nouvelles
   entités. L'historique des anciennes entités n'est pas repris.

L'ancienne intégration « BMW Connected Drive » a été retirée de Home
Assistant et n'utilise pas le flux. Vous pouvez simplement supprimer son
entrée.

### 1. Configurer CarData dans le portail BMW

**À vérifier d'abord :**

* Vous devez être enregistré dans le compte BMW comme **utilisateur
  principal** du véhicule. Les utilisateurs secondaires ne reçoivent aucune
  donnée de BMW ; l'intégration ne configure pas ces véhicules.
* BMW n'autorise **qu'une connexion au flux par compte BMW**. Si un autre
  programme utilise déjà le flux CarData (par exemple evcc ou une seconde
  instance Home Assistant), les deux se déconnectent mutuellement. Arrêtez
  l'autre programme avant de configurer l'intégration.

1. Se connecter au portail BMW de votre pays (Allemagne :
   <https://www.bmw.de/de-de/mybmw/vehicle-overview>, Mini :
   <https://www.mini.de/de-de/mymini/vehicle-overview>) et ouvrir
   **BMW CarData** pour le véhicule.
2. **Créer un client CarData** en activant **CarData API** et
   **CarData Stream**.
3. Copier l'**identifiant client** (36 caractères avec tirets). Ne pas
   cliquer sur « authentifier l'appareil », Home Assistant s'en charge.
4. **Configurer le flux de données** et sélectionner les points de données
   souhaités. Seuls les points sélectionnés sont envoyés ; sans sélection,
   l'intégration reste vide.

Les libellés du portail changent de temps à autre et dépendent de la
langue.

### 2. Installer l'intégration

Dans HACS, rechercher « BMW CarData » et le télécharger. Une intégration
d'un autre développeur porte le même nom : choisir le dépôt
`holzwerkstatt/bmw-ha-cardata-stream`.

Si HACS ne le trouve pas : ajouter ce dépôt comme dépôt personnalisé de type
« Intégration », puis le télécharger. Sans HACS : copier le dossier
`custom_components/bmw_ha_cardata_stream` de ce dépôt vers
`<config>/custom_components/bmw_ha_cardata_stream`. `<config>` est le
dossier qui contient `configuration.yaml`.

### 3. Redémarrer Home Assistant

### 4. Ajouter l'intégration

1. Paramètres → Appareils et services → Ajouter une intégration →
   « BMW CarData »
2. Saisir l'identifiant client
3. Ouvrir le lien affiché, se connecter avec le compte BMW et confirmer
4. Seulement lorsque la page BMW affiche la confirmation, cliquer sur
   « Valider » dans Home Assistant

Si vous cliquez trop tôt sur « Valider », Home Assistant
signale « authorization_pending » : confirmez sur la page BMW puis validez
de nouveau. Le code affiché est valable dix minutes ; passé ce délai,
recommencez la configuration.

Si la connexion expire plus tard, Home Assistant propose une **nouvelle
authentification** sous Paramètres → Appareils et services. Elle utilise le
même identifiant client. Si vous avez créé un nouveau client CarData dans
le portail BMW, supprimez l'intégration puis ajoutez-la de nouveau avec le
nouvel identifiant client.

### 5. Attendre les données

BMW n'envoie des données que lorsque quelque chose change sur le véhicule.
Les capteurs apparaissent donc progressivement, par exemple après un
verrouillage/déverrouillage ou un court trajet.

### Dissocier

1. Dans Home Assistant : Paramètres → Appareils et services → BMW CarData →
   **Supprimer**.
2. Dans le portail BMW, sous **BMW CarData**, supprimer le client CarData
   créé pour Home Assistant. L'accès est ainsi retiré aussi du côté de BMW.
3. En cas de vente du véhicule, le retirer également de votre compte BMW.

## Entités

La puissance de charge est affichée en kW. Le catalogue BMW indique des
watts ; l'intégration convertit en fonction de l'unité envoyée par BMW. Si
la valeur semble fausse d'un facteur 1000, merci de le signaler.

L'appareil porte le nom de la marque et du modèle indiqués par BMW, par ex.
« BMW i4 eDrive40 ». Home Assistant en dérive les noms des entités, par ex.
`sensor.bmw_i4_edrive40_soc`.

## Service

`bmw_ha_cardata_stream.fetch_data` récupère les données une fois via
l'interface REST. Chaque appel consomme une des 50 requêtes quotidiennes par
véhicule. Si plusieurs comptes BMW sont configurés, le service les interroge
tous.

BMW ne fournit les données REST que pour un « conteneur », une liste de
points de données dans le compte BMW. Lors de la première utilisation,
l'intégration crée un conteneur nommé « Home Assistant » (deux requêtes
supplémentaires) et le réutilise ensuite. BMW autorise dix conteneurs par
compte. Si BMW refuse le conteneur, il est supprimé et remplacé au plus une
fois par appel. Certains points de données ne sont disponibles que via le
flux ou des requêtes dédiées et manquent dans la réponse REST.

## Dépannage

| Symptôme | Cause / solution |
|---|---|
| Aucun ou peu de capteurs | Aucun ou peu de points de données sélectionnés pour le flux dans le portail BMW ; ou le véhicule n'a encore rien envoyé |
| Un capteur attendu n'apparaît jamais | Le point de données n'est pas sélectionné pour le flux, ou le véhicule ne le fournit pas |
| Un capteur binaire affiche « inconnu » | BMW envoie un code texte inconnu de l'intégration ; merci de signaler la valeur brute (visible dans le journal debug) |
| « Authentification expirée » | Effectuer la nouvelle connexion proposée dans Home Assistant |
| Erreur « authorization_pending » lors de la configuration | « Valider » cliqué trop tôt ; confirmer sur la page BMW puis valider de nouveau |
| Pas de connexion au flux | Port 9000 sortant bloqué (pare-feu) |
| Après une coupure Internet, l'intégration ne se charge pas mais aucune reconnexion n'est demandée | Elle réessaie d'elle-même dès que BMW est de nouveau joignable |
| Un nouveau véhicule du compte BMW n'apparaît pas | La liste des véhicules est enregistrée lors de la configuration : supprimer puis ajouter de nouveau l'intégration |

Journal détaillé dans `configuration.yaml` :

```yaml
logger:
  logs:
    custom_components.bmw_ha_cardata_stream: debug
```

Le VIN, l'identifiant de compte et la position y sont masqués. Vérifiez tout de même le journal avant de le publier dans un ticket.

## Limitations connues

* Lecture seule, aucune fonction à distance.
* Les capteurs générés à partir du catalogue ne sont pas testés ; le type
  ou l'unité peuvent parfois ne pas convenir.
* Après le renouvellement du jeton d'accès (environ toutes les 50 minutes),
  l'intégration rétablit la connexion au flux ; aucune donnée n'arrive
  pendant ce court instant.
* BMW n'autorise qu'une connexion au flux par compte BMW. Si un second
  programme utilise le même compte (par ex. evcc ou une autre instance Home
  Assistant), les deux se déconnectent mutuellement.
* Les utilisateurs secondaires d'un véhicule ne reçoivent aucune donnée de
  BMW ; seuls les véhicules dont le compte est l'utilisateur principal sont
  configurés.
* Si la connexion au flux est durablement interrompue, l'intégration la
  rétablit en dix minutes au plus.
* Les tests s'exécutent contre un compte BMW simulé. En conditions réelles,
  seule une BMW i4 a été essayée.

## Tests

```sh
pip install pytest-homeassistant-custom-component "paho-mqtt>=2.0.0"
pytest
```

`python3 tools/update_catalogue.py` met à jour le catalogue : le script
télécharge le catalogue public de BMW et réécrit `catalogue.py`.

## Remerciements

Ces projets ont aidé à comprendre la connexion à BMW et au flux de
données. Ils ont servi de référence ; le code de cette intégration est
une implémentation propre.

* [kvanbiesen/bmw-cardata-ha](https://github.com/kvanbiesen/bmw-cardata-ha)
* [JjyKsi/bmw-cardata-ha](https://github.com/JjyKsi/bmw-cardata-ha)
* [whi-tw/bmw-cardata-streaming-poc](https://github.com/whi-tw/bmw-cardata-streaming-poc)
* [dj0abr/bmw-mqtt-bridge](https://github.com/dj0abr/bmw-mqtt-bridge)
* [evcc](https://github.com/evcc-io/evcc)

## Origine et licence

Implémentation propre. Les points de données proviennent de la
documentation CarData de BMW (<https://bmw-cardata.bmwgroup.com>).

Licence : MIT, voir [LICENSE](LICENSE). BMW et Mini sont des marques de
BMW AG.
