"""Positions Python → positions Qt.

Python compte les caractères ; QTextCursor compte en unités UTF-16. Un emoji
(hors du plan de base) vaut 1 pour Python et 2 pour Qt : sans conversion, tout
surlignage placé après lui est décalé."""
from typing import Callable


def qt_positions(text: str) -> Callable[[int], int]:
    """Fonction qui convertit un indice de `text` en position Qt."""
    if all(ord(c) < 0x10000 for c in text):
        return lambda i: i
    cum = [0]
    for c in text:
        cum.append(cum[-1] + (2 if ord(c) > 0xFFFF else 1))
    return cum.__getitem__
