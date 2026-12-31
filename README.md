# Stillpanel

Turn an old e-ink reader into a wall panel for Home Assistant. You make its pages yourself, in an editor inside Home Assistant, and the reader shows them.

![The editor and the reader](docs/images/editor.png)

- **Start with a template.** Choose a page that is ready, tap the yellow cards and choose your devices. **Next** leads you from one to the next.
- **Your own page.** Or start with an empty page of squares. Tap a square or drag over several, choose a card, choose the device it belongs to, press Save. Drag a card where you want it: the others make room, to the right or, where the row is full, down. A tapped card shows a button that deletes it, and Undo brings it back.
- **What you see is what the reader shows.** Home Assistant draws every card for both, so they cannot differ.
- **Calm.** Only the part that changed is redrawn. The screen does not flash all day.
- **Safe on a wall.** The reader gets no access to Home Assistant. It holds a key that opens its own page and nothing else, and only in your home network.

| Hallway | Bedside | Kitchen |
|---|---|---|
| ![](docs/images/page-1.png) | ![](docs/images/page-2.png) | ![](docs/images/page-3.png) |

## What it runs on

| Reader | How | State |
|---|---|---|
| PocketBook with a touch screen, firmware 4.4 or later | Its own app | Written for the PocketBook 623 (Touch Lux). Its own file is tested in an emulator with the C library of the reader; the screen, the buttons and the light were stand-ins. **Not tried on a real reader yet** |
| E-ink tablets with Android, old tablets and phones | Browser | Works |
| Kobo, Kindle | Their browser | Should work, not tested. Apps are planned |

You need Home Assistant 2026.10 or later.

## Install

1. Open **Settings → Marketplace** (HACS in Home Assistant before 2026.11), then **Custom repositories** in its menu. Add `https://github.com/serhii-moskalenko/stillpanel` with the type **Integration**, and download **Stillpanel**. Or copy `custom_components/stillpanel` into the `custom_components` folder of your configuration.
2. When Home Assistant asks for a restart, restart it.
3. **Settings → Devices & services → Add integration → Stillpanel**.
4. Open **Stillpanel** in the sidebar and press **Add a reader**.

### Updates

A new version appears under **Settings → Updates** with its list of changes. After **Update** Stillpanel takes the new version over by itself within about a minute; dashboards, readers and settings stay. **You need no restart.** The Marketplace still shows "restart required", because it does so for every integration: you can ignore it. If a version does need a restart, Stillpanel itself says so under **Settings → Repairs**, and the former version goes on until then.

The app on a PocketBook is not updated this way. Most changes do not need a new one, as Home Assistant draws the pages. When a version brings a new app, its list of changes says so: download it under **Readers** and copy it by cable.

### PocketBook

1. Choose **PocketBook**, check the address of Home Assistant and press **Download the app**. The address must be a number such as `192.168.1.10`, and it must not change: give Home Assistant a fixed address in your router.
2. Connect the reader by cable, choose **PC link**, and open the ZIP. In its folder `applications` are two things, `stillpanel.app` and the folder `stillpanel`. Copy both into the folder `applications` on the reader. Do not replace that folder itself: other apps may be in it.
3. Eject the reader, unplug it, and start **Stillpanel** in its **Applications**.

While the app runs the reader stays awake, so leave it on a charger. The menu button or the back button closes the app. When you copy a newer app later, close it on the reader first.

The app needs plain `http` in your home network. If Home Assistant itself is set up with its own certificate (`ssl_certificate`), the app cannot reach it. A proxy in front of Home Assistant or Nabu Casa is no obstacle.

### Anything with a browser

1. Choose **Anything with a browser**.
2. Open the address you see there, such as `http://192.168.1.10:8123/stillpanel-reader`, in the browser of the device.
3. Type the six digits it shows into Home Assistant.

## Tabs, pages and rooms

- **Tabs** stand in the bar at the bottom or at the top of the screen, up to 8 of them. One tab has no bar.
- **Pages** are not in the bar. A card opens them, and an arrow leads back. Add one with **Page** under the reader, then choose a card on another page and set **A tap opens**. The card **Page button** does nothing else: a few of them make a menu, for example on a tab "More".
- **Rooms.** The card **Room** has Off, Dim and Bright for all lamps of an area. A tap on its name opens a page with everything in the room: every lamp in steps, sockets, blinds, the thermostat, temperature. That page makes itself from the area in Home Assistant. If you want it otherwise, choose **An own page of this room, to change**, and it becomes a page like any other. You can also choose the lamps of a room one by one, and let Dim, Bright and Off start your own scenes, scripts or automations.

- **Which page belongs to which tab** is shown as a tree in the editor: under each tab stand the pages that open from it. The side of a page tells what opens it.

## Your own code

Cards are the quick way. When they are not enough, write the page yourself, or let an AI write it:

- **Code**, beside **Edit** and **Try it**, shows the whole dashboard as one YAML text, with a picture of the page in which your cursor stands. A mistake is told with its line and is never saved.
- A page can be made of code instead of cards. The code is a template of Home Assistant with functions that draw (`text`, `box`, `icon`, `button`, `chart` …) and actions for a touch (`call`, `go`, `open`, `run` …). It can draw the whole screen, with its own menu, windows over the page, and programs of several steps.
- A dashboard can bring its own kinds of cards (`widgets` in the text), with fields to fill in. They stand in the library under **Of this dashboard** and are moved, resized, set up and deleted like all others. It can bring its own tab bar too (`menu`).
- The card **Custom code** puts a piece of code among other cards.
- **Write with an AI** copies a text for the AI you use: the guide, the size of your screen, the names of your devices and this dashboard. Add your wish, and paste the answer over the code.

The guide is in the editor under **How to write it**, and in [guide.md](custom_components/stillpanel/guide.md).

Code can read and switch everything in your home, as you can. Stillpanel says so before it opens a file with code. Only administrators can write it, and a reader still gets nothing but the finished picture.

## A dashboard as a file

In the list of dashboards, **Save to a file** keeps the dashboard that is open with all its pages, and **Open a file** brings it back, also in another Home Assistant. When the same devices are there, the pages are the same as before. When some are not, Stillpanel asks which device takes the place of each one and proposes those with the same name. The file is the same YAML as under **Code**, so you can read and change it. It holds ids and names of your devices and rooms. It holds no key and no PIN of Stillpanel; what you write into your own code yourself is in it too. Files of earlier versions (JSON) still open.

## Several dashboards

A reader keeps up to 12 dashboards and shows one of them. In the editor, the button with the name of the dashboard opens the list: make a new one, rename, copy, delete, or press **Show**. A copy can also go to another reader; when its screen has another size, the cards find new places. Every reader has its own dashboards.

There are three more ways to change the dashboard on the screen:

- **Readers → Dashboard** in Stillpanel.
- On the reader itself: add the card **Switch or device** and choose the entity **Dashboard** of the reader. A tap shows the next one. Put this card on each of them, so that there is a way back.
- From an automation, with the action `select.select_option` and the same entity. For example, another dashboard in the evening.

## Cards

| Group | Cards |
|---|---|
| Time | Clock, date, calendar (next events, a day, or a month where you choose days and add events), weather (now, days, or everything) |
| Home | Light, switch or device, room, thermostat (small, or with modes and fan), blinds or door, lock, button for a scene or script, vacuum, music |
| Information | List, sensor, graph, house check, batteries, last 24 hours |
| Layout | Page button, page title, screen light, text, line, section, custom code, empty place |

Lists are the to-do lists of Home Assistant, so every list that is there works: Local to-do, AnyList, Todoist, Bring and others.

## Privacy and safety

- A reader never gets a token of Home Assistant. Home Assistant saves only a hash of the reader's key.
- Home Assistant answers a reader only in the home network, not through Nabu Casa or the internet. If your own proxy makes Home Assistant public, it must pass on the address of the visitor (`X-Forwarded-For` and `trusted_proxies`) or block `/api/stillpanel/`: otherwise everybody looks like somebody at home.
- A reader can press only what is on its page. An id of a button it does not show does nothing.
- Unlocking, and opening a gate or a garage, asks "Are you sure?". You can demand a PIN or switch the question off. Home Assistant must know that it is a garage, a gate or a door: look at "Show as" in the settings of the cover.
- The connection is plain `http`: somebody inside your Wi-Fi could read the page and the key. Whoever takes the reader from the wall can press what is on it. Remove a lost reader in **Readers** and its key stops working at once.
- Nothing is sent anywhere else. There are no statistics.

## Known limits

- The words on cards are English. Names of devices are shown as you gave them.
- Dates in the list look come from the due date. Categories of AnyList are not passed on by Home Assistant.
- A device that reaches Home Assistant over a public IPv6 address counts as away from home. Use the IPv4 address.
- Emoji and scripts other than Latin, Greek, Cyrillic and Hebrew are not in the font.

## Help and ideas

Report a fault or an idea in **Issues**, ask questions in **Discussions**. Pull requests are closed for now. You may fork the project and make your own version; see [PROTOCOL.md](PROTOCOL.md) if you want to write an app for another reader, and [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) for the tests and the build.

## Support

Stillpanel is free. If it is useful to you, you can support its development on [GitHub Sponsors](https://github.com/sponsors/serhii-moskalenko) or, without a GitHub account, on [Ko-fi](https://ko-fi.com/stillpanel).

## Licence

[MIT](LICENSE). The fonts Arimo and Liberation Sans are under the [SIL Open Font License](custom_components/stillpanel/fonts/OFL.txt).

Stillpanel is not connected with PocketBook, Rakuten Kobo, Amazon or the Open Home Foundation.
