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
   to them, in `client/build/releases/1.2.0`.
3. In TALA Central, Versions: announce it, with that file. TALA Central checks that GitHub has the files that were signed. Without
   the file, hospitals only learn that the version exists. **The installers contain Mammo-CLIP**: not before its authors agree
   ([licences.md](licences.md)).

**Without internet**: copy that whole folder to a USB stick instead of 3.

**Where hospitals download from.** The private GitHub release. The hospital server asks TALA Central, which only answers a connected
hospital, for an announced version. It gives a link made by GitHub that stops working within the hour; after a long cut, the
server asks for another one and continues. Nothing is public, and nothing is copied. TALA Central needs a key that can read that
repository: [central/README.md](../central/README.md).

## At the hospital

1. **An administrator allows it**: in the app, on any computer, or on the hospital server: Serveur TALA Health > **Mises à jour**. With
   a USB stick, start there: it asks for the stick's folder.
2. The hospital server downloads each installer it needs once, and continues after a cut. Computers then get them from it.
3. **The server first**: Serveur TALA Health > Mises à jour > OUI. It makes a backup before ([going-back.md](going-back.md)).
4. **Then each computer**: the app says that the version is ready, and anyone can press **Installer**. On macOS, the person drags the
   new app into Applications.

A computer used alone does the same without a server; its USB stick's installer is started by hand.

A newer version must be allowed again. An older one is refused.

## For developers

`backend/src/tala/updates/`: `manifest.py` (what is signed), `store.py` (files that arrive in pieces), `service.py` (the steps).
`api/update_views.py`, and in the app `client/lib/features/updates/`. Files wait in `updates/`, in the data folder, until the
version is installed.
