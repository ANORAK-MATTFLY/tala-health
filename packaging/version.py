"""The version written in the packages: VERSION in GitHub's workflows, otherwise the app's."""
import os
import re
import tempfile
from pathlib import Path


def version_file(repo: Path) -> str:
    version = os.environ.get("VERSION") or re.search(r"^version: ([\d.]+)", (repo / "client/pubspec.yaml").read_text(
        encoding="utf-8"), re.MULTILINE)[1]
    file = Path(tempfile.mkdtemp()) / "VERSION"
    file.write_text(version, encoding="ascii")
    return str(file)
