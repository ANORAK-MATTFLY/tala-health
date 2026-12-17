---
name: release-notes
description: Write the release notes of a TALA Health version or model - the French note hospitals read in the app, the GitHub release page for the team, and the French "Notes de version" for a hospital. Use when the user asks for release notes, a changelog, what changed in a version, or a text to announce an update, and when the release skill needs notes.
---

# Release notes

Three texts, for three readers. Write the ones that were asked for; if it is unclear, the first two.

| Text | Reader | Language | Where it goes |
|---|---|---|---|
| **Signed note** | A clinician or administrator, in the app | French, 1 or 2 sentences, 250 characters at most | `NOTES=` of `make sign-release` or `make sign-model`, and the same text in TALA Central |
| **Release page** | The TALA team | English | The GitHub release |
| **Notes de version** | A hospital: administrator, clinicians, IT | French, one page | `client/assets/release_notes/X.Y.Z.md`: in the app (Aide > Notes de version) and the hospital server's menu. Signed with the version, administrators read them before allowing it |

The history in `docs/releasing.md` is the technical record, written by the `release` skill. The notes must not contradict it.

## 1. Find what changed

For a published version; before its tag exists, use `origin/master` instead of `vX.Y.Z`:

```bash
git fetch --tags origin
git tag -l 'v*' --sort=-v:refname                                     # the version before
git log --first-parent --format='%h %s%n%b' vPREVIOUS..vX.Y.Z         # what was merged
gh pr view <number> --json title,body                                 # each one: what it does, and its limits
gh release view vX.Y.Z --json url,assets                              # files and sizes
```

Read every pull request, not only its title: limits and untested parts are in the description. Read the version's entry in
`docs/releasing.md` too, if it is there. For a model: its evaluation, in its `card.json`.

## 2. Keep what matters to the reader

For each change, ask: **what can this person do, or what must they do, that they could not or need not before?** No answer:
leave it out, or put it under "For the team" on the release page. Refactoring, tests, skills and workflows are never in a French
text.

Order: what someone must do, then new features, then improvements, then fixes. Group several pull requests that make one feature.

## 3. Write it

- **Start with the benefit, not the mechanism.** "Les fichiers DICOM compressés peuvent être analysés", not "Ajout de GDCM".
- **Short, concrete sentences.** Present tense, one idea each. Numbers with their unit: "182 Mo au lieu de 497".
- **No advertising**: no "révolutionnaire", "puissant", "nous sommes ravis", no emoji, no exclamation mark.
- **French texts**: the words of the app (`client/lib/core/wording.dart` and its screens): poste, serveur de l'hôpital, code PIN,
  Réglages, administrateur. Never API, backend, build, IA générative, commit, or a pull request's number.
- **Screens and buttons** by the exact name they have in the app: check it in `client/lib/`.

**Never, as this is about patients:**

- say or suggest that detection is better, faster or safer without a measurement of that very version. If the model is the same,
  say that the results do not change;
- give a figure without its source and the patients it was measured on;
- present the tool as a diagnosis, or as approved, certified or clinically validated;
- hide a limit or a known risk. Say "pas encore essayé" when it is not known;
- name a patient, a hospital, a doctor or a colleague; or describe a security weakness that installed versions still have: say what
  to install, and tell the user about it separately.

## Signed note

The app puts it after "La version 1.2.0 de TALA Health est disponible." or "... est prête à être installée.", so it must read well
there, and not repeat the version. It cannot be changed once signed. For a model, it comes after "Un nouveau modèle d'analyse est
disponible : 1.1.0.", and the app shows the figures itself.

> TALA Health lit maintenant les fichiers DICOM compressés. Les prochaines mises à jour se feront depuis l'application, avec l'accord
> d'un administrateur.

## Release page

Leave out a section that would be empty.

```markdown
One or two sentences: what this version is for.

## Before you install
What must be done or known: installing by hand, the order of updates, what is not compatible.

## New
## Improved
## Fixed

## Known limits
Not signed, no demo cases, what was not tried on a real computer. Not for hospitals before the licence of Mammo-CLIP is settled.

## Files
| File | Size | For |

## Going back
Whether the previous version can read the data: link to docs/going-back.md.

## For the team
Changes that only developers see, with their pull requests.

**Full changelog**: https://github.com/ANORAK-MATTFLY/tala-health/compare/vPREVIOUS...vX.Y.Z
```

## Notes de version

Hospitals read them in the app, offline, with those of every version before. So **they must be on `master` before the version is
tagged**, and they are read for years: write what stays true ("À sa publication, cette version n'avait pas encore été essayée..."). When
a later version makes a limit wrong, leave the old notes as they were.

The app shows only this: one `#` title, the date in `*italics*`, `##` headings, `-` and `1.` lists on one line each, `**bold**` and
`` `file names` ``. No links, tables or images; a test of the app checks it.

```markdown
# TALA Health X.Y.Z

*Date en toutes lettres*

Une ou deux phrases : ce que cette version apporte à l'hôpital.

## À faire
Étapes numérotées : le serveur de l'hôpital d'abord, puis les postes. Qui le fait, et ce qui est gardé (comptes, réglages).

## Nouveautés
## Améliorations
## Corrections

## À savoir
Limites connues. Le modèle d'analyse a-t-il changé ? TALA Health aide à repérer les images suspectes : il ne remplace pas l'avis
d'un radiologue.

## En cas de problème
Ce qu'il faut faire, et comment revenir à la version précédente.
```

## 4. Check it

1. **Each statement has a source**: a pull request, the code or a measurement. Remove what has none.
2. Each button, menu and file name exists, and the sizes are those of the release.
3. The limits of the version are there, also in French.
4. Count the characters of the signed note: `printf %s "..." | wc -m`.
5. Read the French text as a doctor in a hurry: a word that needs an explanation must be replaced.

## 5. Hand it over

Show the texts to the user, and say what you left out or could not verify. Then, for each one:

- **Release page**: ask for confirmation, as it replaces what is there, then `gh release edit vX.Y.Z --notes-file <file>`. This does not
  touch the tag or the files.
- **Notes de version**: a pull request, with the `pr` skill. Ask the user to read them in it: hospitals rely on them. Run
  `make client-test`.
- **Signed note**: give it to the `release` skill, which asks its own question before signing. This skill never signs, announces or
  sends anything.
