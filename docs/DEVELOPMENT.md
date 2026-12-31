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
| `readers.py` | The models of PocketBook: number, name, screen, light, colour, and whether somebody has tested one |
| `hub.py`, `http.py`, `api.py` | Readers and their keys; the questions of readers; the commands of the editor |
| `frontend/` | The editor (`editor.js`), its code (`code.js`), how cards make room (`flow.js`), the tree of pages (`tree.js`), a dashboard as a file (`files.js`), the readers (`setup.js`) |

A new card needs an entry in `KINDS` in `model.py`, a function in `cards.py` or `views.py`, sample data in `sample.py`, and an entry in the library of `editor.js`. The tests then try it in every size.

A new model is one more line in `MODELS` in `readers.py`. Set `tested` only when somebody had it running on a real one.

A new template is one more entry in `TEMPLATES` in `sample.py`, on 12 by 16 squares. The editor shows it by itself.

The app for PocketBook is built against the system library of the reader. `build.sh` downloads that library; it belongs to PocketBook and is not part of this repository.

## Branches

- `develop`: the work. Every change comes from a branch of its own through a pull request, with green checks. People get it only as a release. The maintainer's own home runs `develop` itself: after a merge the Marketplace downloads the branch there, and Stillpanel takes it over without a restart.
- `main`: what is released, and the page people see on GitHub. It takes pull requests from `develop`, and from `hotfix/<name>` when a released version needs a repair while `develop` holds unfinished work. After a hotfix, merge `main` into `develop` through a pull request.

Both are protected: pull requests with green checks only, merge commits only, no force push, no deletion. The checks on GitHub do not run the live tests of `tests/live`: run those yourself before the pull request.

## A new version

1. On `develop`: change the version in `manifest.json` and `const.py`, and write what is new in `CHANGELOG.md` under `## <version>`. If `stillpanel.c` changed, raise `APP_VERSION` there and `READER_APP` in `const.py`, build it, and say in the changes that the app must be copied again.
2. When the owner says so, make a pull request from `develop` into `main` and merge it when the checks are green.
3. If it should be tried first, the version is `<version>-beta.1`, and the release from `main` with the tag `v<version>-beta.1` is marked as a pre-release. The changes stay under `## <version>`. Repairs go through `develop` again and come out as `-beta.2`.
4. Make the release from `main` with the tag `v<version>` and the text of `CHANGELOG.md`. The Marketplace shows it to everybody who has Stillpanel.

A version that is out is never replaced and its tag is never moved: a repair is the next version, such as 0.2.1.

Do not import inside functions, and keep nothing in modules that must outlive an update: all of them but `__init__.py` are thrown away then.
