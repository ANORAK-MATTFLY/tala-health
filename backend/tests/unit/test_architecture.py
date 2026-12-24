"""Which package may use which: docs/architecture.md. Without this, they end up all using each other."""
import ast
import re
from pathlib import Path

TALA = Path(__file__).resolve().parents[2] / "src" / "tala"
MAY_USE = {
    "shared": set(),
    "breast": {"shared"},
    "chest": {"shared"},
    "accounts": {"shared"},
    "exams": {"shared", "accounts", "updates", "central"},
    "updates": {"shared", "accounts"},
    "central": {"shared", "updates"},
    "hospital_link": {"shared", "accounts", "updates", "central", "exams"},
    "api": {"shared", "breast", "chest", "accounts", "updates", "central", "hospital_link", "exams"},
    "hospital_server": {"shared", "accounts", "updates", "central", "api", "exams"},
    "desktop": {"shared", "chest", "accounts", "updates", "central", "hospital_link", "api", "exams"},
}


def imports(file):
    for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (name.name for name in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, f"{file}: relative import"
            yield node.module
            yield from (f"{node.module}.{name.name}" for name in node.names if node.module == "tala")


def test_packages_only_use_those_below_them():
    assert {p.name for p in TALA.iterdir() if (p / "__init__.py").exists()} == set(MAY_USE)
    for package, allowed in MAY_USE.items():
        for file in (TALA / package).rglob("*.py"):
            used = {m.split(".")[1] for m in imports(file) if m.startswith("tala.")} - {package}
            assert used <= allowed, f"{file.relative_to(TALA)} uses {used - allowed}"


def test_the_domain_is_pure_python():
    for exam in ("breast", "chest"):
        for file in (TALA / exam / "domain").rglob("*.py"):
            for module in imports(file):
                assert module.split(".")[0] not in {"django", "rest_framework", "torch", "cv2", "pydicom"}, file
                assert not module.startswith("tala.") or module.startswith(f"tala.{exam}.domain"), file


def test_environment_variables_are_only_read_in_one_place():
    for file in TALA.rglob("*.py"):
        if file.name != "config.py":
            assert not re.search(r"environ\W.*TALA_", file.read_text(encoding="utf-8")), file
