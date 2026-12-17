"""Put a model in a package of its own: its weights, its threshold with the evaluation that set it, and its licence.

    cd backend
    uv run python ../packaging/build_model.py ../packaging/dist/tala-model                  # the one of the installers
    uv run python ../packaging/build_model.py ../packaging/dist/goma --version 1.1.0 --zip \\
        --head ../artifacts/weights/heads/goma.pt --card config/models/mammo_clip_cancer_goma.json \\
        --patients "patientes de Goma" --african

The first one is inside the full installers, for computers that have none. The zip file is for hospitals that already
have one: sign_release.py signs it, after its evaluation was approved (docs/updates.md). Its version is in
backend/config/models/VERSION: raise it with each change of the weights or of the card.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import zipfile
from pathlib import Path

from tala.breast.infrastructure.model_card import load_alert_policy
from tala.updates.installed_model import FORMAT, describe

REPO = Path(__file__).resolve().parents[1]
WEIGHTS = REPO / "artifacts/weights/mammo-clip-downstream/Models/Classifier/fine_tune"
CONFIG = REPO / "backend/config/models"


def build(target: Path, version: str, head: Path | None = None, card: Path = CONFIG / "mammo_clip_cancer.json",
          patients: str = "", african: bool = False, weights: Path = WEIGHTS) -> Path:
    load_alert_policy(card, head)  # refuses a card that was not made with this last layer
    if head and not patients:
        raise SystemExit("--patients: say on whom this model was measured, in French. The app shows it.")
    shutil.rmtree(target, ignore_errors=True)
    files = {}
    for task in ("cancer", "mass", "calcification"):
        found = list((weights / task).glob("*.pth"))
        if len(found) != 1:
            raise SystemExit(f"Expected one .pth in {weights / task}, found {len(found)}. See docs/setup.md.")
        files[f"weights/{task}/{found[0].name}"] = found[0]
    licence = REPO / "third_party/Mammo-CLIP/LICENSE.txt"
    files["LICENSE.txt"] = licence
    if head:
        files["head.pt"] = head
    for name, origin in files.items():
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(origin, target / name)
    content = json.loads(card.read_text(encoding="utf-8"))
    if patients:
        content["evaluation"].update(patients=patients, african_patients=african)
    (target / "card.json").write_text(json.dumps(content, indent=2, ensure_ascii=False), encoding="utf-8")
    fingerprints = {name: hashlib.sha256((target / name).read_bytes()).hexdigest() for name in [*files, "card.json"]}
    described = {"version": version, "format": FORMAT, "files": fingerprints}
    (target / "model.json").write_text(json.dumps(described, indent=2), encoding="utf-8")
    describe(target)
    return target


def pack(folder: Path) -> Path:
    described = describe(folder)
    archive = folder.parent / f"tala-model-{described['version']}.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as output:
        for name in ["model.json", *described["files"]]:
            output.write(folder / name, name)
    return archive


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("target", type=Path, help="folder to make; replaced if it exists")
    parser.add_argument("--version", default=(CONFIG / "VERSION").read_text(encoding="ascii").strip())
    parser.add_argument("--head", type=Path)
    parser.add_argument("--card", type=Path, default=CONFIG / "mammo_clip_cancer.json")
    parser.add_argument("--patients", default="")
    parser.add_argument("--african", action="store_true", help="it was measured on African patients")
    parser.add_argument("--zip", action="store_true", help="also make the file for the hospitals")
    args = parser.parse_args()
    folder = build(args.target, args.version, args.head, args.card, args.patients, args.african)
    print(f"Model {args.version}: {pack(folder) if args.zip else folder}")


if __name__ == "__main__":
    main()
