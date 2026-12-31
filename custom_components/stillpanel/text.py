"""A dashboard as a YAML text, for people, for an AI and for a file; and back."""

from __future__ import annotations

import re
from typing import Any

import yaml

from .icons import CHOICE
from .model import KINDS, TIMES, LayoutError, code_of

LONGEST = 2_000_000
MOST = 200_000
"""Letters of a text, and values in it."""
_GO = re.compile(r"""\b(?:go|swap)\(\s*['"]([A-Za-z0-9_-]{1,24})['"]""")

_OPEN = re.compile(r"""\bopen\(\s*['"]([A-Za-z0-9_-]{1,24})['"]""")


class _Out(yaml.SafeDumper):
    """Writes long texts as they are, line under line."""

    def increase_indent(self, flow: bool = False, indentless: bool = False) -> None:
        """Let lists stand under their name with an indent."""
        super().increase_indent(flow, False)


def _written(dumper: yaml.SafeDumper, value: str) -> yaml.Node:
    return dumper.represent_scalar("tag:yaml.org,2002:str", value, style="|" if "\n" in value else None)


class _Row(list[Any]):
    """A list that stays on one line."""


_Out.add_representer(str, _written)
_Out.add_representer(_Row, lambda dumper, value: dumper.represent_sequence("tag:yaml.org,2002:seq", value, flow_style=True))


class _In(yaml.SafeLoader):
    """Reads YAML in which only true and false are true and false: “on” and “off” are words here, and so are 22:30 and 007."""


_In.yaml_implicit_resolvers = {first: [(tag, pattern) for tag, pattern in rules if tag.rsplit(":", 1)[1] not in ("bool", "timestamp", "int", "float")] for first, rules in yaml.SafeLoader.yaml_implicit_resolvers.items()}
_In.add_implicit_resolver("tag:yaml.org,2002:bool", re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"), list("tTfF"))
_In.add_implicit_resolver("tag:yaml.org,2002:int", re.compile(r"^[-+]?(?:0|[1-9][0-9]*)$"), list("-+0123456789"))
_In.add_implicit_resolver("tag:yaml.org,2002:float", re.compile(r"^[-+]?(?:[0-9]+\.[0-9]*|\.[0-9]+)(?:[eE][-+]?[0-9]+)?$"), list("-+.0123456789"))


def _mapping(loader: _In, node: yaml.MappingNode) -> dict[Any, Any]:
    seen: dict[Any, int] = {}
    for key, _ in node.value:
        name = loader.construct_object(key, deep=True)
        if isinstance(name, (list, dict)):
            raise LayoutError(f"Line {key.start_mark.line + 1}: this cannot be a name.")
        if name in seen:
            raise LayoutError(f"Line {key.start_mark.line + 1}: “{name}” is there twice, first in line {seen[name]}.")
        seen[name] = key.start_mark.line + 1
    return dict(yaml.SafeLoader.construct_mapping(loader, node, deep=True))


_In.add_constructor("tag:yaml.org,2002:map", _mapping)


def _codes(layout: dict[str, Any], tab: dict[str, Any]) -> list[str]:
    """Return every code that draws on a page."""
    return [tab.get("code", ""), *(str(code_of(card, layout)) for card in tab["cards"])]


def windows(layout: dict[str, Any], tab: dict[str, Any]) -> set[str]:
    """Return the ids of the windows that a page opens."""
    return {one for text in _codes(layout, tab) for one in _OPEN.findall(text)}


def links(layout: dict[str, Any], tab: dict[str, Any]) -> set[str]:
    """Return the ids of the pages that a page opens."""
    out = {card["options"]["goto"] for card in tab["cards"] if card["options"].get("goto")}
    for text in _codes(layout, tab):
        out |= set(_GO.findall(text))
    for card in tab["cards"]:
        fields = layout.get("code", {}).get("widgets", {}).get(card["options"].get("widget"), {}).get("fields") or {}
        out |= {str(value) for name, value in card["options"].get("with", {}).items() if isinstance(fields.get(name), dict) and fields[name].get("type") == "page" and value}
    return out - {tab["id"]}


def owners(layout: dict[str, Any]) -> dict[str, str]:
    """Return for every page that is not in the tab bar the tab it belongs to: the one it says, or the nearest one that leads to it."""
    tabs = {tab["id"]: tab for tab in layout["tabs"]}
    out = {tab["id"]: tab["under"] for tab in layout["tabs"] if tab.get("under")}
    front = [(tab["id"], tab["id"]) for tab in layout["tabs"] if not tab.get("hidden") and not tab.get("window")]
    seen = {one for one, _ in front}
    while front:
        following = []
        for page, tab in front:
            for goal in [one for one in tabs if one in links(layout, tabs[page]) | windows(layout, tabs[page])]:
                if goal not in seen:
                    seen.add(goal)
                    if not tabs[goal].get("window"):
                        out.setdefault(goal, tab)
                    following.append((goal, tab))
        front = following
    return out


def _page_out(tab: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"id": tab["id"], "name": tab["name"], "icon": tab["icon"]}
    if tab.get("full"):
        out["full"] = True
    if tab.get("vars"):
        out["vars"] = tab["vars"]
    if "code" in tab:
        out["code"] = tab["code"] + "\n"
    if tab["cards"] or "code" not in tab:
        out["cards"] = [_card_out(card) for card in tab["cards"]]
    return out


def _card_out(card: dict[str, Any]) -> dict[str, Any]:
    widget = card["options"].get("widget")
    out: dict[str, Any] = {**({"widget": widget} if widget else {"kind": card["kind"]}), "at": _Row([card[key] for key in "xywh"])}
    if card["entities"]:
        out["entities"] = card["entities"]
    options = dict(card["options"])
    code = options.pop("code", None)
    if "exact" in options:
        options["exact"] = _Row(options["exact"])
    out |= options
    if code is not None:
        out["code"] = code + "\n"
    return out


def write(layout: dict[str, Any], name: str = "", more: dict[str, Any] | None = None) -> str:
    """Return a layout as YAML. more: what a file has beside it."""
    code, owner = layout.get("code", {}), owners(layout)
    out: dict[str, Any] = {"stillpanel": 1, **({"name": name} if name else {}), **{key: layout[key] for key in ("bar", "labels", "position", "clock", "week") if key in layout}}
    if "screen" in code:
        out["screen"] = _Row(code["screen"])
    for key in ("vars", "icons", "programs"):
        if code.get(key):
            out[key] = code[key]
    if code.get("shared"):
        out["shared"] = code["shared"] + "\n"
    if code.get("menu"):
        out["menu"] = code["menu"] + "\n"
    if code.get("widgets"):
        out["widgets"] = {key: {**one, "size": _Row(one["size"]), "least": _Row(one["least"]), "code": one["code"] + "\n"} for key, one in code["widgets"].items()}
    pages = {tab["id"]: _page_out(tab) for tab in layout["tabs"]}
    out["tabs"], loose, windows = [], [], []
    for tab in layout["tabs"]:
        one = pages[tab["id"]]
        if tab.get("window"):
            windows.append({key: value for key, value in one.items() if key not in ("full", "icon")})
        elif not tab.get("hidden"):
            out["tabs"].append(one)
        elif tab["id"] in owner:
            pages[owner[tab["id"]]].setdefault("pages", []).append(one)
        else:
            loose.append(one)
    if loose:
        out["pages"] = loose
    if windows:
        out["windows"] = windows
    text = yaml.dump({**out, **(more or {})}, Dumper=_Out, sort_keys=False, allow_unicode=True, width=200)
    return re.sub(r"\n(tabs|pages|windows|shared|programs|icons|vars|menu|widgets):", r"\n\n\1:", text)


TOP = ("stillpanel", "name", "bar", "labels", "position", "clock", "week", "screen", "vars", "icons", "programs", "shared", "menu", "widgets", "tabs", "pages", "windows", "squares", "names", "rooms")
PAGE = ("id", "name", "icon", "full", "vars", "code", "cards", "pages")
CARD = ("id", "kind", "widget", "with", "exact", "at", "entities", "look", "name", "title", "text", "area", "icon", "box", "ask", "goto", "run_off", "run_dim", "run_bright", "code", "size", "align", "tap")


def _known(raw: dict[str, Any], names: tuple[str, ...], where: str) -> None:
    """Refuse what is not known, so that a slip of the pen is not lost in silence."""
    for key in raw:
        if key not in names:
            raise LayoutError(f"{where}: “{str(key)[:40]}” is not known here. Known are {', '.join(names)}.")


CHOICES = {"bar": ("bottom", "top"), "labels": ("both", "name", "icon"), "position": ("up", "side"), **TIMES, "size": ("s", "m", "l"), "align": ("left", "centre"), "tap": ("switch", "open", "none")}


def _right(raw: dict[str, Any], where: str) -> None:
    """Refuse values that would be left out in silence."""
    for key in ("full", "box", "ask"):
        if key in raw and not isinstance(raw[key], bool):
            raise LayoutError(f"{where}: “{key}” is true or false, not {str(raw[key])[:30]}.")
    for key, allowed in CHOICES.items():
        if key in raw and str(raw[key]) not in allowed:
            raise LayoutError(f"{where}: “{key}” is one of {', '.join(allowed)}, not {str(raw[key])[:30]}.")


def parse(text: str) -> dict[str, Any]:
    """Return a YAML or JSON text as data. Raises LayoutError with the line."""
    if len(text) > LONGEST:
        raise LayoutError("This text is too long for a dashboard.")
    try:
        raw = yaml.load(text.replace("\t", "  "), Loader=_In)  # noqa: S506 - a safe loader with fewer words for true and false
    except yaml.MarkedYAMLError as err:
        mark = err.problem_mark or err.context_mark
        raise LayoutError(f"Line {mark.line + 1 if mark else '?'}: {err.problem or err.context or 'this is no YAML'}.") from err
    except (yaml.YAMLError, RecursionError, ValueError) as err:
        raise LayoutError(f"This is no YAML: {str(err)[:200]}") from err
    if not isinstance(raw, dict):
        raise LayoutError("This is no dashboard: it needs at least “tabs:”.")
    if isinstance(raw.get("stillpanel", 1), int) and raw.get("stillpanel", 1) > 1:
        raise LayoutError("This was made by a newer Stillpanel. Update this one first.")
    left, stack = MOST, [raw]
    while stack:  # names for repeated parts (&a, *a) can make a small text endless
        one = stack.pop()
        left -= 1
        if left < 0:
            raise LayoutError("This text says too much for a dashboard.")
        stack.extend(one.values() if isinstance(one, dict) else one if isinstance(one, list) else ())
    return raw


def read(text: str, loose: bool = False) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return the layout of a YAML text, not yet checked by clean_layout(), and what else the text says: name, squares, names, rooms.

    loose: a file may come from another version, so what is not known does not stop it. The editor leaves it out and says so.
    """

    def known(raw: dict[str, Any], names: tuple[str, ...], where: str) -> None:
        if not loose:
            _known(raw, names, where)
            _right(raw, where)

    def rows(raw: dict[str, Any], key: str, where: str) -> list[Any]:
        if not isinstance(raw.get(key) or [], list):
            raise LayoutError(f"{where}: “{key}:” is a list, each part of it begins with a dash.")
        return raw.get(key) or []

    raw = parse(text)
    more = {key: raw[key] for key in ("name", "squares", "names", "rooms") if key in raw}
    if isinstance(raw.get("layout"), dict):  # a file as Stillpanel wrote it before there was code
        return raw["layout"], more
    known(raw, TOP, "At the top")
    if not isinstance(raw.get("tabs"), list) or not raw["tabs"]:
        raise LayoutError("This is no dashboard of Stillpanel: it needs “tabs:” with at least one tab.")
    layout: dict[str, Any] = {key: raw[key] for key in ("bar", "labels", "position", "clock", "week") if key in raw}
    if "clock" in layout:
        layout["clock"] = str(layout["clock"])  # 24 without quotes is a number
    layout["code"] = {key: raw[key] for key in ("screen", "vars", "icons", "programs", "shared", "menu", "widgets") if raw.get(key) is not None}
    pages: list[dict[str, Any]] = []
    used, number = _ids(raw), 0

    def page(one: Any, where: str, **extra: Any) -> None:
        nonlocal number
        if not isinstance(one, dict):
            raise LayoutError(f"{where} must have an id, a name and cards or code.")
        label = f"“{one.get('name') or one.get('id') or where}”"
        known(one, PAGE, label)
        if one.get("id") in (None, ""):
            raise LayoutError(f"{label} needs an id.")
        if one.get("icon") and str(one["icon"]) not in CHOICE and not loose:
            raise LayoutError(f"{label}: there is no icon “{str(one['icon'])[:30]}”. Known are {', '.join(CHOICE)}.")
        cards = []
        for card in rows(one, "cards", label):
            if not isinstance(card, dict):
                raise LayoutError(f"{label}: a card must have a kind and a place.")
            known(card, CARD, f"{label}, a card")
            if card.get("widget"):
                own = (raw.get("widgets") or {}).get(card["widget"]) if isinstance(raw.get("widgets") or {}, dict) and isinstance(card["widget"], str) else None
                if not isinstance(own, dict) and not loose:
                    raise LayoutError(f"{label}: there is no widget “{str(card['widget'])[:24]}” under “widgets:”.")
                fields = (own or {}).get("fields") or {}
                for key in card.get("with") or {}:
                    choices = (fields.get(key) or {}).get("options") if isinstance(fields.get(key), dict) and fields[key].get("type") == "choice" else None
                    if isinstance(choices, dict) and not loose and str(card["with"][key]) not in map(str, choices):
                        raise LayoutError(f"{label}: “{key}: {str(card['with'][key])[:40]}” is not known here. Known are {', '.join(map(str, choices))}.")
                    if key not in fields and not loose:
                        raise LayoutError(f"{label}: the widget “{card['widget']}” does not ask for “{str(key)[:40]}”. It asks for {', '.join(map(str, fields)) or 'nothing'}.")
                card = {**card, "kind": "code"}
            if str(card.get("kind")) not in KINDS and not loose:
                raise LayoutError(f"{label}: there is no card “{str(card.get('kind'))[:30]}”. Known are {', '.join(kind for kind in KINDS if kind != 'slot')}.")
            if not loose and card.get("look") is not None and str(card["look"]) not in KINDS[card["kind"]].looks:
                raise LayoutError(f"{label}: the card “{card['kind']}” has no look “{str(card['look'])[:30]}”. Known are {', '.join(KINDS[card['kind']].looks) or 'none'}.")
            place = card.get("at")
            if not isinstance(place, list) or len(place) != 4:
                raise LayoutError(f"{label}: the card “{card.get('kind')}” needs its place, at: [x, y, width, height] in squares.")
            number += 1
            while f"c{number}" in used:
                number += 1
            entities = card.get("entities") or []
            cards.append({"id": str(card.get("id") or f"c{number}"), "kind": card.get("kind"), **dict(zip("xywh", place, strict=True)), "entities": [entities] if isinstance(entities, str) else entities, "options": {key: str(value) if key == "goto" and value is not None else value for key, value in card.items() if key not in ("id", "kind", "at", "entities")}})
        made = {"id": str(one["id"]), "name": str(one.get("name") or one["id"]), "icon": one.get("icon") or "home", "cards": cards, **{key: one[key] for key in ("full", "vars", "code") if one.get(key) is not None}, **extra}
        pages.append(made)
        for below in rows(one, "pages", label):
            page(below, f"A page of {label}", hidden=True, under=extra.get("under") or made["id"])

    for one in raw["tabs"]:
        page(one, "A tab")
    for one in rows(raw, "pages", "At the top"):
        page(one, "A page", hidden=True)
    for one in rows(raw, "windows", "At the top"):
        page(one, "A window", window=True)
    if all(isinstance(one.get("code", ""), str) for one in pages) and all(isinstance(card["options"].get("code", ""), str) for one in pages for card in one["cards"]):
        found = owners({"code": layout["code"] if isinstance(layout["code"].get("widgets") or {}, dict) else {}, "tabs": [{key: value for key, value in one.items() if key != "under"} for one in pages]})
        for one in pages:
            if one.get("under") == found.get(one["id"]):
                one.pop("under", None)  # it follows the links by itself, also when they are changed later
    return {**layout, "tabs": sorted(pages, key=lambda one: 2 if one.get("window") else 1 if one.get("hidden") else 0)}, more


def lines(text: str) -> dict[str, Any]:
    """Return where the pages of a text stand: {id: {name, from, to, code}}, counted from 1; line n of a code is line code + n of the text."""
    try:
        root = yaml.compose(text.replace("\t", "  "), Loader=_In)  # noqa: S506 - only read, nothing is made of it
    except (yaml.YAMLError, RecursionError, ValueError):
        return {}
    out: dict[str, Any] = {}

    def of(node: Any) -> dict[str, yaml.Node]:
        return {key.value: value for key, value in node.value if isinstance(key, yaml.ScalarNode)} if isinstance(node, yaml.MappingNode) else {}

    def code(node: Any) -> int | None:
        if not isinstance(node, yaml.ScalarNode) or node.style != "|":
            return None
        return node.start_mark.line + 1 + len(node.value) - len(node.value.lstrip("\n"))

    def page(node: Any) -> None:
        found = of(node)
        if isinstance(one := found.get("id"), yaml.ScalarNode):
            name = found.get("name")
            end = node.end_mark.line + (1 if node.end_mark.column else 0)
            out[one.value] = {"name": name.value if isinstance(name, yaml.ScalarNode) else one.value, "from": node.start_mark.line + 1, "to": max(end, node.start_mark.line + 1), "code": code(found.get("code"))}
        if isinstance(below := found.get("pages"), yaml.SequenceNode):
            for one in below.value:
                page(one)

    top = of(root)
    for key in ("tabs", "pages", "windows"):
        if isinstance(top.get(key), yaml.SequenceNode):
            for one in top[key].value:
                page(one)
    if isinstance(own := top.get("widgets"), yaml.MappingNode):
        for key, one in own.value:
            name = of(one).get("name")
            out[f"widget:{key.value}"] = {"name": name.value if isinstance(name, yaml.ScalarNode) else key.value, "from": key.start_mark.line + 1, "to": one.end_mark.line, "code": code(of(one).get("code"))}
    if (found := code(top.get("menu"))) is not None:
        out["menu:"] = {"name": "", "from": top["menu"].start_mark.line + 1, "to": top["menu"].end_mark.line, "code": found}
    if (found := code(top.get("shared"))) is not None:
        out[""] = {"name": "", "from": top["shared"].start_mark.line + 1, "to": top["shared"].end_mark.line, "code": found}
    return out


def _ids(raw: Any) -> set[str]:
    """Return every id in a text, so that a card without one gets a free one."""
    if isinstance(raw, dict):
        return {str(raw["id"])} | {one for value in raw.values() for one in _ids(value)} if "id" in raw else {one for value in raw.values() for one in _ids(value)}
    return {one for value in raw for one in _ids(value)} if isinstance(raw, list) else set()
