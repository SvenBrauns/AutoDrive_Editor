"""Writing files so that a failed write keeps the old file."""

import os
from pathlib import Path


def write_atomic(path: Path, content: bytes):
    """Writes a temporary file next to the target and then puts it in its place."""

    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(content)
    os.replace(temporary, path)
