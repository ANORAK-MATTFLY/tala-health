from tala.updates import release_notes

NOTES = """# TALA Health 9.1.0

*17 décembre 2026*

Une phrase.

## À faire

1. **Le serveur d'abord** : lancez `Setup.exe`.

## À savoir

- Les résultats ne changent pas.

Il ne remplace pas l'avis d'un radiologue.
"""


def test_every_version_in_the_history_has_notes_that_the_menu_can_show():
    history = (release_notes.FOLDER.parents[2] / "docs" / "releasing.md").read_text(encoding="utf-8")
    titles = " ".join(line for line in history.splitlines() if line.startswith("### v"))
    published = set(release_notes.VERSION.findall(titles))
    assert published and published <= set(release_notes.versions())
    for version in release_notes.versions():
        assert len(release_notes.read(version)) < release_notes.MAX_CHARACTERS


def test_read_for_a_terminal():
    assert release_notes.as_text(NOTES) == (
        "TALA Health 9.1.0\n17 décembre 2026\nUne phrase.\n\nÀ FAIRE\n  1. Le serveur d'abord : lancez Setup.exe.\n\n"
        "À SAVOIR\n  • Les résultats ne changent pas.\n\nIl ne remplace pas l'avis d'un radiologue.")


def test_newest_first_and_nothing_outside_the_folder(tmp_path):
    for version in ("1.9.0", "1.10.0", "notes"):
        (tmp_path / f"{version}.md").write_text(version)
    assert release_notes.versions(tmp_path) == ["1.10.0", "1.9.0"]
    assert release_notes.read("../1.9.0", tmp_path) == "" and release_notes.read("2.0.0", tmp_path) == ""
