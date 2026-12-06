"""Point d'entrée de NEXUS OPTIMIZER."""
import sys
from pathlib import Path


def selftest() -> int:
    """Vérification de packaging, sans interface. Code de retour 0 = tout est présent."""
    try:
        from nexus import selftest as st
        errors = st.run()
    except Exception as exc:  # noqa: BLE001 - ex. « No module named 'nexus' » si le dossier n'a pas été embarqué
        errors = [f"import de nexus impossible : {exc!r}"]
    base = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path.cwd()
    (base / "selftest.txt").write_text("OK\n" if not errors else "\n".join(errors) + "\n", encoding="utf-8")
    return 0 if not errors else 1


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QFont, QGuiApplication, QIcon, QLinearGradient, QPainter, QPixmap
    from PySide6.QtWidgets import QApplication, QMessageBox, QSplashScreen

    from nexus import APP_NAME, __version__
    from nexus.core.logger import setup_logging
    from nexus.core.paths import resource_path

    log = setup_logging()
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    icon = resource_path("resources/icons/nexus.png")
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))

    pm = QPixmap(520, 280)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, 520, 280)
    g.setColorAt(0, QColor("#0A0C11"))
    g.setColorAt(1, QColor("#161a28"))
    p.setBrush(g)
    p.setPen(QColor("#242A39"))
    p.drawRoundedRect(0, 0, 519, 279, 18, 18)
    p.setPen(QColor("#E8EBF4"))
    f = QFont("Segoe UI", 26, QFont.Bold)
    p.setFont(f)
    p.drawText(pm.rect().adjusted(0, 0, 0, -30), Qt.AlignCenter, APP_NAME)
    p.setPen(QColor("#2F7BFF"))
    p.setFont(QFont("Segoe UI", 10))
    p.drawText(pm.rect().adjusted(0, 70, 0, 0), Qt.AlignCenter, f"v{__version__} — chargement…")
    p.end()
    splash = QSplashScreen(pm)
    splash.show()
    app.processEvents()

    try:
        from nexus.ui.context import AppContext
        from nexus.ui.main_window import MainWindow
        from nexus.ui.theme import stylesheet

        app.setStyleSheet(stylesheet())
        ctx = AppContext.create()
        from nexus.core import power
        power.set_low_footprint(bool(ctx.config.get("low_priority", True)))
        win = MainWindow(ctx)
        win.show()
        splash.finish(win)
        log.info("%s %s démarré", APP_NAME, __version__)
    except Exception as exc:  # noqa: BLE001
        log.exception("Échec du démarrage")
        splash.close()
        QMessageBox.critical(None, APP_NAME, f"Erreur au démarrage :\n{exc}")
        return 1
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
