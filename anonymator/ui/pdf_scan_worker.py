# anonymator/ui/pdf_scan_worker.py
from pathlib import Path
from PySide6.QtCore import QThread, Signal
from anonymator.files.image.ocr import NullOcr
from anonymator.files.pdf.pdf_io import scan_pdf


class PdfScanWorker(QThread):
    scan_finished = Signal(object)   # list[PageScan]
    error = Signal(str)

    def __init__(self, path: Path, loader, ref, ocr_provider=NullOcr):
        super().__init__()
        self._path, self._loader, self._ref = path, loader, ref
        self._ocr_provider = ocr_provider
        # Vrai une fois l'analyse faite avec un vrai moteur OCR : les images
        # ont été lues. Faux, l'écran les fera retirer au caviardage.
        self.images_read = False

    def run(self):
        try:
            ner = self._loader.get()   # construction du détecteur DANS le thread
            ocr = self._ocr_provider()  # idem pour le moteur OCR (32 Mo de modèles)
            lit = not isinstance(ocr, NullOcr)
            pages = scan_pdf(self._path, ner, self._ref, ocr=ocr if lit else None)
            self.images_read = lit
            self.scan_finished.emit(pages)
        except Exception as exc:   # noqa: BLE001 — remonté à l'UI via error
            self.error.emit(str(exc))
