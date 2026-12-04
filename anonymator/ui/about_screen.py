from pathlib import Path
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
                               QLabel, QScrollArea, QToolButton)
from PySide6.QtGui import QPixmap, QDesktopServices
from PySide6.QtCore import Qt, QUrl
from anonymator.ui.components.header import HeaderBand
from anonymator.ui.components.nav_band import NavBand
from anonymator.ui.components.cards import Card
from anonymator.ui.icons import icon
from anonymator.ui.theme import color
from anonymator import __version__
from anonymator import changelog
from anonymator.brand import active_brand
from anonymator.ui.about import (REPO_URL, COPYRIGHT, NO_WARRANTY, COMPONENTS,
                                 COPYLEFT, licence_path, third_party_dir)

_RED, _GREEN = "#d62828", "#00965E"


def _open_local(path: Path) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def _strong(text: str) -> QLabel:
    l = QLabel(text); l.setStyleSheet("font-weight: 700;"); return l


def _muted(text: str) -> QLabel:
    l = QLabel(text); l.setObjectName("muted"); return l


def _icon_label(name: str) -> QLabel:
    l = QLabel(); l.setPixmap(icon(name, color("action"), 20).pixmap(20, 20)); return l


def _license_badge(text: str, color: str) -> QLabel:
    b = QLabel(text); b.setAlignment(Qt.AlignCenter)
    b.setStyleSheet(f"color: {color}; border: 1px solid {color}; border-radius: 8px;"
                    f"padding: 2px 9px; font-size: 11px; font-weight: 700;")
    return b


class AboutScreen(QWidget):
    def __init__(self, on_back):
        super().__init__()
        root = QVBoxLayout(self); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)
        root.addWidget(HeaderBand())
        root.addWidget(NavBand("À propos", "sparkle", on_home=on_back))

        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QScrollArea.NoFrame)
        host = QWidget(); body = QVBoxLayout(host)
        body.setContentsMargins(40, 20, 40, 40); body.setSpacing(16)
        scroll.setWidget(host); root.addWidget(scroll)

        # Héros centré
        hero = QVBoxLayout(); hero.setAlignment(Qt.AlignHCenter)
        logo_path = Path(__file__).parent / "assets" / color("logo")
        if logo_path.exists():
            logo = QLabel(); logo.setAlignment(Qt.AlignHCenter)
            # Borne largeur ET hauteur : le logo CAP est carré (1024²), le logo
            # CUMA large et court — KeepAspectRatio évite le rognage dans les deux cas.
            pix = QPixmap(str(logo_path)).scaled(
                260, 150, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            logo.setPixmap(pix)
            logo.setFixedHeight(pix.height())   # réserve la hauteur exacte → plus de rognage
            hero.addWidget(logo, alignment=Qt.AlignHCenter)
        name_row = QHBoxLayout(); name_row.setAlignment(Qt.AlignHCenter)
        name = QLabel(active_brand().product_name); name.setObjectName("title")
        self.version_badge = QLabel(f"v{__version__}"); self.version_badge.setObjectName("occBadge")
        name_row.addWidget(name); name_row.addWidget(self.version_badge)
        hero.addLayout(name_row)
        pitch = QLabel("Anonymisez vos textes, fichiers, PDF et images en local. Protégez "
                       "les données personnelles avant tout partage, sans rien envoyer en ligne.")
        pitch.setObjectName("muted"); pitch.setWordWrap(True); pitch.setAlignment(Qt.AlignHCenter)
        # Largeur fixe (et non maximumWidth) : un QLabel word-wrap ajouté avec
        # alignement se dimensionne sinon à une largeur préférée trop étroite,
        # ce qui repassait le pitch sur 4 lignes. 540 px → 2 lignes.
        pitch.setFixedWidth(540)
        hero.addWidget(pitch, alignment=Qt.AlignHCenter)
        body.addLayout(hero)

        # Carte nouveautés : version en cours dépliée, les précédentes repliées
        self.changelog_entries = changelog.recent(changelog.load(), __version__)
        self.changelog_toggles: list[QToolButton] = []
        self.changelog_links: list[QLabel] = []
        if self.changelog_entries:
            body.addWidget(self._build_changelog(self.changelog_entries))

        # Carte licence
        lic = Card("scale", "Licence & code source")
        r1 = QHBoxLayout()
        r1.addWidget(_icon_label("scale"))
        col1 = QVBoxLayout()
        col1.addWidget(_strong("AGPL-3.0")); col1.addWidget(_muted("Logiciel libre — copyleft"))
        r1.addLayout(col1); r1.addStretch()
        lic.body.addLayout(r1)
        # Mentions légales exigées par l'AGPL §5 d) : droit d'auteur, absence
        # de garantie, accès au texte de la licence.
        self.copyright_label = _muted(COPYRIGHT)
        lic.body.addWidget(self.copyright_label)
        self.warranty_label = _muted(NO_WARRANTY); self.warranty_label.setWordWrap(True)
        lic.body.addWidget(self.warranty_label)
        buttons = QHBoxLayout()
        self.source_btn = self._link_button("  Code source sur GitHub", "github",
                                            lambda: QDesktopServices.openUrl(QUrl(REPO_URL)))
        self.licence_btn = self._link_button("  Lire la licence", "scale",
                                             lambda: _open_local(licence_path()))
        buttons.addWidget(self.source_btn); buttons.addWidget(self.licence_btn)
        buttons.addStretch()
        lic.body.addLayout(buttons)
        body.addWidget(lic)

        # Carte composants
        comp = Card("package", "Composants tiers")
        for c_ in COMPONENTS:
            r = QHBoxLayout()
            r.addWidget(_icon_label("package"))
            c = QVBoxLayout(); c.addWidget(_strong(c_.name)); c.addWidget(_muted(c_.description))
            r.addLayout(c); r.addStretch()
            r.addWidget(_license_badge(c_.licence, _RED if c_.licence in COPYLEFT else _GREEN))
            comp.body.addLayout(r)
        # LGPL §4 d) : renvoi aux textes de la LGPL et de la GPL, livrés dans
        # third-party-licenses/ avec les autres notices.
        self.third_party_btn = self._link_button(
            "  Licences des composants", "package", lambda: _open_local(third_party_dir()))
        tp = QHBoxLayout(); tp.addWidget(self.third_party_btn); tp.addStretch()
        comp.body.addLayout(tp)
        body.addWidget(comp)

        # Carte contact — seulement si l'édition a un formulaire
        self.contact_btn = None
        url = active_brand().form_url
        if url:
            self._build_contact(body, url)

        body.addStretch()

    def _build_changelog(self, releases) -> Card:
        card = Card("sparkle", "Nouveautés")
        for i, rel in enumerate(releases):
            toggle = QToolButton()
            toggle.setText(f"v{rel.version}  ·  {rel.date_label}")
            toggle.setCheckable(True)
            toggle.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            toggle.setAutoRaise(True)
            toggle.setCursor(Qt.PointingHandCursor)
            toggle.setStyleSheet("QToolButton { font-weight: 700; border: none; }")
            details = QWidget()
            lines = QVBoxLayout(details); lines.setContentsMargins(22, 0, 0, 6)
            lines.setSpacing(4)
            for item in rel.items:
                line = _muted(f"•  {item}"); line.setWordWrap(True)
                lines.addWidget(line)

            def _sync(open_, t=toggle, d=details):
                t.setArrowType(Qt.DownArrow if open_ else Qt.RightArrow)
                d.setVisible(open_)
            toggle.toggled.connect(_sync)
            toggle.setChecked(i == 0)
            _sync(i == 0)
            # Lien vers le tag de la version : s'ouvre dans le navigateur,
            # l'application elle-même ne va pas en ligne.
            link = QLabel(f'<a href="{rel.tag_url}">Code source v{rel.version}</a>')
            link.setTextFormat(Qt.RichText); link.setOpenExternalLinks(False)
            link.setCursor(Qt.PointingHandCursor)
            link.setStyleSheet("font-size: 11px;")
            link.linkActivated.connect(lambda url: QDesktopServices.openUrl(QUrl(url)))
            head = QHBoxLayout(); head.addWidget(toggle); head.addStretch(); head.addWidget(link)
            card.body.addLayout(head); card.body.addWidget(details)
            self.changelog_toggles.append(toggle)
            self.changelog_links.append(link)
        return card

    @staticmethod
    def _link_button(text: str, icon_name: str, on_click) -> QPushButton:
        b = QPushButton(text)
        b.setObjectName("secondary"); b.setIcon(icon(icon_name, color("text"), 18))
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(on_click)
        return b

    def _build_contact(self, body, url: str):
        contact = Card("mail", "Contact")
        contact.body.addWidget(_muted("Une question, un besoin, un retour ? "
                                      "Écrivez-nous via le formulaire."))
        self.contact_btn = QPushButton("  Nous contacter")
        self.contact_btn.setObjectName("secondary")
        self.contact_btn.setIcon(icon("mail", color("text"), 18))
        self.contact_btn.setCursor(Qt.PointingHandCursor)
        self.contact_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(url)))
        contact.body.addWidget(self.contact_btn)
        body.addWidget(contact)
