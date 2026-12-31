# Stillpanel: notes for an agent

A wall panel for Home Assistant on an old e-ink reader, with its own dashboard editor. Only PocketBook is supported for now. This repository is **public**.

- **Nothing private in here**: no names of rooms, entity ids, addresses, keys, e-mails or photos of a real home, neither in code nor in tests, texts, commits or releases. Commits use the GitHub noreply address set in this repository.
- Files, texts on the screen, comments and commits are in English.
- Tests, build and the map of the files: `docs/DEVELOPMENT.md`. What the reader and Home Assistant say to each other: `PROTOCOL.md`.
- Test in the throwaway Home Assistant of `tests/live`, never in a real home: a tap there switches real lamps.
- `custom_components/stillpanel/__init__.py` is the only file whose change makes people restart Home Assistant. Leave it alone if you can.
- Sizes are in millimetres: the first reader is 758x1024 at 212 dpi (90.8 x 122.7 mm, 1 mm = 8.35 px). Text at least 3 mm, things to tap about 9 mm and never under 8 mm.
- In the editor a card never refuses to move when others can make room: they shift right, else down.
- `main` takes direct pushes. A release (`v<version>`, the steps are in `docs/DEVELOPMENT.md`) goes out only when the owner says so; homes get it through the Marketplace of Home Assistant.
- Pull requests from others are closed; issues and discussions are open.
