"""Thème sombre : noir profond / anthracite, bleu électrique (principal), violet (secondaire discret)."""

C = {
    "bg": "#0A0C11", "surface": "#11141B", "card": "#171B25", "card_hover": "#1D2230",
    "border": "#242A39", "text": "#E8EBF4", "muted": "#8991A8",
    "primary": "#2F7BFF", "primary_hover": "#4A8FFF", "secondary": "#8B5CF6",
    "success": "#34C98B", "warning": "#F5A524", "error": "#F0525F", "info": "#2F7BFF",
}

ICON_FONT = "Segoe MDL2 Assets"


def stylesheet() -> str:
    c = C
    return f"""
* {{ font-family: "Segoe UI", "Inter", sans-serif; font-size: 13px; color: {c['text']}; }}
QToolTip {{ background: {c['card']}; color: {c['text']}; border: 1px solid {c['border']}; padding: 6px; border-radius: 6px; }}
#Root {{ background: {c['bg']}; border: 1px solid {c['border']}; border-radius: 14px; }}
#Root[maximized="true"] {{ border-radius: 0px; border: none; }}
#TitleBar {{ background: transparent; }}
#TitleLabel {{ color: {c['muted']}; font-weight: 600; letter-spacing: 2px; }}
#Sidebar {{ background: {c['surface']}; border-right: 1px solid {c['border']}; border-bottom-left-radius: 14px; }}
#Root[maximized="true"] #Sidebar {{ border-bottom-left-radius: 0px; }}
#Page {{ background: transparent; }}
QLabel {{ background: transparent; }}
#H1 {{ font-size: 22px; font-weight: 700; }}
#H2 {{ font-size: 15px; font-weight: 600; }}
#Muted {{ color: {c['muted']}; }}
#Accent {{ color: {c['secondary']}; font-weight: 600; }}

QPushButton {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 9px; padding: 8px 14px; }}
QPushButton:hover {{ background: {c['card_hover']}; border-color: {c['primary']}; }}
QPushButton:pressed {{ background: {c['surface']}; }}
QPushButton:disabled {{ color: #565d72; border-color: {c['border']}; background: {c['surface']}; }}
QPushButton#Primary {{ background: {c['primary']}; border: none; color: white; font-weight: 700; letter-spacing: 1px; padding: 10px 18px; }}
QPushButton#Primary:hover {{ background: {c['primary_hover']}; }}
QPushButton#Primary:disabled {{ background: #1c2a47; color: #5f6b88; }}
QPushButton#Danger:hover {{ border-color: {c['error']}; }}
QPushButton#Nav {{ background: transparent; border: none; border-radius: 10px; text-align: left; padding: 0px; }}
QPushButton#Nav:hover {{ background: {c['card']}; }}
QPushButton#Nav:checked {{ background: rgba(47,123,255,0.16); }}
QPushButton#Nav QLabel {{ color: {c['muted']}; }}
QPushButton#Nav:checked QLabel {{ color: white; }}
QPushButton#WinBtn {{ background: transparent; border: none; border-radius: 0px; padding: 0px; }}
QPushButton#WinBtn:hover {{ background: {c['card_hover']}; }}
QPushButton#CloseBtn {{ background: transparent; border: none; border-radius: 0px; padding: 0px; }}
QPushButton#CloseBtn:hover {{ background: {c['error']}; }}

#Card {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 14px; }}
#Card:hover {{ border-color: #33405e; }}

QComboBox, QSpinBox, QLineEdit {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 8px; padding: 6px 10px; }}
QComboBox:hover, QSpinBox:hover {{ border-color: {c['primary']}; }}
QComboBox QAbstractItemView {{ background: {c['card']}; border: 1px solid {c['border']}; selection-background-color: {c['primary']}; outline: 0; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px; border: 1px solid {c['border']}; background: {c['card']}; }}
QCheckBox::indicator:checked {{ background: {c['primary']}; border-color: {c['primary']}; }}

QProgressBar {{ background: {c['surface']}; border: none; border-radius: 4px; height: 8px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 {c['primary']}, stop:1 {c['secondary']}); border-radius: 4px; }}

QTableWidget {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 12px; gridline-color: transparent; selection-background-color: rgba(47,123,255,0.25); alternate-background-color: #141823; }}
QTableWidget::item {{ padding: 4px 8px; border: none; }}
QHeaderView::section {{ background: {c['surface']}; color: {c['muted']}; border: none; border-bottom: 1px solid {c['border']}; padding: 8px; font-weight: 600; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; color: {c['muted']}; padding: 8px 16px; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: white; border-bottom: 2px solid {c['primary']}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {c['border']}; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: {c['border']}; border-radius: 5px; min-width: 30px; }}
QMessageBox, QDialog {{ background: {c['surface']}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}

#Toast {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 12px; }}
"""
