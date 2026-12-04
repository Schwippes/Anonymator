from anonymator.files.ooxml import xmlsafe

_DC = "http://purl.org/dc/elements/1.1/"
_CP = "http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
_EP = "http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"

# (namespace, balise, libellé audit)
_CORE_FIELDS = [
    (_DC, "creator", "Auteur"),
    (_CP, "lastModifiedBy", "Dernier modifié par"),
    (_DC, "title", "Titre"),
    (_DC, "subject", "Sujet"),
    (_CP, "keywords", "Mots-clés"),
    (_DC, "description", "Commentaires"),
    (_CP, "category", "Catégorie"),
]
_APP_FIELDS = [
    (_EP, "Company", "Société"),
    (_EP, "Manager", "Manager"),
    (_EP, "HyperlinkBase", "Base des liens"),
]


_VT = "http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"
_CUSTOM = "http://schemas.openxmlformats.org/officeDocument/2006/custom-properties"


def _purge(xml_bytes: bytes, fields) -> tuple[bytes, list[tuple[str, str]]]:
    root = xmlsafe.parse(xml_bytes)
    purged: list[tuple[str, str]] = []
    for ns, tag, label in fields:
        el = root.find(f"{{{ns}}}{tag}")
        if el is not None and (el.text or "").strip():
            purged.append((label, el.text))
            el.text = ""
    return root, purged


def _purge_app(xml_bytes: bytes):
    """Société, responsable, base des liens, et la liste `TitlesOfParts` :
    PowerPoint y recopie le titre de chaque diapositive, Excel le nom de
    chaque feuille, Word le titre du document."""
    root, purged = _purge(xml_bytes, _APP_FIELDS)
    titles = root.find(f"{{{_EP}}}TitlesOfParts")
    if titles is not None:
        for el in titles.iter(f"{{{_VT}}}lpstr"):
            if (el.text or "").strip():
                purged.append(("Titre de partie", el.text))
                el.text = ""
    return root, purged


def _purge_custom(xml_bytes: bytes):
    """Propriétés personnalisées : toutes les valeurs texte sont vidées.

    Un document passé par Outlook ou SharePoint y porte `_AuthorEmail`,
    `_AuthorEmailDisplayName`, le nom du client ou du dossier… Leur nom est
    libre, on ne peut pas trier : on vide toute valeur texte, sans toucher aux
    nombres, dates et booléens (étiquettes de confidentialité)."""
    root = xmlsafe.parse(xml_bytes)
    purged: list[tuple[str, str]] = []
    for prop in root.findall(f"{{{_CUSTOM}}}property"):
        for el in prop:
            if el.tag in (f"{{{_VT}}}lpwstr", f"{{{_VT}}}lpstr", f"{{{_VT}}}bstr") \
                    and (el.text or "").strip():
                purged.append((f"Propriété « {prop.get('name', '')} »", el.text))
                el.text = ""
    return root, purged


def _serialized(result):
    root, purged = result
    return xmlsafe.serialize(root), purged


def purge_core_xml(xml_bytes: bytes) -> tuple[bytes, list[tuple[str, str]]]:
    return _serialized(_purge(xml_bytes, _CORE_FIELDS))


def purge_app_xml(xml_bytes: bytes) -> tuple[bytes, list[tuple[str, str]]]:
    return _serialized(_purge_app(xml_bytes))


def purge_custom_xml(xml_bytes: bytes) -> tuple[bytes, list[tuple[str, str]]]:
    return _serialized(_purge_custom(xml_bytes))
