# Tests and build

You need Docker. For the tests in a browser also Node with Playwright and Chrome.

| What | How |
|---|---|
| Image with Home Assistant and its test tools | `docker build -t stillpanel-tests -f tests/Dockerfile tests` |
| Every card in every size | `sh tests/cards.sh` |
| The integration inside Home Assistant | `sh tests/integration.sh` |
| Pictures of all cards to look at | `python3 tests/gallery.py /tmp/gallery` (needs Pillow) |
| App for PocketBook: build and tests | `sh reader/pocketbook/build.sh` |
| The whole way in a real Home Assistant | `sh tests/live/start.sh /tmp/live && node tests/live/editor.cjs /tmp/live && node tests/live/pocketbook.cjs /tmp/live` and, on another fresh one, `templates.cjs`, `boards.cjs`, `work.cjs`, `pages.cjs`, `move.cjs` and `code.cjs` |
| An update of a running Home Assistant without a restart | `sh tests/live/update.sh /tmp/update` |
| How cards make room for each other | `node tests/flow.mjs` |

`start.sh` makes a throwaway Home Assistant with a demo home on `127.0.0.1:18130`. Give it a new folder each time, and another port as the second argument to run several side by side. It is removed with `docker rm -f stillpanel-test-18130`.

## Where things are

| File | What it does |
|---|---|
| `__init__.py` | Loads all the others, and loads them again after an update. It is the only file that needs a restart when it changes, so leave it alone if you can |
| `run.py` | Start, stop, the action `stillpanel.show` |
| `model.py` | Kinds of cards, the squares of a screen, the check of a saved page |
| `draw.py`, `icons.py` | Drawing in millimetres, in shades of grey |
| `cards.py`, `views.py`, `page.py` | One function per card, the large ones in `views.py`; the page, the tabs and the windows |
| `rooms.py` | The page of a room that makes itself |
| `home.py`, `facts.py` | What is read from Home Assistant for a page |
| `viewer.py`, `session.py`, `trial.py` | What a touch does; one reader; "Try it" |
| `code.py`, `coded.py`, `pen.py` | What people write themselves: the functions of the templates, running them, and exact drawing |
| `text.py`, `guide.md` | A dashboard as YAML and back; the guide for people and for an AI |
| `hub.py`, `http.py`, `api.py` | Readers and their keys; the questions of readers; the commands of the editor |
| `frontend/` | The editor (`editor.js`), its code (`code.js`), how cards make room (`flow.js`), the tree of pages (`tree.js`), a dashboard as a file (`files.js`), the readers (`setup.js`), the page for browsers (`reader.html`) |

A new card needs an entry in `KINDS` in `model.py`, a function in `cards.py` or `views.py`, sample data in `sample.py`, and an entry in the library of `editor.js`. The tests then try it in every size.

A new template is one more entry in `TEMPLATES` in `sample.py`, on 12 by 16 squares. The editor shows it by itself.

The app for PocketBook is built against the system library of the reader. `build.sh` downloads that library; it belongs to PocketBook and is not part of this repository.

## A new version

1. Change the version in `manifest.json` and `const.py`, and write what is new in `CHANGELOG.md` under `## <version>`. If `stillpanel.c` changed, raise `APP_VERSION` there and `READER_APP` in `const.py`, build it, and say in the changes that the app must be copied again.
2. When the checks on GitHub are green, make a release with the tag `v<version>` and the same text. The Marketplace shows it to everybody who has Stillpanel.

Do not import inside functions, and keep nothing in modules that must outlive an update: all of them but `__init__.py` are thrown away then.
