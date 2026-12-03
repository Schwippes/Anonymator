"""Cycle de vie des workers (QThread) lancés par un écran.

Un worker terminé est détruit côté C++ (`deleteLater`) mais l'écran en garde
la référence Python. Interroger ce wrapper mort (`isRunning()` au clic suivant,
`stop_download()` à la fermeture…) lève « Internal C++ object (...) already
deleted ». `start_worker` range le worker, le lance, puis oublie la référence
à sa fin : l'attribut repasse à None et les garde-fous du type
`if self._worker and self._worker.isRunning()` restent sûrs."""


class WorkerOwnerMixin:
    """À mélanger à un QWidget : `class Ecran(QWidget, WorkerOwnerMixin)`."""

    def start_worker(self, attr: str, worker) -> None:
        """Range `worker` dans `self.<attr>`, le lance, et l'oublie à sa fin.

        Brancher les signaux propres au worker (résultat, erreur…) AVANT cet
        appel. Le slot d'oubli est une méthode de l'écran : Qt l'exécute donc
        sur le thread UI, après le traitement du résultat."""
        attrs = self.__dict__.setdefault("_worker_attrs", set())
        attrs.add(attr)
        setattr(self, attr, worker)
        worker.finished.connect(worker.deleteLater)
        worker.finished.connect(self._forget_finished_worker)
        worker.start()

    def _forget_finished_worker(self) -> None:
        # `sender()` est le worker qui vient de finir : on n'efface que
        # l'attribut qui le désigne encore, jamais un worker plus récent.
        done = self.sender()
        for attr in self.__dict__.get("_worker_attrs", ()):
            if getattr(self, attr, None) is done:
                setattr(self, attr, None)
