# Changelog

## 0.1.0

The first version.

- Dashboard editor in the sidebar of Home Assistant: an empty page of squares, sections and 26 kinds of cards, each tied to a real device, list, calendar or room. Tabs are optional. "Try it" shows how the page behaves without switching anything.
- Cards make room for each other: one that is dragged, added or made larger moves the others to the right or down. Every card has its own delete button.
- Pages that are not in the tab bar: a card opens them, an arrow leads back.
- Code: the whole dashboard as YAML beside its picture, pages and cards of your own code, windows, programs, and a text that lets an AI write it. An automation can turn a reader to a page with `stillpanel.show`.
- Own kinds of cards: a dashboard can bring widgets with their code and fields, which are used in the editor like all other cards, and its own tab bar.
- The editor shows the pages as a tree under the tab they belong to. Long names stay inside their buttons and move past.
- Rooms: a tap on the name of a room opens a page with all its devices. It makes itself, or you make your own from it. Off, Dim and Bright can start your own automations.
- Thermostat with modes and fan, a month to plan in with new events and calendars to hide, the whole weather, batteries, warnings, the last 24 hours, and the light of the screen as cards.
- A dashboard can be saved to a file and opened in another Home Assistant; devices that are missing there are asked for.
- A dashboard can have its own clock (12 or 24 hours) and first day of the week.
- Several dashboards for every reader: save, copy, also to another reader, and change them from the editor, on the reader or from an automation.
- Readers: an app for PocketBook, and a page for anything with a browser.
- A PocketBook whose Wi-Fi hangs switches it off and on by itself, with growing pauses. The page stays for half a minute with a note at the top, a touch that never left is tried once more, and `log.dat` tells how long each gap was and how full the battery was.
- Updates without a restart of Home Assistant: a new version is taken over within a minute. One that cannot be loaded changes nothing.
- Changes redraw only their part of the screen. A full refresh clears the screen once an hour and, if you want, when you change the tab.
- Unlocking a door and opening a gate or a garage asks first, or asks for a PIN.
- Front light of a PocketBook: left alone, fixed, or by the sun.
