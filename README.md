<p align="center"><img src="assets/branding/banner.jpg" width="100%" alt="FreeWatch-Backport"></p>
<h1 align="center">FreeWatch-Backport</h1>
<p align="center">Utilisez votre Apple Watch SE 1 cellulaire sous watchOS 10.6.2 avec votre forfait Free Mobile.</p>
<p align="center"><a href="README.md">Français</a> · <a href="docs/README.en.md">English</a> · <a href="docs/README.zh-CN.md">简体中文</a></p>

## V5.3 — la méthode qui fonctionne

J’ai réussi à faire fonctionner mon Apple Watch SE cellulaire de première génération sous watchOS 10.6.2 avec Free Mobile. Wi-Fi et Bluetooth désactivés, j’ai pu utiliser la 4G, actualiser la météo et passer un appel depuis la montre.

La V5.3 réunit les deux étapes qui ont fonctionné chez moi : l’installation du bundle Free sur la Watch et le rechargement de CommCenter sur l’iPhone pour activer le forfait. Un seul outil, une seule procédure. Suivez les étapes dans l’ordre.

## 1. Vérifier le matériel

| Il vous faut | Version de référence |
|---|---|
| iPhone 7 (iPhone9,1) | iOS 15.8.8, opérateur Free 50.0.1 |
| Apple Watch SE 1 GPS + Cellular (Watch5,11) | watchOS 10.6.2 uniquement |
| Forfait Free Mobile | Votre SIM et votre compte Free habituels, éligibles à l'option montre |
| Ordinateur | Linux, Internet, câble USB de données |

Le kit refuse les autres modèles, firmwares et profils opérateur. Les autres versions 10.6.x n'ont pas été qualifiées. Ne mettez pas à jour ou ne réinitialisez pas une montre pour tenter cette méthode. Si vous avez déjà un forfait Watch fonctionnel, arrêtez-vous ici.

## 2. Préparer l'iPhone et la montre

**Sur l'iPhone :**

- Sauvegardez vos appareils. Insérez votre SIM Free et vérifiez que les appels et la data fonctionnent sur l'iPhone. Dans Réglages > Général > Informations, vérifiez iOS 15.8.8 et Free 50.0.1.
- Activez le jailbreak rootless adapté à votre version. Si nécessaire, suivez le [guide iOS CFW](https://ios.cfw.guide/) et les instructions de [Dopamine](https://github.com/opa334/Dopamine). Le kit ne réalise pas le jailbreak. Ne changez pas de firmware pour le faire fonctionner.
- Dans Sileo, installez OpenSSH Server, sudo et, pour vérifier la clé SSH sur l'appareil, NewTerm 3 Beta si disponible. Vous devez connaître votre mot de passe administrateur et disposer du droit sudo. N'utilisez pas un mot de passe par défaut ou réutilisé.
- Ouvrez l'app Watch. La montre doit être déjà jumelée à cet iPhone, configuration terminée, sans forfait cellulaire actif ou en attente. Si vous devez effectuer le jumelage, utilisez d'abord le parcours Apple normal. Un essai antérieur a réussi à terminer une étape de configuration en coupant temporairement le Wi-Fi de l'iPhone, puis en le réactivant. Ce n'est pas une garantie de jumelage neuf sur cette version. Si le jumelage échoue, arrêtez : le kit ne répare pas le jumelage.

**Sur la montre :** gardez-la déverrouillée et à proximité de l'iPhone. Ne supprimez pas un forfait fonctionnel. Le message Free non pris en charge dans l'app Watch est le problème ciblé, pas une invitation à effacer l'appareil.

## 3. Préparer l'ordinateur Linux

Ouvrez un terminal (Konsole, Terminal, etc.). Les commandes ci-dessous sont à coller sur **l'ordinateur**, sauf indication contraire.

Debian/Ubuntu :

```sh
sudo apt update
sudo apt install git python3 python3-venv openssh-client usbmuxd libimobiledevice-utils libusbmuxd-tools
```

Arch Linux/CachyOS :

```sh
sudo pacman -S --needed git python python-pip openssh usbmuxd libimobiledevice libusbmuxd
```

Vérifiez les outils :

```sh
command -v git python3 ssh idevice_id iproxy
iproxy --help
```

Attendu : cinq chemins et une aide qui accepte `LOCAL_PORT:DEVICE_PORT`, `--local` et `--source`. Si votre distribution fournit une version plus ancienne, installez une version compatible de [libusbmuxd](https://github.com/libimobiledevice/libusbmuxd) avant de poursuivre.

Téléchargez le kit :

```sh
git clone https://github.com/GodsQuantum/FreeWatch-Backport.git
cd FreeWatch-Backport
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python freewatch.py --version
```

Attendu : `5.3.0`. Conservez ce terminal dans le dossier FreeWatch-Backport.

## 4. Brancher et autoriser l'iPhone

Branchez un seul iPhone en USB, déverrouillez-le et acceptez « Faire confiance à cet ordinateur » sur son écran. Gardez le câble branché jusqu'à la fin de l'étape 8.

```sh
idevice_id -l
idevicepair validate
```

Attendu : un seul identifiant d'appareil et un message de validation réussie. Ne partagez pas cet identifiant. Si rien n'apparaît, vérifiez le câble de données, la confiance USB et le service usbmuxd de votre distribution. Acceptez aussi toute demande normale de confiance qui apparaît sur la montre pendant le contrôle.

## 5. Préparer l'accès SSH (une seule fois)

Si vous avez déjà un accès par clé à cet iPhone, réutilisez-le ; ne remplacez pas vos clés. Sinon, dans le terminal Linux, créez une clé dédiée (ne l'écrasez pas si elle existe) :

```sh
ssh-keygen -t ed25519 -f ~/.ssh/freewatch_ed25519
```

Si vous choisissez une phrase secrète, chargez la clé dans votre agent SSH (`ssh-add ~/.ssh/freewatch_ed25519`). Ouvrez un **deuxième terminal Linux** et lancez :

```sh
iproxy --local --source 127.0.0.1 2222:22
```

Laissez-le ouvert. Sur l'iPhone, ouvrez NewTerm et affichez l'empreinte de sa clé hôte :

```sh
/var/jb/usr/bin/ssh-keygen -lf /var/jb/etc/ssh/ssh_host_ed25519_key.pub
```

Dans le **premier terminal Linux** (pas sur l'iPhone), connectez-vous :

```sh
ssh -p 2222 -o HostKeyAlias=freewatch-usb mobile@127.0.0.1
```

Vérifiez que l'empreinte affichée correspond à celle de l'iPhone avant de l'accepter. Si SSH négocie une autre clé hôte, vérifiez l'empreinte correspondante sur l'iPhone ; ne désactivez jamais la vérification. Entrez votre mot de passe mobile, puis tapez `exit` pour revenir sur Linux.

Autorisez votre clé publique et vérifiez l'accès sans mot de passe de connexion :

```sh
ssh-copy-id -i ~/.ssh/freewatch_ed25519.pub -p 2222 -o HostKeyAlias=freewatch-usb mobile@127.0.0.1
ssh -i ~/.ssh/freewatch_ed25519 -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -p 2222 -o HostKeyAlias=freewatch-usb mobile@127.0.0.1 'id -u'
```

Attendu : `501`. Ce n'est pas le mot de passe sudo qui est supprimé : il sera toujours demandé au moment nécessaire. Si l'accès échoue, corrigez SSH avant de continuer. Dans le deuxième terminal, arrêtez `iproxy` avec Ctrl+C ; le kit ouvrira lui-même son relais USB temporaire. Ne laissez pas deux relais occuper le port 2222.

## 6. Vérifier sans rien installer

Dans le premier terminal Linux, toujours dans FreeWatch-Backport :

```sh
.venv/bin/python freewatch.py status
.venv/bin/python freewatch.py --identity-file ~/.ssh/freewatch_ed25519 check
```

Si vous réutilisez une autre clé, indiquez son chemin à la place. Avec une configuration SSH existante, `--known-hosts-file`, `--host-key-alias` et `--ssh-port` permettent d'utiliser vos paramètres (avant la sous-commande).

Attendu : `watch_os` vaut `10.6.2`, l'iPhone indique Free `50.0.1`, `radio_readiness` de l'iPhone vaut `ready`, et la montre sans forfait indique `28.0` ou déjà `37.1`. La commande `check` doit produire `"stage": "preflight"` et `"result": "PASS"`.

Le kit télécharge les deux archives originales chez Apple et vérifie leurs empreintes. Il ne distribue aucun bundle Apple. En cas de `stopped`, d'erreur, de mauvaise version, de confiance manquante ou de profil différent, ne lancez pas la suite. Un ICCID déjà présent sur la montre est un motif d'arrêt, même si le réseau ne fonctionne pas.

## 7. Installer puis activer le forfait

Seulement après l'étape 6 réussie et si la montre ne possède aucun forfait actif ou en attente :

```sh
.venv/bin/python freewatch.py --identity-file ~/.ssh/freewatch_ed25519 apply --ack-unsupported --confirm-no-plan
```

1. Le kit installe le bundle Watch Free 37.1 original si nécessaire, vérifie sa présence, puis prépare le profil temporaire de l'iPhone. Attendu : `watch_bundle` avec `verified: true` si l'installation était nécessaire. Notez le dossier de récupération affiché.
2. Entrez le mot de passe administrateur de l'iPhone **dans le terminal** quand il est demandé. Le script recharge CommCenter et attend. Le message `Open Watch > Cellular` vous indique de passer à l'iPhone.
3. **Sur l'iPhone**, ouvrez Watch > Ma montre > Forfait cellulaire > Configurer le forfait cellulaire. Connectez-vous normalement à Free et terminez l'activation dans l'interface opérateur. Aucun identifiant Free ne doit être saisi dans le terminal.
4. Si l'activation échoue, ne répétez pas la commande et ne retirez pas le forfait. Passez à la restauration de l'étape 8. Si Free refuse le compte ou l'appareil, respectez ce refus.
5. Si l'activation réussit, laissez le terminal ouvert. Sur la Watch, activez les données cellulaires, désactivez brièvement Wi-Fi et Bluetooth **dans les réglages de la montre**, puis vérifiez l'état connecté, actualisez la météo et passez un appel ordinaire. Réactivez ensuite Wi-Fi et Bluetooth.

## 8. Restaurer l'iPhone et vérifier la montre

Revenez au terminal Linux et appuyez sur Entrée, que l'activation ait réussi ou non. Authentifiez-vous de nouveau si demandé. Ne débranchez pas l'iPhone pendant cette restauration.

Attendu : `RESTORED` puis, en cas de vérification locale positive, `"stage": "local_activation_and_stock_restore"` et `"result": "PASS"`. Ce résultat ne garantit pas la connexion réseau.

```sh
.venv/bin/python freewatch.py status
```

La montre doit indiquer Free `37.1`, `iccid_present` vrai et `radio_readiness` à `ready`. Recommencez le bref essai météo/appel autonome **après** la restauration. N'effacez rien si le résultat est négatif.

Si le script conserve un dossier de récupération, gardez-le. Une fois la transaction précédente terminée, utilisez la même version et les mêmes options SSH :

```sh
.venv/bin/python freewatch.py --identity-file ~/.ssh/freewatch_ed25519 restore /var/mobile/Library/FreeWatchBackport.ABCDEF
```

Remplacez le chemin d'exemple par celui affiché. En cas de profil inattendu, de résultat non terminal ou d'échec de restauration, arrêtez et conservez les preuves ; pas de réessai automatique. Ne partagez ni identifiants ni journaux bruts.

Après les vérifications, débranchez le câble. Si vous utilisez un téléphone Android, replacez la SIM dans celui-ci et testez séparément les appels entrants, sortants et la data sur la Watch avec l'iPhone indisponible. Ce cas d'usage et la persistance après redémarrage restent à qualifier. Les SMS/MMS et certaines notifications peuvent nécessiter que l'iPhone reste allumé et connecté.

## Ce qui a réellement été testé

J’ai validé l’installation de Free 37.1, l’activation du forfait et l’utilisation autonome de la data et des appels sur ma montre. La V5.3 rassemble cette méthode et passe 36 tests ainsi que le préflight sur mon matériel. Je n’ai pas effacé mon forfait fonctionnel pour rejouer intégralement la V5.3. Un contrôle ultérieur a signalé un modem NotReady et un ICCID indisponible malgré le bundle conservé. La persistance après restauration de CommCenter et redémarrage reste à vérifier. Cette méthode n’est pas officiellement prise en charge : ne l’utilisez pas comme seul moyen d’appel d’urgence.

Projet indépendant, non affilié à Apple ou Free. Code et guide sous [licence MIT](LICENSE). Sources : [Free](https://mobile.free.fr/option-montre-connectee), [Apple](https://support.apple.com/fr-fr/119601), [pymobiledevice3](https://github.com/doronz88/pymobiledevice3), [libimobiledevice](https://github.com/libimobiledevice/libimobiledevice).
