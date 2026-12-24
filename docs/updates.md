# Updates in hospitals

How a new version reaches a hospital's computers. Nobody installs anything from a distance: an administrator of the hospital allows
the version, then a person starts the installer on each computer, when no analysis is running.

```
TALA team: signs ──▶ TALA Central: announces ──▶ hospital server: downloads once ──▶ each computer: checks, installs
        └──────────────── USB stick ──────────────────┘
```

**The signature.** Each release comes with a small file, `tala-1.2.0.talaupdate`, signed with a key that only the team has. It holds
the fingerprint of each installer. Every computer checks it again: neither TALA Central, nor the hospital server, nor a USB stick is
trusted. This is not Windows' own signature ([releasing.md](releasing.md)): Windows still shows its warning.

**The app and the model have separate versions.** The model takes half of the app's installer, and changes rarely. It lives in the data
folder of each computer, so replacing the app leaves it there. A new one has its own signed file (`tala-model-1.1.0.talaupdate`), and
hospitals allow it separately.

## Once: the key

On a computer of the team, not on a server:

```bash
cd backend
uv run python ../packaging/sign_release.py key ~/tala-update.key
```

- Commit `backend/config/update_key.txt`, the public part. **Only the versions built after that accept
  updates**: v1.1.0 and older must be updated by hand.
- **Keep `~/tala-update.key` off GitHub, off servers, and away from hospitals**, with a copy on a USB stick in a safe. If it is lost,
  hospitals must be updated by hand once, with a version that knows a new key. If it is stolen, someone else can send them updates.
- Decide who keeps it, and who may say yes to a release.

## For each release

The quickest way is to ask Claude Code to publish the version (`/release`): it does this, and asks before signing.

1. Publish it ([releasing.md](releasing.md)).
2. On the computer that has the key:
   ```bash
   make sign-release VERSION=1.2.0 NOTES="Ce qui change, en français : les hôpitaux le lisent"
   ```
   It downloads the three installers from GitHub, checks that they are the ones GitHub built, and writes `tala-1.2.0.talaupdate` next
   to them, in `client/build/releases/1.2.0`. It adds the version's release notes,
   `client/assets/release_notes/1.2.0.md`, and refuses to sign without them.
3. In TALA Central, Versions: announce it, with that file. TALA Central checks that GitHub has the files that were signed. Without
   the file, hospitals only learn that the version exists. **The installers contain Mammo-CLIP**: not before its authors agree
   ([licences.md](licences.md)).

**Without internet**: copy that whole folder to a USB stick instead of 3.

**Where hospitals download from.** The private GitHub release. The hospital server asks TALA Central, which only answers a connected
hospital, for an announced version. It gives a link made by GitHub that stops working within the hour; after a long cut, the
server asks for another one and continues. Nothing is public, and nothing is copied. TALA Central needs a key that can read that
repository: [central/README.md](../central/README.md).

## For a new model

Not with each version of the app: only when the weights, the last layer or the threshold change.

1. **Evaluate it**: `make evaluate`, or `adapt_to_site.py` for a hospital ([research/README.md](../research/README.md)). A person responsible
   for the clinical side must agree to the figures: hospitals decide on them.
2. **Package it**, with a new number, and publish it as its own GitHub release:
   ```bash
   cd backend
   uv run python ../packaging/build_model.py ../packaging/dist/goma --version 1.1.0 --zip \
       --head ../artifacts/weights/heads/goma.pt --card config/models/mammo_clip_cancer_goma.json \
       --patients "patientes de Goma" --african
   gh release create model-v1.1.0 ../packaging/dist/tala-model-1.1.0.zip --latest=false --title "Modèle 1.1.0" --notes "..."
   ```
   `--patients` and `--african` say on whom it was measured: the app shows it. A model for one hospital is offered to **all** those
   connected to TALA Central: give it to that hospital on a USB stick instead.
3. **Sign it**: `make sign-model VERSION=1.1.0 NOTES="..."`. It refuses a package that a computer could not use, or without an evaluation.
4. **Announce it** in TALA Central > Versions, with the signed file, or copy the folder to a USB stick.

If it is also to be in the full installers, change `backend/config/models/VERSION` and the model card in a pull request.

**There is no going back to an older model by hand**: publish the older one again under a higher number.

## At the hospital

1. **An administrator allows it**: in the app, on any computer, or on the hospital server: Serveur TALA Health > **Mises à jour**. With
   a USB stick, start there: it asks for the stick's folder.
2. The hospital server downloads each installer it needs once, and continues after a cut. Computers then get them from it.
3. **The server first**: Serveur TALA Health > Mises à jour > OUI. It makes a backup before ([going-back.md](going-back.md)).
4. **Then each computer**: the app says that the version is ready, and anyone can press **Installer**. On macOS, the person drags the
   new app into Applications.

A computer used alone does the same without a server; its USB stick's installer is started by hand. It can receive a new model from the
internet only.

**A new model**: refused while a study of TALA Central is open in the hospital, so that its figures come from one model. Otherwise
an administrator sees its figures, in the app or in the hospital server's menu, and allows it. Each computer then
receives it, and uses it **from the next start of the app**. If it cannot be loaded, the app says that the engine stopped; the next
start uses the model from before, and administrators are told. Each exam says which model gave its result.

**Two installers for each system.** `TALA-Health-Setup.exe` and `.dmg` contain the models, for a computer that has none.
`TALA-Health-Update.exe` and `.dmg` do not: computers that have a mammogram model choose it by themselves.
**They do not bring the chest CT model (Sybil)**: a computer installed before it existed needs the full installer once, by hand. The
updates after that keep it. Update the hospital server first: one
from before this only knows the full ones.

A newer version must be allowed again. An older one is refused. Before allowing it, an administrator can read its notes, in the app
(**Lire les notes de version**) or in the menu of the hospital server. They travel in the signed file: versions signed before 1.3.0
have only their sentence.

## For developers

`backend/src/tala/updates/`: `manifest.py` (what is signed), `store.py` (files that arrive in pieces), `service.py` (the steps), `installed_model.py` (the model on a computer).
`api/update_views.py`, and in the app `client/lib/features/updates/`. Files wait in `updates/`, in the data folder, until the
version is installed.
