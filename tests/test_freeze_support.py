"""Chaque point d'entrée construit appelle `multiprocessing.freeze_support()`
avant de lancer l'application.

Sans cet appel, l'app construite sous macOS ouvre une seconde fenêtre au
téléchargement du modèle : le verrou de tqdm démarre le resource_tracker de
multiprocessing, lancé avec `sys.executable`, c'est-à-dire l'app elle-même."""
import ast
from pathlib import Path

import pytest

from anonymator.brand import BRANDS, build_target

ROOT = Path(__file__).resolve().parent.parent


def _main_block(tree: ast.Module) -> ast.If:
    for node in tree.body:
        if (isinstance(node, ast.If) and isinstance(node.test, ast.Compare)
                and isinstance(node.test.left, ast.Name)
                and node.test.left.id == "__name__"):
            return node
    raise AssertionError("pas de bloc if __name__ == '__main__'")


@pytest.mark.parametrize("brand", sorted(BRANDS) + ["dev"])
def test_entry_calls_freeze_support_first(brand):
    entry = build_target(brand)[0]
    tree = ast.parse((ROOT / entry).read_text(encoding="utf-8"))
    first = _main_block(tree).body[0]
    assert isinstance(first, ast.Expr) and isinstance(first.value, ast.Call)
    func = first.value.func
    assert (isinstance(func, ast.Attribute) and func.attr == "freeze_support"
            and isinstance(func.value, ast.Name)
            and func.value.id == "multiprocessing"), entry
