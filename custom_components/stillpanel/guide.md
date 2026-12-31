# Stillpanel: a dashboard as code

A dashboard for an e-ink screen of a reader, connected to Home Assistant. It can be made of cards on a grid of squares, of code, or of both. This guide is for people and for an AI that writes a dashboard for somebody.

The code of a dashboard is one YAML text. Pages with code are **Jinja templates of Home Assistant** that call drawing functions. Everything a template can do in Home Assistant works (`states()`, `state_attr()`, `is_state()`, `now()`, `area_entities()`, `namespace`, macros …).

The screen is black, white and 16 greys, about 15 cm high, and is touched with a finger. Changes take half a second, nothing moves. So: large letters (26 and more in a design 758 wide), buttons 80 or higher, thin grey lines, black for what is on, no animation, no small grey text.

## The whole text

```yaml
stillpanel: 1
name: Hall
bar: bottom          # where the tab bar of Stillpanel is: bottom or top
labels: both         # both, name or icon
position: up         # up or side
screen: [758, 1024]  # the size the code is drawn in. Stillpanel fits it to every reader. Without it: 758 wide and as high as the reader

vars:                # variables of the whole dashboard; every page sees them and put() changes them
  floor: 1
  lamps: [light.sofa, light.desk]

icons:               # own icons, 24 by 24, lines take the colour that icon() is given
  cup: '<path d="M4 8h12v6a4 4 0 0 1-4 4H8a4 4 0 0 1-4-4zM16 9h2a2 2 0 0 1 0 5h-2"/>'

programs:            # steps of a Home Assistant script, started with run('good_night')
  good_night:
    - action: light.turn_off
      target: {entity_id: all}
    - action: stillpanel.show
      data: {page: home, say: Good night}

menu: |              # instead of the tab bar of Stillpanel, on pages made of cards. Drawn in the coordinates of the whole screen; leave it out for the usual bar
  {{ button(24, 920, 340, 88, go('home'), 'Home', 'home', on=page == 'home') }}
  {{ button(394, 920, 340, 88, go('cards'), 'Lamps', 'bed', on=page == 'cards') }}

widgets:             # own kinds of cards: they are in the library of the editor and can be moved, resized, set up and deleted there
  lamp:
    name: Lamp
    icon: sofa
    hint: A lamp to switch
    size: [6, 3]     # width and height in squares when it is new
    least: [4, 2]    # and at the smallest
    fields:          # what the editor asks for; the code gets each as a variable
      which: {name: Lamp, type: entity, domains: [light]}
      words: {name: Text, default: Lamp}
    code: |
      {{ button(0, 0, w, h, call('light.toggle', which) if which else none, words, 'sofa', on=which and is_state(which, 'on')) }}

shared: |            # macros and values that every page can use
  {% macro title(text_) %}{{ text(24, 10, 600, 90, text_, 42) }}{% endmacro %}

tabs:                # the pages in the tab bar
  - id: home         # letters, digits, - and _, at most 24
    name: Home       # at most 16 letters
    icon: home
    full: true       # the code draws the whole screen, without the tab bar of Stillpanel
    vars: {day: 0}   # variables of this page; they begin anew when it is opened
    code: |
      {{ title(now().strftime('%H:%M')) }}
      {{ button(24, 120, 300, 90, call('light.toggle', 'light.sofa'), 'Sofa', 'sofa', on=is_state('light.sofa', 'on')) }}
      {{ button(24, 230, 300, 90, go('weather'), 'Weather', 'sun') }}
    pages:           # pages that belong to this tab: not in the bar, opened by go() or by a card
      - id: weather
        name: Weather
        code: |
          {{ button(24, 14, 84, 84, back(), icon='prev') }}
          {{ text(130, 14, 500, 84, state_attr('weather.home', 'temperature') ~ '°', 60) }}
  - id: cards        # a page made of cards
    name: Lamps
    cards:
      - kind: light
        at: [0, 0, 12, 3]        # x, y, width, height in squares; most readers have 12 by 16
        entities: [light.sofa]
      - widget: lamp             # a card of the kind that is described above
        at: [6, 3, 6, 4]
        with: {which: light.desk, words: Desk}
      - kind: code               # a card of code. w and h are its size
        at: [0, 3, 6, 4]
        code: "{{ box(0, 0, w, h) }}{{ text(20, 0, w - 40, h, 'Own', 40) }}"

windows:             # open over a page with open('sure'); a touch beside them does nothing, after a minute they close
  - id: sure
    name: Sure
    vars: {what: ''}
    code: |
      {{ box(80, 380, 598, 260, 30, 6, 'black') }}
      {{ text(120, 400, 518, 100, 'Really ' ~ what ~ '?', 40, align='center') }}
      {{ button(120, 510, 240, 100, close(), 'No') }}
      {{ button(398, 510, 240, 100, [close(), run('good_night')], 'Yes', on=true) }}
```

A page has either `cards` or `code`. Prefer cards: people can move, resize and delete them in the editor, which a page of code does not allow. For a look of your own, describe widgets and put them on the page as cards.

**Widgets.** A widget draws itself in its own card: `0, 0` is the corner of the card, `w` and `h` its size, `card` its id (empty in a page). People change its size, so work with `w` and `h` instead of fixed numbers. Every field is a variable in the code. Types of fields: `text`, `number`, `switch`, `choice` (with `options: {key: Words}`), `entity` and `entities` (with `domains: [light]`), `icon`, `page`. `default` is what a new card begins with.

**Exact places.** `exact: [x, y, width, height]` beside `at` puts a widget to the pixel in the size of `screen`. It counts on screens of the same form, until somebody moves a card of the page; then the squares of `at` count. So `at` must be right too.

## Drawing

x and y are counted from the upper left corner. Greys: `black`, `dark`, `grey`, `light`, `white`, or two digits from `00` (black) to `ff` (white); `INK`, `SOFT`, `EDGE`, `RULE`, `PAPER` are 00, 44, 88, cc and ff. `W` and `H` (also `w` and `h`) are the size of the page, window or card. What is drawn later lies on top.

| Function | What it draws |
|---|---|
| `box(x, y, w, h, r=22, line=2, edge='88', fill='ff', around=none)` | a rectangle with round corners; `line=0` without an edge, `fill='none'` leaves what is below |
| `rule(x, y, w, h=2, color='cc')` | a line |
| `text(x, y, w, h, text, size=30, bold=true, align='left', color='00', wrap=false)` | a text in the middle of the height; `align` is left, center or right; too long a text is cut with dots, `wrap=true` breaks it into lines |
| `icon(name, x, y, size=44, color='00')` | an icon of Stillpanel or an own one |
| `button(x, y, w, h, tap, text='', icon='', on=false, size=30, pic=44, line=3, r=18, edge='00', bold=true)` | a button; black when `on`. `tap` is an action or a list of them, `none` for no touch |
| `switch(x, y, on)` | a switch, 104 by 58; give it a `tap()` |
| `draw(x, y, w, h, stroke(points, thick), shape(points), …, color='00')` | lines and filled shapes; points `[[x, y], …]` are counted from x, y |
| `chart(x, y, w, h, points, low, high, thick=4)` | the line of `history()` |
| `tap(x, y, w, h, action, …)` | a place that can be touched, drawn or not. The later one wins |
| `width(text, size, bold=true)`, `short(text, size, room, bold=true)` | how wide a text is; a text cut to fit |
| `fresh(name)` | when this name changes, the reader clears its screen once. Use it when most of the page changes |

## What a touch does

An action is made by one of these functions and given to `button()` or `tap()`. A list of actions is done one after another; when one fails, the rest is not done.

| Function | What it does |
|---|---|
| `call('light.turn_on', 'light.sofa', brightness_pct=40)` | calls a service. With `expect={'light.sofa': 'on'}` it waits up to 2.5 s for this state (or `{'climate.x': {'temperature': 21}}` for an attribute) and says “Sofa did not answer” when `called='Sofa'` |
| `go('page', name=value)` | opens a page and sets its variables; `back()` leads to the page before |
| `swap('page', name=value)` | the same, but `back()` does not lead here |
| `back(name=value)`, `open('window', name=value)`, `close()` | the page before; a window; closes the window |
| `put(name=value)` | changes variables of the window, page or dashboard and draws again |
| `run('program', name=value)` | runs a program; it sees all variables |
| `say('text')`, `hush()` | shows a message for 8 s; takes it away |
| `ask('Name?', action, text='')` | opens the keyboard; `typed` in the action is what was typed: `ask('Name', put(name=typed))` |
| `confirm('Open the door?', action, text='', yes='Open')`, `pin('PIN', action)` | asks first; asks for the PIN of this reader |
| `need('cover.garage', 'closed', 'It moved')` | goes on only when the entity has this state |
| `remember(5, 'name', value)`, `forget('name')` | keeps a value for some seconds; `remembered('name', default)` reads it |
| `set_reader(light={'level': 30}, hidden_calendars=[…])` | the light of the reader and the calendars it hides |

## Data that takes a moment

These give `none` while the answer is on its way; the page is drawn again when it is there. Draw “Loading” for `none`.

| Function | What it gives |
|---|---|
| `fetch('weather.get_forecasts', entity_id='weather.home', type='daily', every=900, after=none)` | the answer of a service that only reads. Asked again after `every` seconds, when `after` changes, and after a `call()` of the same domain. `{}` when it failed |
| `events(['calendar.family'], first=none, days=7)` | `{'2026-01-31': [event, …]}`; an event has `name`, `at` (none: the whole day), `end`, `text` (its time or “All day”), `id` and `cal` (the calendar) |
| `history('sensor.temperature', hours=24)` | `[[0.0 … 1.0, value], …]`, 1.0 is now |
| `changes(['lock.door'], hours=24)` | the last changes: `entity`, `state`, `at` |

`sun('sunset', day=0)` gives the time of the sunset or sunrise. `once('name', value)` keeps a value until the page is left. `message()` gives the message to show, if the page shows it itself. `page` is the id of the page. `reader` has `name`, `battery`, `charging`, `glow_now` (its light), `light` (the settings of the light) and `hidden_calendars`.

## Programs

A program is a list of steps of a Home Assistant script. All variables of the dashboard, the page and `run()` can be used in it. The service `stillpanel.show` turns the reader that started it: `page`, `window`, `vars`, `say`, `back`, `close`, `remember` with `seconds`. An automation can use the same service with `reader`.

## Hints

- A macro gives text, not a value. To get a value write `{% macro macro_x(a, returns) %}{% do returns(a + 1) %}{% endmacro %}{% set x = macro_x | as_function %}` and then `x(1)`.
- To change a variable inside a loop use `{% set ns = namespace(n=0) %}` and `{% set ns.n = ns.n + 1 %}`.
- `items`, `keys` and `values` of a dict from outside: write `data['items']`.
- An unknown name is an error, with the line. A state that is missing gives `unknown`; think of `unavailable` too.
- At most 3000 shapes on a page and 2 seconds for drawing. A page is drawn again when an entity it read changes, and every minute.
- A text that begins with `{{` stands in quotes or under `|`.

- Notes: `#` between the lines of the YAML and `{# … #}` in code stay as long as the dashboard is only changed as code. When cards are moved by hand, or the dashboard is saved to a file, the YAML is written anew: then only the notes in code stay.
- `yes`, `no`, `on`, `off` and times such as `22:30` are words, not values. Write `true` and `false`.

## Icons

For pages, cards and `icon()`:

ICONS

Only for `icon()` and `button()`:

MORE
