from pathlib import Path
from anonymator.files.encoding import decode_text

def read_text(path: Path) -> tuple[str, str]:
    return decode_text(path.read_bytes())

def write_text(text: str, encoding: str, path: Path) -> None:
    path.write_bytes(text.encode(encoding))
