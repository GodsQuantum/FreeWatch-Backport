<p align="center"><img src="../assets/branding/banner.jpg" width="100%" alt="FreeWatch-Backport"></p>
<h1 align="center">FreeWatch-Backport</h1>
<p align="center">Une seconde vie pour l'Apple Watch SE cellulaire de première génération chez Free Mobile.</p>
<p align="center"><a href="../README.md">English</a> · <a href="README.fr.md">Français</a> · <a href="README.zh-CN.md">简体中文</a></p>

## V5.3 expérimentale

Guide indépendant et kit local de rétroportage, sans affiliation à Apple ni à Free. Un véritable abonnement Free éligible et l'authentification opérateur normale restent nécessaires. Ce kit ne permet ni d'obtenir un service gratuit ni de contourner le verrouillage d'activation.

| Matériel de référence | Résultat observé |
|---|---|
| iPhone 7 (iPhone9,1), iOS 15.8.8, Free 50.0.1 | Profil local temporaire, rechargement natif de CommCenter et connexion normale à Free |
| Apple Watch SE GPS + Cellular (Watch5,11), watchOS 10.6.2 | Bundle original Free Watch 37.1 installé et relu indépendamment |
| Procédure combinée | Le propriétaire a confirmé la data cellulaire autonome et un appel, Wi-Fi et Bluetooth désactivés |

**Limites :** une seule configuration matérielle. Un contrôle ultérieur a conservé Free 37.1 mais signalé SIM/modem NotReady et ICCID indisponible. Maintien du service, persistance après redémarrage, appels entrants, appels d'urgence et autres modèles non certifiés. Le client intégré V5.3 a passé un préflight matériel en lecture seule et des tests de transaction simulés, pas une nouvelle activation complète sur matériel. Ne pas dépendre de cette configuration pour les urgences.

## Prérequis

- Le couple iPhone/Watch exact ci-dessus, déjà jumelé et approuvé en USB. Jailbreak rootless actif, OpenSSH fonctionnel pour l'utilisateur mobile et sudo interactif légitime sur l'iPhone. Voir [Dopamine](https://github.com/opa334/Dopamine) et [iOS CFW Guide](https://ios.cfw.guide/) pour les prérequis propres à votre appareil. Le jumelage et le jailbreak ne font pas partie du kit.
- Votre compte et abonnement Free normaux ; aucune activation ni forfait cellulaire en cours sur la Watch. Ne supprimez pas un forfait fonctionnel pour essayer ce kit.
- Linux, Python 3, OpenSSH, usbmuxd et les outils libimobiledevice `idevice_id` et `iproxy`. Installez-les depuis votre distribution. Conservez une sauvegarde et un téléphone fonctionnel.
- Un seul iPhone connecté et déverrouillé, Watch à proximité. Les autres firmwares/profils sont refusés.

## Préparation

```sh
git clone https://github.com/GodsQuantum/FreeWatch-Backport.git
cd FreeWatch-Backport
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Préparez votre accès SSH par clé à l'utilisateur mobile. Pour enregistrer la clé hôte USB, lancez `iproxy --local --source 127.0.0.1 2222:22` dans un terminal. Dans un autre, connectez-vous avec `ssh -p 2222 -o HostKeyAlias=freewatch-usb mobile@127.0.0.1` après vérification indépendante de l'empreinte de la clé hôte de l'iPhone. Au besoin, autorisez votre clé publique existante avec `ssh-copy-id -p 2222 -o HostKeyAlias=freewatch-usb mobile@127.0.0.1`. Arrêtez cet iproxy manuel avant le kit. Ne désactivez jamais la vérification des clés hôtes. Les options `--identity-file`, `--known-hosts-file`, `--host-key-alias` et `--ssh-port` se placent avant la sous-commande.

```sh
.venv/bin/python freewatch.py status
.venv/bin/python freewatch.py check
```

Le préflight est en lecture seule sur les appareils. Il télécharge les deux archives originales depuis Apple en HTTPS, contrôle les tailles et empreintes, puis reproduit exactement le profil temporaire qualifié à partir du profil stock de votre iPhone. Aucun bundle propriétaire ni profil personnel n'est distribué.

## Application expérimentale

Ne continuez que si le préflight passe, si la montre ne possède aucun forfait actif ou en cours d'activation, et si vous acceptez le risque de perte de service.

```sh
.venv/bin/python freewatch.py apply --ack-unsupported --confirm-no-plan
```

Le kit installe le bundle Watch original via l'installateur natif de l'iPhone et relit sa version. Il sauvegarde ensuite le profil stock de l'iPhone, charge le profil temporaire et relance CommCenter via sudo interactif. Effectuez l'activation Free normale dans l'application Watch. Testez brièvement la data et un appel ordinaire sans Wi-Fi ni Bluetooth, puis réactivez ces deux radios. Appuyez sur Entrée pour restaurer le profil iPhone d'origine ; authentifiez-vous de nouveau si demandé. Vérifiez ensuite le service Watch. Aucun redémarrage complet, effacement, retrait de forfait ou nouvel essai automatique.

En cas d'échec de restauration, conservez le dossier de récupération affiché. Une fois la transaction précédente terminée, utilisez la même version et les mêmes options SSH :

```sh
.venv/bin/python freewatch.py restore /var/mobile/Library/FreeWatchBackport.ABCDEF
```

Remplacez ce chemin d'exemple par celui affiché. Ne partagez aucun identifiant de compte ni journal brut. Arrêtez si le profil actif est inattendu ou si l'état de la Watch ne correspond pas. L'installation locale ne prouve pas l'inscription réseau ni le maintien du service.

## Tests et provenance

```sh
PYTHONPATH=. python3 -B -m unittest discover -s tests
shellcheck reload_commcenter.sh
```

Archives originales épinglées : Free Watch 37.1 et iPhone 67.1, téléchargées depuis le CDN Apple. Le kit utilise [pymobiledevice3](https://github.com/doronz88/pymobiledevice3) et [libimobiledevice](https://github.com/libimobiledevice/libimobiledevice). Consultez les [conditions Free](https://mobile.free.fr/option-montre-connectee) et la [compatibilité Apple](https://support.apple.com/fr-fr/119601). Cette configuration reste hors support officiel. Code et guide sous licence MIT ; les contenus Apple/Free appartiennent à leurs titulaires. Aucune télémétrie ni collecte d'identifiants.
