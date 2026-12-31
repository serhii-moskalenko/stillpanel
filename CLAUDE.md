# Stillpanel: notes for an agent

A wall panel for Home Assistant on an old e-ink reader, with its own dashboard editor. Only PocketBook is supported for now. This repository is **public**.

- **Nothing private in here**: no names of rooms, entity ids, addresses, keys, e-mails or photos of a real home, neither in code nor in tests, texts, commits or releases. Commits use the GitHub noreply address set in this repository.
- Files, texts on the screen, comments and commits are in English.
- Tests, build and the map of the files: `docs/DEVELOPMENT.md`. What the reader and Home Assistant say to each other: `PROTOCOL.md`.
- Test in the throwaway Home Assistant of `tests/live`, never in a real home: a tap there switches real lamps.
- `custom_components/stillpanel/__init__.py` is the only file whose change makes people restart Home Assistant. Leave it alone if you can.
- Sizes are in millimetres: the first reader is 758x1024 at 212 dpi (90.8 x 122.7 mm, 1 mm = 8.35 px). Text at least 3 mm, things to tap about 9 mm and never under 8 mm.
- In the editor a card never refuses to move when others can make room: they shift right, else down.
- Work happens on `develop`: a branch of its own for every task, a pull request **into `develop`** (`gh pr create --base develop`, because GitHub proposes `main`), the live tests that fit the change, green checks, then merge it yourself with a merge commit. Nobody pushes to `develop` or `main` directly. After the merge, install the branch `develop` in the maintainer's own home through the Marketplace and look whether the reader and its pages are well.
- `main` holds releases only. A pull request into `main`, a beta and a release (`v<version>`, the steps are in `docs/DEVELOPMENT.md`) happen only when the owner says so; homes get a release through the Marketplace of Home Assistant.
- Pull requests from others are closed; issues and discussions are open.
