# How a reader talks to Home Assistant

Everything is drawn in Home Assistant. A reader shows grey pictures and says where it was touched, so an app for a new reader is small: `reader/pocketbook/src/stillpanel.c` is the whole one for PocketBook.

The question is a `POST` with JSON of at most 4000 bytes, over `http` in the home network. There is no login and no token. From elsewhere the answer is 403.

The app is downloaded together with its settings: the address of Home Assistant, the number of the panel and its key.

## The page: `/api/stillpanel/page`

```json
{"panel": "ab12cd34", "key": "…", "have": 17, "format": "frame", "width": 758, "height": 1024, "touch": "a1b2c3", "battery": 87, "charging": true, "model": "623", "firmware": "W623.4.4.614", "app": "0.2.0"}
```

`have` is the number of the picture on the screen, 0 for none. `touch` is the id of the place that was touched; leave it out otherwise. `"now": true` asks for an answer at once, also when nothing changed: use it after a lost connection to learn that it is back. `format` is always `frame`. `width` and `height` are the pixels of the screen, held upright. `battery`, `charging`, `model`, `firmware` and `app` may be left out; the page **Readers** shows them.

Without a touch the answer comes as soon as something changes, after 25 seconds at the latest. So allow about 35 seconds, and ask again at once after each answer. A touch is answered at once, or after about five seconds if a device is slow: allow eight.

There should be one question at a time. When a second one comes, the first is answered with `replaced`: wait five seconds before the next question.

| Answer | Meaning |
|---|---|
| 200 | A page, see below |
| 403 | Not in the home network |
| 410 | The reader was removed, its key was changed or `format` is missing. Ask rarely from now on |
| 503 | The integration does not run. Try again later |

### The answer

Lines of text, an empty line, then the data of the parts one after another.

```
stillpanel 1
seq 18
light 30 40
refresh part
areas 2
area a1b2c3 20 20 300 100 16 1
area d4e5f6 0 300 758 60 0 0
part 20 20 300 100 812

<812 bytes>
```

| Line | Meaning |
|---|---|
| `stillpanel 1` | The version of this format |
| `seq N` | The number of this picture, the next `have` |
| `light NOW TOUCHED` | Brightness of the front light in percent: normally, and for a while after a touch. `-1 -1`: leave it alone |
| `refresh full` or `part` | `full`: the parts make the whole page, clear the screen once |
| `replaced` | See above. The picture stays |
| `areas N` | The places that can be touched follow, N lines. No such line: they stay as they were |
| `area ID X Y W H R PRESS` | A place; R is the radius of its corners. If places lie on each other, the last one counts. `PRESS 1`: turn it black at once, inside its rounded shape, before you send the touch |
| `part X Y W H BYTES` | A rectangle of the picture, compressed with zlib: one byte per pixel, 0 black to 255 white, row by row |

If `have` is one of the last four pictures sent, only the changed parts come. Otherwise the whole page comes with `refresh full`.

If you turned a button black and no part covers it, draw it again from the picture you have.
