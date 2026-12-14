"""Folha de estilo do chat (estilo do Claude)."""
from PySide6.QtWidgets import QLabel, QPlainTextEdit, QPushButton, QCheckBox, QComboBox, QFrame, QLineEdit, QListWidget, QSlider, QTextBrowser, QWidget
from . import render


QSS = f"""
QWidget#root {{ background:{render.BG}; border:1px solid #3d3d3a; border-radius:20px; }}
QWidget#root[collapsed="true"] {{ border-radius:24px; }}
QLabel#title {{ color:{render.TEXT}; font-family:Inter; font-size:13px; font-weight:600; }}
QLabel#sub {{ color:{render.MUTED}; font-family:Inter; font-size:11px; }}
QPushButton.flat {{ background:transparent; color:{render.MUTED}; border:1px solid transparent; border-radius:9px; padding:0; min-width:32px; max-width:32px; min-height:32px; max-height:32px; font-size:13px; }}
QPushButton.flat:hover {{ background:{render.PANEL}; color:{render.TEXT}; }}
QPushButton.flat:focus {{ border:1px solid {render.ACCENT}; color:{render.TEXT}; }}
QPushButton.flat[on="true"] {{ color:{render.ACCENT}; background:#3a2a24; }}
QPushButton:focus {{ outline:none; }}
QPushButton#tab:hover {{ color:{render.TEXT}; background:#3a3937; }}
QPushButton#tab:focus, QPushButton#chip:focus, QPushButton#mchip:focus, QPushButton#act:focus, QPushButton#tmpl:focus, QPushButton#ghost:focus, QPushButton#run:focus, QPushButton#warnbtn:focus {{ border:1px solid {render.ACCENT}; }}
QLineEdit:focus {{ border:1px solid {render.ACCENT}; }}
QFrame#composer[focus="true"] {{ border:1px solid {render.ACCENT}; }}
QPushButton[sug="true"] {{ background:{render.PANEL}; color:{render.SOFT}; border:1px solid {render.BORDER}; border-radius:11px; padding:8px 12px; font-family:Inter; font-size:12px; text-align:left; }}
QPushButton[sug="true"]:hover, QPushButton[sug="true"]:focus {{ border-color:{render.ACCENT}; color:{render.TEXT}; }}
QTextBrowser {{ background:{render.BG}; border:none; color:{render.SOFT}; selection-background-color:{render.ACCENT}; }}
QScrollBar:vertical {{ background:transparent; width:8px; margin:2px; }}
QScrollBar::handle:vertical {{ background:#4a4945; border-radius:3px; min-height:28px; }}
QScrollBar::handle:vertical:hover {{ background:#5c5b56; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background:transparent; }}
QLineEdit#search {{ background:{render.PANEL}; border:1px solid {render.BORDER}; border-radius:12px; padding:7px 12px; color:{render.TEXT}; font-family:Inter; font-size:12px; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background:{render.BG}; border:none; }}
QFrame#tabbar {{ background:{render.PANEL}; border:1px solid {render.BORDER}; border-radius:16px; }}
QPushButton#tab {{ background:transparent; color:{render.MUTED}; border:none; border-radius:12px; padding:6px 9px; font-family:Inter; font-size:11px; font-weight:600; }}
QPushButton#tab:checked {{ background:#454340; color:{render.TEXT}; }}
QListWidget {{ background:{render.BG}; border:none; outline:none; font-family:Inter; font-size:12px; }}
QListWidget::item {{ padding:8px 10px; border-radius:10px; color:{render.SOFT}; }}
QListWidget::item:hover {{ background:#2e2d2b; }}
QListWidget::item:selected {{ background:{render.PANEL}; color:{render.TEXT}; }}
QWidget#card {{ background:transparent; border-radius:12px; }}
QLabel#cardTitle {{ color:{render.TEXT}; font-family:Inter; font-size:13px; font-weight:600; }}
QLabel#cardSub {{ color:{render.MUTED}; font-family:Inter; font-size:11px; }}
QLabel#chev {{ color:{render.MUTED}; font-size:16px; }}
QWidget#detail {{ background:{render.PANEL}; border:1px solid {render.BORDER}; border-radius:14px; }}
QPushButton#primary {{ background:{render.ACCENT}; color:#fff; border:none; border-radius:10px; padding:7px 14px; font-family:Inter; font-size:12px; font-weight:600; }}
QPushButton#primary:hover {{ background:#e8896a; }}
QPushButton#ghost {{ background:transparent; color:{render.SOFT}; border:1px solid {render.BORDER}; border-radius:10px; padding:7px 12px; font-family:Inter; font-size:12px; }}
QPushButton#ghost:hover {{ border-color:{render.ACCENT}; color:{render.TEXT}; }}
QPushButton#back {{ background:transparent; color:{render.MUTED}; border:none; text-align:left; padding:2px 0; font-family:Inter; font-size:12px; }}
QPushButton#back:hover {{ color:{render.TEXT}; }}
QLabel#sect {{ color:{render.MUTED}; font-family:Inter; font-size:10px; font-weight:700; letter-spacing:1px; }}
QPushButton#chip {{ background:{render.PANEL}; color:{render.SOFT}; border:1px solid {render.BORDER}; border-radius:10px; padding:7px 12px; font-family:Inter; font-size:12px; }}
QPushButton#chip:hover {{ border-color:{render.ACCENT}; }}
QPushButton#chip:checked {{ background:#3a2a24; border-color:{render.ACCENT}; color:{render.TEXT}; }}
QCheckBox {{ color:{render.SOFT}; font-family:Inter; font-size:12px; spacing:10px; padding:3px 0; }}
QCheckBox::indicator {{ width:34px; height:20px; border-radius:10px; background:#4a4945; }}
QCheckBox::indicator:checked {{ background:{render.ACCENT}; }}
QSlider::groove:horizontal {{ height:4px; background:#4a4945; border-radius:2px; }}
QSlider::sub-page:horizontal {{ background:{render.ACCENT}; border-radius:2px; }}
QSlider::handle:horizontal {{ background:#fff; width:14px; height:14px; margin:-5px 0; border-radius:7px; }}
QComboBox {{ background:{render.PANEL}; color:{render.TEXT}; border:1px solid {render.BORDER}; border-radius:10px; padding:5px 10px; font-family:Inter; font-size:12px; }}
QComboBox QAbstractItemView {{ background:{render.PANEL}; color:{render.TEXT}; selection-background-color:{render.ACCENT}; border:1px solid {render.BORDER}; }}
QPushButton#mchip {{ background:transparent; color:{render.MUTED}; border:1px solid {render.BORDER}; border-radius:12px; padding:4px 11px; font-family:Inter; font-size:11px; }}
QPushButton#mchip:hover {{ color:{render.TEXT}; border-color:{render.MUTED}; }}
QPushButton#mchip[danger="true"] {{ color:#ff8a80; border-color:#a8453f; }}
QPushButton#mchip[on="true"] {{ color:{render.ACCENT}; border-color:{render.ACCENT}; }}
QDialog {{ background:{render.BG}; }}
QDialog QLabel {{ color:{render.SOFT}; font-family:Inter; font-size:12px; }}
QDialog QLineEdit {{ background:{render.PANEL}; color:{render.TEXT}; border:1px solid {render.BORDER}; border-radius:10px; padding:7px 10px; font-family:Inter; font-size:12px; }}
QDialog QPushButton {{ background:#3a3936; color:{render.TEXT}; border:none; border-radius:10px; padding:7px 16px; font-family:Inter; font-size:12px; font-weight:600; min-width:64px; }}
QDialog QPushButton:hover {{ background:{render.ACCENT}; color:#fff; }}
QPushButton#frow {{ background:transparent; color:{render.SOFT}; border:1px solid transparent; border-radius:8px; padding:3px 6px; text-align:left; font-family:'JetBrains Mono','Noto Sans Mono',monospace; font-size:11px; }}
QPushButton#frow:hover, QPushButton#frow:focus {{ background:#2e2d2b; border-color:{render.BORDER}; color:{render.TEXT}; }}
QFrame#attach {{ background:{render.PANEL}; border:1px solid {render.BORDER}; border-radius:14px; }}
QLabel#attname {{ color:{render.TEXT}; font-family:Inter; font-size:12px; font-weight:600; }}
QLabel#attsub {{ color:{render.MUTED}; font-family:Inter; font-size:10px; }}
QPushButton#act {{ background:#3a3936; color:{render.TEXT}; border:none; border-radius:9px; padding:6px 10px; font-family:Inter; font-size:11px; font-weight:600; }}
QPushButton#act:hover {{ background:{render.ACCENT}; color:#fff; }}
QPushButton#attx {{ background:transparent; color:{render.MUTED}; border:none; font-size:12px; padding:0 4px; }}
QPushButton#attx:hover {{ color:{render.TEXT}; }}
QPushButton#tmpl {{ background:{render.PANEL}; color:{render.SOFT}; border:1px solid {render.BORDER}; border-radius:9px; padding:5px 8px; font-family:Inter; font-size:11px; text-align:left; }}
QPushButton#tmpl:hover {{ border-color:{render.ACCENT}; color:{render.TEXT}; }}
QPushButton#run {{ background:{render.ACCENT}; color:#fff; border:none; border-radius:10px; padding:7px 14px; font-family:Inter; font-size:12px; font-weight:700; }}
QPushButton#run:hover {{ background:#e8896a; }}
QLabel#stat {{ color:{render.MUTED}; font-family:Inter; font-size:11px; }}
QWidget#trow {{ background:{render.PANEL}; border:1px solid {render.BORDER}; border-radius:14px; }}
QWidget#trow:hover {{ background:#353533; border-color:#57554f; }}
QLabel#sect {{ color:{render.MUTED}; font-family:Inter; font-size:10px; font-weight:700; letter-spacing:1.3px; }}
QLabel#count {{ background:#3d3d3a; color:{render.SOFT}; border-radius:9px; padding:1px 7px; font-family:Inter; font-size:10px; font-weight:700; min-width:14px; }}
QPushButton#usagepill {{ background:transparent; border-radius:11px; }}
QToolButton#iconbtn {{ background:transparent; border:none; border-radius:9px; padding:6px; }}
QToolButton#iconbtn:hover {{ background:#454340; }}
QWidget#empty {{ border:1.5px dashed #4a4945; border-radius:20px; background:transparent; }}
QLabel#emptyTitle {{ color:{render.TEXT}; font-family:Inter; font-size:14px; font-weight:600; background:transparent; border:none; }}
QLabel#emptyHint {{ color:{render.MUTED}; font-family:Inter; font-size:11px; background:transparent; border:none; }}
QWidget#card {{ background:{render.PANEL}; border:1px solid {render.BORDER}; border-radius:16px; }}
QLabel#bignum {{ color:{render.TEXT}; font-family:'Source Serif 4','Noto Serif',serif; font-size:22px; font-weight:600; background:transparent; border:none; }}
QLabel#bigsub {{ color:{render.MUTED}; font-family:Inter; font-size:11px; background:transparent; border:none; }}
QFrame#warnbar {{ background:#3a2f24; border:1px solid #6a4a2e; border-radius:12px; }}
QLabel#warntxt {{ color:{render.SOFT}; font-family:Inter; font-size:11px; }}
QPushButton#warnbtn {{ background:{render.ACCENT}; color:#fff; border:none; border-radius:9px; padding:5px 10px; font-family:Inter; font-size:11px; font-weight:700; }}
QPushButton#warnbtn:hover {{ background:#e8896a; }}
QPushButton#spark {{ background:transparent; color:{render.MUTED}; border:none; font-size:15px; padding:0 4px; }}
QPushButton#spark:hover {{ color:{render.ACCENT}; }}
QFrame#composer {{ background:{render.PANEL}; border:1px solid {render.BORDER}; border-radius:20px; }}
QPlainTextEdit {{ background:transparent; border:none; color:{render.TEXT}; font-family:Inter; font-size:13.5px; }}
QPushButton#send {{ background:{render.ACCENT}; color:#fff; border:none; border-radius:15px; font-size:15px; font-weight:700; }}
QPushButton#send:disabled {{ background:#4a4945; color:#8a8880; }}
QPushButton#send:hover:!disabled {{ background:#e8896a; }}
"""
