# Hinweise für Claude

Home-Assistant-Integration für BMW CarData (HACS). Öffentliches Repo: nichts aus privaten Repos übernehmen.
Die Integration liest nur. Geschrieben wird nur bei der Anmeldung (`auth.py`); nichts ans Fahrzeug.

## Prüfen statt raten

- Aussagen wie „geht“, „behoben“, „gilt überall“ nur mit Beleg: Befehl und Ergebnis, Test oder Datei:Zeile.
  Was nicht geprüft ist, ausdrücklich „nicht geprüft“ nennen. PRs füllen „Geprüft“ und „Nicht geprüft“ aus
  (`.github/pull_request_template.md`).
- Fehlendes nachschlagen (Code, Git-Historie, Doku) oder fragen, nie erfinden: keine geratenen Werte, keine
  erfundenen Texte, keine Behauptungen in Commit-Nachrichten oder PRs, die der Diff nicht belegt.
- Ein Fehlermuster überall beheben: alle Fundstellen suchen, nicht nur die offensichtliche, und die Regel mit einem
  Test festhalten.
- Vor jedem Merge `/code-review` anbieten und nur mit grünen Prüfungen mergen (Branch-Schutz auf `main`).
- Vor jedem Commit laufen die Tests (Git-Hook `.githooks/pre-commit`). Einmal je Klon einrichten:
  `git config core.hooksPath .githooks` und
  `python3.13 -m venv .venv && .venv/bin/pip install pytest-homeassistant-custom-component "paho-mqtt>=2.0.0"`.
  Kein `--no-verify`. Releases und Antworten an HACS nur nach Freigabe durch den Nutzer.
