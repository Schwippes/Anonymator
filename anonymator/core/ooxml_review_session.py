from anonymator.model import Entity
from anonymator.files.ooxml import scan
from anonymator.core.review_session_base import ReviewSessionBase


class OoxmlReviewSession(ReviewSessionBase):
    """État de revue d'un document docx/pptx (non-Qt). Contrôle à deux
    niveaux combinés en ET : type activé, valeur distincte activée. Miroir de
    FileReviewSession sans la dimension colonnes/cellules (clé = index d'unité).

    En mode revue, l'arbre couvre les entités des parties principales ;
    commentaires/notes docx et métadonnées sont traités par `post_fn`
    (entités confirmées) au moment de l'application."""

    def __init__(self, units, scanned: dict[int, list[Entity]], ref,
                 save_fn, post_fn):
        super().__init__(ref)
        self._units = units
        self._scanned = scanned
        self._save_fn = save_fn
        self._post_fn = post_fn
        # Texte d'origine de chaque run, relevé avant tout masquage : c'est ce
        # qui rend `apply_and_save` rejouable (cf. _restore_units).
        self._baseline = [[(r.text or "") for r in u.runs] for u in units]
        self._index(scanned.values())

    # --- lecture ---
    def _keys(self):
        return self._scanned.keys()

    def _retained(self, i: int) -> list[Entity]:
        return self._kept(self._scanned.get(i, []))

    def entities_for_unit(self, i: int) -> list[Entity]:
        return self._retained(i)

    def unconfirmed_for_unit(self, i: int) -> list[Entity]:
        """Entités de l'unité au format valide mais clé invalide, décochées par
        défaut : à surligner distinctement (non masquées, opt-in)."""
        return self._pending(self._scanned.get(i, []))

    # --- production ---
    def _restore_units(self) -> None:
        """Rend aux runs leur texte d'origine.

        `apply_units` masque les runs en place, et le document reste ouvert
        entre deux enregistrements : sans cette remise à zéro, un second
        « Anonymiser & enregistrer » — après un décochage, par exemple —
        réappliquait les offsets d'origine sur un texte déjà masqué et
        produisait un document silencieusement corrompu. Seuls les runs
        réellement modifiés sont réécrits, pour ne pas remanier le XML des
        autres."""
        for unit, texts in zip(self._units, self._baseline):
            for run, text in zip(unit.runs, texts):
                if (run.text or "") != text:
                    run.text = text

    def apply_and_save(self, out_path):
        self._restore_units()
        retained = {i: self._retained(i) for i in self._scanned}
        retained = {i: v for i, v in retained.items() if v}
        report = scan.apply_units(self._units, retained, self.ref)
        try:
            self._save_fn(out_path)
        finally:
            # Le document en mémoire reste celui de la revue : sans retour au
            # texte d'origine, l'aperçu montrait le texte déjà masqué après un
            # premier enregistrement.
            self._restore_units()
        self._post_fn(out_path, report)
        return report
