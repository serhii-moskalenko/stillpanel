# How a reader talks to Home Assistant

Everything is drawn in Home Assistant. A reader shows grey pictures and says where it was touched, so an app for a new reader is small: `reader/pocketbook/src/stillpanel.c` is the whole one for PocketBook, `custom_components/stillpanel/frontend/reader.html` the one for browsers.

Both questions are `POST` with JSON of at most 4000 bytes, over `http` in the home network. There is no login and no token. From elsewhere the answer is 403.

## Connect: `/api/stillpanel/hello`

```json
{"kind": "browser", "model": "Tolino", "width": 758, "height": 1024, "dpi": 212, "app": "0.1.0", "key": "…"}
```

`width`, `height` and `dpi` describe the screen in its own pixels, held as it will hang. Without a `key` (32 to 100 letters and digits) Home Assistant makes one.

| Answer | Meaning |
|---|---|
| `{"code": "482913", "key": "…"}` | Show the code. It is valid for ten minutes. The key comes only if you brought none: save it, it is not sent again. Ask again every few seconds with the key |
| `{"panel": "ab12cd34"}` | Somebody typed the code into the app. Save the panel and go on with the page |
| 400 | The key or the size is not usable |
| 429 | Too many readers are waiting. One address has four places; a fifth reader there takes the place of the oldest |
| 503 | The integration does not run |

An app that is downloaded together with its settings, like the one for PocketBook, has its panel and key already and leaves this out.

## The page: `/api/stillpanel/page`

```json
{"panel": "ab12cd34", "key": "…", "have": 17, "format": "frame", "width": 758, "height": 1024, "touch": "a1b2c3", "battery": 87, "charging": true, "model": "623", "app": "0.1.0"}
```

`have` is the number of the picture on the screen, 0 for none. `touch` is the id of the place that was touched; leave it out otherwise. `"now": true` asks for an answer at once, also when nothing changed: use it after a lost connection to learn that it is back. `battery` and `charging` may be left out.

Without a touch the answer comes as soon as something changes, after 25 seconds at the latest. So allow about 35 seconds, and ask again at once after each answer. A touch is answered at once, or after about five seconds if a device is slow: allow eight.

There should be one question at a time. When a second one comes, the first is answered with `replaced`: wait five seconds before the next question.

| Answer | Meaning |
|---|---|
| 200 | A page, see below |
| 403 | Not in the home network |
| 410 | The reader was removed or its key was changed. Ask rarely from now on |
| 503 | The integration does not run. Try again later |

### `"format": "frame"`

For an app in C. Lines of text, an empty line, then the data of the parts one after another.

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

### `"format": "json"`

The same for a browser: `{"seq": 18, "light": [30, 40], "full": false, "areas": [["a1b2c3", 20, 20, 300, 100, 16, 1]], "parts": [[20, 20, 300, 100, "<PNG in base64>"]]}`. `areas` is `null` if they stay as they were. `"replaced": true` is there only when it is so.
