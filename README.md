# NEXUS OPTIMIZER — version 0.2.2

Outil Windows 10/11 (64 bits) en Python 3.12+ / PySide6. Thème sombre, interface en français.

## État réel de cette version

| Fonction | État |
| --- | --- |
| Architecture modulaire, config, journaux, centre de sauvegarde | ✅ écrit, testé (Linux) |
| Moteur de benchmark DNS, catalogue de 16 fournisseurs | ✅ écrit, **testé automatiquement** contre un faux serveur DNS local |
| Application / restauration DNS (PowerShell) | ✅ écrit — **non testé sur Windows** |
| **Personnalisation Windows** (mode sombre, transparence, accent, alignement barre des tâches, extensions, fichiers cachés) | ✅ écrit, **logique testée** avec un faux registre (sauvegarde, relecture, restauration exacte) — **non testé sur un vrai Windows** |
| **Mode économe** (minuteur arrêté si la page/fenêtre n'est pas visible, pas d'ombre ni d'animations, priorité basse + mode efficacité Windows) | ✅ écrit, pause du minuteur vérifiée hors écran — **consommation réelle non mesurée sur Windows** |
| Interface | ✅ lancée et capturée en mode hors écran (Linux) — **non lancée sur Windows** |
| Installateur `NEXUS_OPTIMIZER_Setup_x.y.z.exe` (Inno Setup) | ⚠️ script écrit — **jamais compilé** : première compilation = premier passage du workflow GitHub |
| Network Optimizer, Cleaner, CPU/Gaming, RAM, Startup, Game Booster | ⏳ étapes suivantes (aucun bouton fictif) |
| Températures / utilisation GPU | ⏳ nécessitent une source de capteurs dédiée |

## Personnalisation Windows

Tous les réglages sont dans la ruche utilisateur (`HKCU`) : **aucun droit administrateur**. Pour chacun : instantané avant,
écriture, relecture de vérification, entrée dans l'Historique (restauration exacte, une valeur absente est supprimée).
Le mode sombre est conservé par Windows après redémarrage tant qu'il n'est pas désactivé ; NEXUS OPTIMIZER n'a pas besoin
d'être lancé ni de tourner en arrière-plan pour cela. Certains réglages peuvent être ignorés ou limités selon la version
de Windows : l'état affiché est toujours relu depuis Windows.

## Faible consommation

* Le tableau de bord n'actualise que lorsqu'il est visible et que la fenêtre n'est pas réduite (0 % CPU sinon).
* Mode économe par défaut : actualisation ≥ 2 s, animations coupées, fenêtre sans ombre portée.
* Priorité de processus basse et « mode efficacité » Windows : l'application ne prend pas de temps CPU à un jeu.
* Aucun service, aucune tâche planifiée, aucun démarrage automatique.

## Installer / publier

1. Pousser sur `main` : le workflow *Build EXE + installateur* exécute les tests, compile avec PyInstaller (`--onedir`)
   puis construit `NEXUS_OPTIMIZER_Setup_<version>.exe` avec Inno Setup (artefact téléchargeable dans l'onglet *Actions*).
2. Pour publier : changer `__version__` dans `nexus/__init__.py`, puis `git tag v0.2.0 && git push origin v0.2.0` →
   une *Release* GitHub est créée avec l'installateur et son empreinte SHA-256.
3. Avant publication, modifier `MyAppPublisher` dans `installer/nexus.iss` et ajouter une licence (`LICENSE`).

L'installateur n'est pas signé : Windows SmartScreen affichera un avertissement tant qu'il n'y a pas de certificat de
signature de code, et certains antivirus signalent à tort les programmes compilés avec PyInstaller.

## Lancer

    py -3.12 -m venv .venv && .venv\Scripts\activate
    pip install -r requirements.txt
    python main.py

Tests : `python -m unittest discover -s tests -t .`
Compilation locale : `build.bat` → `dist\NEXUS_OPTIMIZER\` (+ installateur si Inno Setup 6 est installé)

## Méthode du benchmark DNS

* **Froid** : nom aléatoire inexistant sous chaque domaine de référence (jamais en cache) ; NXDOMAIN = réponse valide.
* **Chaud** : une requête d'amorçage ignorée, puis N répétitions ; mesure la réponse du cache du résolveur.
* Mêmes domaines, mêmes délais, même ordre pour tous les serveurs. Un serveur muet est arrêté après 3 échecs et marqué *Indisponible*.
* Le ping ICMP est optionnel et affiché dans une colonne séparée ; il ne sert jamais au classement.

## Sécurité

Commandes PowerShell constantes, données variables passées par variables d'environnement (`NX_*`), adresses validées avec `ipaddress`, droits administrateur demandés uniquement pour modifier le DNS, toute modification journalisée (`%APPDATA%\NexusOptimizer\logs`) et enregistrée dans `backups.json`.

## Arborescence

    main.py                  point d'entrée
    nexus/core/              config, logs, sauvegardes, shell sécurisé, admin, infos système
    nexus/tweaks/            personnalisation Windows (registre HKCU) : catalogue, moteur, sauvegarde
    nexus/dns/               catalogue, client DNS, benchmark, stats, ICMP, historique, application Windows
    nexus/ui/                thème, widgets animés, notifications, fenêtre, pages/
    tests/                   tests automatisés
    tools/make_icon.py       génère nexus.ico / nexus.png
    installer/nexus.iss      script Inno Setup
    build.bat                tests + PyInstaller (--onedir --windowed) + installateur
