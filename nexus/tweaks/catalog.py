"""Catalogue des réglages de personnalisation Windows (tous en HKCU : aucun droit administrateur).

Pour chaque valeur : `on` = valeur quand la fonction est activée, `off` = quand elle est désactivée,
`default` = ce que Windows suppose quand la valeur est absente du registre.
"""
from __future__ import annotations

from dataclasses import dataclass

PERSONALIZE = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
EXPLORER_ADV = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"


@dataclass(frozen=True)
class RegValue:
    path: str
    name: str
    on: int
    off: int
    default: int
    hive: str = "HKCU"


@dataclass(frozen=True)
class Tweak:
    id: str
    title: str
    description: str
    values: tuple[RegValue, ...]
    notify: str = ""              # sujet WM_SETTINGCHANGE à diffuser après modification ("" = aucun)
    needs_win11: bool = False
    explorer_refresh: bool = False  # l'effet complet peut demander de redémarrer l'Explorateur


TWEAKS: tuple[Tweak, ...] = (
    Tweak(
        id="dark_mode",
        title="Mode sombre Windows",
        description="Applications et interface Windows en thème sombre. Le réglage est conservé après redémarrage "
                    "tant que vous ne le désactivez pas ; aucun programme ne tourne en arrière-plan pour cela.",
        values=(RegValue(PERSONALIZE, "AppsUseLightTheme", on=0, off=1, default=1),
                RegValue(PERSONALIZE, "SystemUsesLightTheme", on=0, off=1, default=1)),
        notify="ImmersiveColorSet",
    ),
    Tweak(
        id="transparency",
        title="Effets de transparence",
        description="Flou/transparence de la barre des tâches, du menu Démarrer et des fenêtres. "
                    "Les désactiver allège légèrement le rendu.",
        values=(RegValue(PERSONALIZE, "EnableTransparency", on=1, off=0, default=1),),
        notify="ImmersiveColorSet",
    ),
    Tweak(
        id="accent_surfaces",
        title="Couleur d'accentuation sur Démarrer et la barre des tâches",
        description="Colore le menu Démarrer et la barre des tâches avec la couleur d'accentuation "
                    "(visible surtout en mode sombre).",
        values=(RegValue(PERSONALIZE, "ColorPrevalence", on=1, off=0, default=0),),
        notify="ImmersiveColorSet",
    ),
    Tweak(
        id="taskbar_left",
        title="Barre des tâches alignée à gauche",
        description="Place les icônes de la barre des tâches à gauche au lieu du centre (Windows 11 uniquement).",
        values=(RegValue(EXPLORER_ADV, "TaskbarAl", on=0, off=1, default=1),),
        needs_win11=True,
        explorer_refresh=True,
    ),
    Tweak(
        id="file_extensions",
        title="Afficher les extensions de fichiers",
        description="Affiche .exe, .txt, .png… dans l'Explorateur : pratique pour repérer les faux fichiers.",
        values=(RegValue(EXPLORER_ADV, "HideFileExt", on=0, off=1, default=1),),
        explorer_refresh=True,
    ),
    Tweak(
        id="hidden_files",
        title="Afficher les fichiers et dossiers cachés",
        description="Montre les éléments cachés dans l'Explorateur (n'affiche pas les fichiers système protégés).",
        values=(RegValue(EXPLORER_ADV, "Hidden", on=1, off=2, default=2),),
        explorer_refresh=True,
    ),
)

BY_ID = {t.id: t for t in TWEAKS}
