#!/usr/bin/env python3
"""Check a Discord payload against the documented limits before you send it.

  check_payload.py message payload.json     body of a message, reply or edit
  check_payload.py modal modal.json         a modal
  check_payload.py commands commands.json   one slash command or the whole list you register
  check_payload.py response body.json       a full interaction response: {"type": 4, "data": {...}}
  some-command | check_payload.py message - --json

Dump the payload with JSON.stringify(builder.toJSON()) in discord.js, or
json.dumps(command.to_dict(tree)) and view.to_components() in discord.py.

The numbers come from limits.json, generated from the official Discord docs.
Exit code 0: fine, 1: Discord would reject it, 2: could not read the input.
Standard library only.
"""
import argparse
import json
import os
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "limits.json"), encoding="utf-8") as _fh:
    _DATA = json.load(_fh)
LIMITS = _DATA["limits"]
CHILDREN = _DATA["children"]
TYPES = {int(k): v["name"] for k, v in _DATA["component_types"].items()}

ROW, BUTTON, STRING_SELECT, TEXT_INPUT, SECTION, TEXT, THUMBNAIL, GALLERY, FILE, SEPARATOR = 1, 2, 3, 4, 9, 10, 11, 12, 13, 14
CONTAINER, LABEL, UPLOAD, RADIO, CHECKS, CHECK, COLLAPSIBLE, OVERFLOW, MENU_ITEM, COLOR = 17, 18, 19, 21, 22, 23, 24, 25, 26, 28
SELECTS = (3, 5, 6, 7, 8)
V2_FLAG, EPHEMERAL = 1 << 15, 1 << 6
V2_ONLY = {SECTION, TEXT, THUMBNAIL, GALLERY, FILE, SEPARATOR, CONTAINER, COLLAPSIBLE, OVERFLOW, MENU_ITEM}
TOP_V2 = {ROW, SECTION, TEXT, GALLERY, FILE, SEPARATOR, CONTAINER, COLLAPSIBLE}
TOP_MODAL = {LABEL, TEXT, ROW}
CAMEL = {"customId": "custom_id", "minValues": "min_values", "maxValues": "max_values", "iconURL": "icon_url",
         "accentColor": "accent_color", "allowedMentions": "allowed_mentions", "skuId": "sku_id"}


class Problem:
    """One thing Discord would reject (level error) or that is probably a mistake (level warning)."""

    def __init__(self, path, code, message, fix="", level="error"):
        self.path, self.code, self.message, self.fix, self.level = tuple(path), code, message, fix, level

    def as_dict(self):
        return {"level": self.level, "path": dotted(self.path), "code": self.code, "message": self.message, "fix": self.fix}


def dotted(path):
    out = ""
    for part in path:
        out += f"[{part}]" if isinstance(part, int) else (f".{part}" if out else str(part))
    return out or "(top)"


def label_of(kind):
    return TYPES.get(kind, f"type {kind}")


class Checker:
    def __init__(self):
        self.problems = []
        self.custom_ids = {}
        self.ids = {}
        self.total = 0
        self.text = 0

    # small helpers -----------------------------------------------------------
    def bad(self, path, code, message, fix="", level="error"):
        self.problems.append(Problem(path, code, message, fix, level))

    def required(self, obj, key, path):
        if obj.get(key) in (None, "", []):
            self.bad(path + [key], "BASE_TYPE_REQUIRED", "This field is required")
            return False
        return True

    def length(self, value, limit, path, low=0, fix="", strip=False):
        """Check a string. Returns its length, 0 when it is missing."""
        if value is None:
            return 0
        if not isinstance(value, str):
            self.bad(path, "STRING_TYPE_CONVERT", f"Must be a string, got {type(value).__name__}")
            return 0
        size = len(value.strip() if strip else value)
        top = LIMITS[limit]
        if size > top:
            self.bad(path, "BASE_TYPE_MAX_LENGTH", f"Must be {top} or fewer in length, has {size}", fix)
        elif size < low:
            self.bad(path, "BASE_TYPE_BAD_LENGTH", f"Must be between {low} and {top} in length, has {size}", fix)
        return size

    def count(self, value, low, high, path, what):
        if not isinstance(value, list):
            self.bad(path, "LIST_TYPE_CONVERT", f"Must be a list of {what}")
            return []
        if not low <= len(value) <= high:
            self.bad(path, "BASE_TYPE_BAD_LENGTH", f"Must have {low} to {high} {what}, has {len(value)}")
        return value

    def url(self, value, path, schemes=("http://", "https://")):
        if isinstance(value, str) and not value.startswith(schemes):
            self.bad(path, "URL_TYPE_INVALID_SCHEME", f"Scheme must be one of {', '.join(s.split(':')[0] for s in schemes)}")

    def camel(self, obj, path):
        for wrong, right in CAMEL.items():
            if wrong in obj:
                self.bad(path + [wrong], "CAMEL_CASE", f"The API field is called {right}",
                         "In discord.js pass builders, or dump the payload with .toJSON() first")

    def custom_id(self, obj, path):
        if not self.required(obj, "custom_id", path):
            return
        value = obj["custom_id"]
        self.length(value, "component.custom_id", path + ["custom_id"], 1,
                    "Keep long state in your database and put only its id in the custom_id")
        if value in self.custom_ids:
            self.bad(path + ["custom_id"], "COMPONENT_CUSTOM_ID_DUPLICATED",
                     f"Component custom id cannot be duplicated, '{value}' is also at {self.custom_ids[value]}")
        else:
            self.custom_ids[value] = dotted(path)

    def flag(self, payload):
        flags = payload.get("flags") or 0
        if isinstance(flags, list):
            self.bad(["flags"], "NUMBER_TYPE_COERCE", "flags must be a number", "Add the bits: EPHEMERAL 64, IS_COMPONENTS_V2 32768")
            return sum({"Ephemeral": EPHEMERAL, "IsComponentsV2": V2_FLAG}.get(f, 0) for f in flags)
        return flags if isinstance(flags, int) else 0

    # messages ----------------------------------------------------------------
    def message(self, msg, path=(), empty_ok=False):
        path = list(path)
        self.camel(msg, path)
        flags = self.flag(msg)
        v2 = bool(flags & V2_FLAG)
        comps = msg.get("components") or []
        if v2:
            for key in ("content", "embeds", "sticker_ids", "poll"):
                if msg.get(key):
                    self.bad(path + [key], "MESSAGE_CANNOT_USE_LEGACY_FIELDS_WITH_COMPONENTS_V2",
                             f"'{key}' does not work together with the IS_COMPONENTS_V2 flag",
                             "Move the text into a Text Display (type 10), put images in a Media Gallery")
        if not empty_ok and not any(msg.get(k) for k in ("content", "embeds", "components", "sticker_ids", "poll", "attachments",
                                                        "files", "message_reference", "shared_client_theme")):
            self.bad(path, "50006", "Cannot send an empty message", "Give it content, an embed, components or a file")
        self.length(msg.get("content"), "message.content", path + ["content"], fix="Split the text, use an embed description "
                    f"(up to {LIMITS['embed.description']}) or attach a .txt file")
        self.embeds(msg.get("embeds"), path + ["embeds"])
        if len(msg.get("sticker_ids") or []) > LIMITS["message.stickers"]:
            self.bad(path + ["sticker_ids"], "BASE_TYPE_BAD_LENGTH", f"At most {LIMITS['message.stickers']} stickers")
        if len(msg.get("attachments") or []) > LIMITS["message.attachments"]:
            self.bad(path + ["attachments"], "30015", f"At most {LIMITS['message.attachments']} attachments in a message")
        self.mentions(msg.get("allowed_mentions"), path + ["allowed_mentions"])
        if msg.get("poll"):
            self.poll(msg["poll"], path + ["poll"])
        if comps:
            self.top_components(comps, path + ["components"], v2)
        return self.problems

    def embeds(self, embeds, path):
        if not embeds:
            return
        if not isinstance(embeds, list):
            self.bad(path, "LIST_TYPE_CONVERT", "Must be a list, also for a single embed")
            return
        if len(embeds) > LIMITS["message.embeds"]:
            self.bad(path, "BASE_TYPE_BAD_LENGTH", f"At most {LIMITS['message.embeds']} embeds in a message, has {len(embeds)}")
        total = 0
        for i, embed in enumerate(embeds):
            here = path + [i]
            if not isinstance(embed, dict):
                self.bad(here, "DICT_TYPE_CONVERT", "Must be an object")
                continue
            self.camel(embed, here)
            total += self.length(embed.get("title"), "embed.title", here + ["title"], strip=True)
            total += self.length(embed.get("description"), "embed.description", here + ["description"], strip=True)
            for part, key in (("footer", "text"), ("author", "name")):
                if embed.get(part):
                    self.camel(embed[part], here + [part])
                    total += self.length(embed[part].get(key), f"embed.{part}", here + [part, key], strip=True)
            fields = embed.get("fields") or []
            if len(fields) > LIMITS["embed.fields"]:
                self.bad(here + ["fields"], "BASE_TYPE_BAD_LENGTH", f"At most {LIMITS['embed.fields']} fields, has {len(fields)}",
                         "Use more embeds, or pages with buttons")
            for j, field in enumerate(fields):
                for key in ("name", "value"):
                    if self.required(field, key, here + ["fields", j]):
                        total += self.length(field[key], f"embed.field_{key}", here + ["fields", j, key], strip=True)
            color = embed.get("color")
            if color is not None and not (isinstance(color, int) and 0 <= color <= 0xFFFFFF):
                self.bad(here + ["color"], "NUMBER_TYPE_MAX", "Must be a number from 0 to 16777215 (0xFFFFFF)")
            self.url(embed.get("url"), here + ["url"])
            for part in ("image", "thumbnail"):
                if embed.get(part):
                    self.url(embed[part].get("url"), here + [part, "url"], ("http://", "https://", "attachment://"))
            if not any(embed.get(k) for k in ("title", "description", "fields", "image", "thumbnail", "author", "footer")):
                self.bad(here, "50035", "The embed is empty, Discord needs at least a title, a description or an image")
        if total > LIMITS["message.embed_total"]:
            self.bad(path, "MAX_EMBED_SIZE_EXCEEDED",
                     f"Embed size exceeds maximum size of {LIMITS['message.embed_total']}: all embeds together have {total} characters")

    def mentions(self, allowed, path):
        if not isinstance(allowed, dict):
            return
        parse = allowed.get("parse") or []
        for kind in ("users", "roles"):
            ids = allowed.get(kind) or []
            if ids and kind in parse:
                self.bad(path, "MESSAGE_ALLOWED_MENTIONS_PARSE_EXCLUSIVE", f"parse with '{kind}' and a list of {kind} exclude each other",
                         f"Remove '{kind}' from parse to ping only the listed ids")
            if len(ids) > LIMITS[f"message.mention_{kind}"]:
                self.bad(path + [kind], "BASE_TYPE_BAD_LENGTH", f"At most {LIMITS[f'message.mention_{kind}']} ids")

    def poll(self, poll, path):
        question = (poll.get("question") or {}).get("text")
        if not question:
            self.bad(path + ["question", "text"], "BASE_TYPE_REQUIRED", "This field is required")
        self.length(question, "poll.question", path + ["question", "text"])
        for i, answer in enumerate(self.count(poll.get("answers"), 1, LIMITS["poll.answers"], path + ["answers"], "answers")):
            self.length((answer.get("poll_media") or {}).get("text"), "poll.answer", path + ["answers", i, "poll_media", "text"])
        if (poll.get("duration") or 0) > LIMITS["poll.days"] * 24:
            self.bad(path + ["duration"], "NUMBER_TYPE_MAX", f"Hours, at most {LIMITS['poll.days'] * 24} ({LIMITS['poll.days']} days)")

    # components --------------------------------------------------------------
    def top_components(self, comps, path, v2):
        if not isinstance(comps, list):
            self.bad(path, "LIST_TYPE_CONVERT", "Must be a list of components")
            return
        if not v2 and len(comps) > LIMITS["message.legacy_rows"]:
            self.bad(path, "BASE_TYPE_BAD_LENGTH", f"At most {LIMITS['message.legacy_rows']} action rows without the "
                     f"IS_COMPONENTS_V2 flag, has {len(comps)}")
        for i, comp in enumerate(comps):
            kind = comp.get("type") if isinstance(comp, dict) else None
            if not v2 and kind in V2_ONLY:
                self.bad(path + [i, "type"], "UNION_TYPE_CHOICES", f"{label_of(kind)} needs the IS_COMPONENTS_V2 flag",
                         "Set flags to 32768 (discord.js: MessageFlags.IsComponentsV2, discord.py: use discord.ui.LayoutView)")
            self.component(comp, path + [i], TOP_V2 if v2 else {ROW} | V2_ONLY, "at the top of a message")
        if v2 and self.total > LIMITS["message.v2_components"]:
            self.bad(path, "COMPONENT_MAX_TOTAL_COMPONENTS_EXCEEDED",
                     f"At most {LIMITS['message.v2_components']} components in a message counting nested ones, has {self.total}")
        if self.text > LIMITS["message.v2_text"]:
            self.bad(path, "COMPONENT_DISPLAYABLE_TEXT_SIZE_EXCEEDED",
                     f"All Text Displays together may have {LIMITS['message.v2_text']} characters, have {self.text}")

    def component(self, comp, path, allowed, where, modal=False):
        if not isinstance(comp, dict) or not isinstance(comp.get("type"), int):
            self.bad(path + ["type"], "BASE_TYPE_REQUIRED", "Every component needs a number in 'type'")
            return
        kind = comp["type"]
        self.total += 1
        self.camel(comp, path)
        if kind not in TYPES:
            self.bad(path + ["type"], "UNION_TYPE_CHOICES", f"{kind} is not a documented component type")
            return
        if kind not in allowed:
            hint = {BUTTON: "Put buttons in an Action Row (type 1)", TEXT_INPUT: "Text inputs only work in a modal, inside a Label (type 18)",
                    THUMBNAIL: "A Thumbnail only works as the accessory of a Section",
                    ROW: "In a modal use a Label (type 18) instead of an Action Row" if modal else ""}.get(kind, "")
            if kind in SELECTS:
                hint = "Put it in a Label (type 18)" if modal else "Put it in an Action Row (type 1)"
            self.bad(path + ["type"], "UNION_TYPE_CHOICES", f"{label_of(kind)} is not allowed {where}", hint)
        number = comp.get("id")
        if number:
            if number in self.ids:
                self.bad(path + ["id"], "COMPONENT_ID_DUPLICATED", f"id {number} is also used at {self.ids[number]}")
            self.ids[number] = dotted(path)
        if modal and comp.get("disabled"):
            self.bad(path + ["disabled"], "50035", "Modals cannot have disabled components")
        handler = {ROW: self.row, BUTTON: self.button, SECTION: self.section, TEXT: self.text_display, THUMBNAIL: self.media,
                   GALLERY: self.gallery, FILE: self.file, CONTAINER: self.container, LABEL: self.label, TEXT_INPUT: self.text_input,
                   COLLAPSIBLE: self.collapsible, OVERFLOW: self.overflow, UPLOAD: self.upload, RADIO: self.choices,
                   CHECKS: self.choices, SEPARATOR: self.separator}.get(kind)
        if kind in SELECTS:
            self.select(comp, path, modal)
        elif handler:
            handler(comp, path, modal)
        elif kind in (CHECK, COLOR):
            self.custom_id(comp, path)

    def nested(self, comps, path, key, modal):
        for i, child in enumerate(comps):
            self.component(child, path + [i], set(CHILDREN[key]), f"inside {'an' if key == 'row' else 'a'} "
                           f"{'Action Row' if key == 'row' else key.capitalize()}", modal)

    def row(self, comp, path, modal):
        kids = self.count(comp.get("components"), 1, LIMITS["row.buttons"], path + ["components"], "components")
        kinds = [k.get("type") for k in kids if isinstance(k, dict)]
        selects = [k for k in kinds if k in SELECTS]
        if selects and len(kinds) > 1:
            self.bad(path + ["components"], "COMPONENT_LAYOUT_WIDTH_EXCEEDED", "A select menu needs its own action row")
        if modal:
            for i, child in enumerate(kids):
                self.component(child, path + ["components", i], {TEXT_INPUT}, "inside an Action Row in a modal", modal)
        else:
            self.nested(kids, path + ["components"], "row", modal)

    def button(self, comp, path, modal=False):
        style = comp.get("style")
        if style not in range(1, 7):
            self.bad(path + ["style"], "BASE_TYPE_CHOICES", "style must be 1 to 6 (primary, secondary, success, danger, link, premium)")
            return
        self.length(comp.get("label"), "button.label", path + ["label"])
        if style == 5:
            if self.required(comp, "url", path):
                self.length(comp["url"], "button.url", path + ["url"])
                self.url(comp["url"], path + ["url"], ("http://", "https://", "discord://"))
            if comp.get("custom_id"):
                self.bad(path + ["custom_id"], "BUTTON_COMPONENT_CUSTOM_ID_URL_MUTUALLY_EXCLUSIVE", "A link button cannot have a custom_id")
        elif style == 6:
            self.required(comp, "sku_id", path)
            for key in ("custom_id", "label", "url", "emoji"):
                if comp.get(key):
                    self.bad(path + [key], "50035", f"A premium button cannot have '{key}'")
        else:
            self.custom_id(comp, path)
            if comp.get("url"):
                self.bad(path + ["url"], "BUTTON_COMPONENT_CUSTOM_ID_URL_MUTUALLY_EXCLUSIVE", "Only link buttons (style 5) can have a url")
        if style != 6 and not comp.get("label") and not comp.get("emoji"):
            self.bad(path, "BUTTON_COMPONENT_INVALID_LABEL_OR_EMOJI", "A button needs a label or an emoji")

    def options(self, comp, path, low, high):
        opts = self.count(comp.get("options"), low, high, path + ["options"], "options")
        seen, defaults = set(), 0
        for i, opt in enumerate(opts):
            here = path + ["options", i]
            for key in ("label", "value"):
                if self.required(opt, key, here):
                    self.length(opt[key], f"option.{key}", here + [key], 1)
            self.length(opt.get("description"), "option.description", here + ["description"])
            if opt.get("value") in seen:
                self.bad(here + ["value"], "SELECT_COMPONENT_OPTION_VALUE_DUPLICATED", f"The value '{opt.get('value')}' is already used")
            seen.add(opt.get("value"))
            defaults += bool(opt.get("default"))
        return opts, defaults

    def min_max(self, comp, path, top, modal, available=None, default_max=1):
        low, high = comp.get("min_values", 1), comp.get("max_values", default_max)
        if not (isinstance(low, int) and isinstance(high, int)):
            self.bad(path + ["min_values"], "NUMBER_TYPE_COERCE", "min_values and max_values must be numbers")
            return
        if not 0 <= low <= top or not 1 <= high <= top:
            self.bad(path + ["max_values"], "NUMBER_TYPE_MAX", f"min_values is 0 to {top}, max_values is 1 to {top}")
        elif low > high:
            self.bad(path + ["min_values"], "50035", f"min_values ({low}) is larger than max_values ({high})")
        elif available is not None and high > available:
            self.bad(path + ["max_values"], "50035", f"max_values ({high}) is larger than the number of options ({available})")
        if modal and low == 0 and comp.get("required", True):
            self.bad(path + ["min_values"], "50035", "min_values 0 in a modal needs \"required\": false")

    def select(self, comp, path, modal=False):
        self.custom_id(comp, path)
        self.length(comp.get("placeholder"), "select.placeholder", path + ["placeholder"])
        available = None
        if comp["type"] == STRING_SELECT:
            opts, defaults = self.options(comp, path, 1, LIMITS["select.options"])
            available = len(opts)
            if defaults > (comp.get("max_values") or 1):
                self.bad(path + ["options"], "50035", f"{defaults} options are marked default but max_values is {comp.get('max_values') or 1}")
        elif comp.get("options"):
            self.bad(path + ["options"], "50035", f"{label_of(comp['type'])} fills its options by itself, remove 'options'")
        self.min_max(comp, path, LIMITS["select.values"], modal, available)

    def section(self, comp, path, modal):
        self.nested(self.count(comp.get("components"), 1, 3, path + ["components"], "text displays"), path + ["components"], "section", modal)
        if self.required(comp, "accessory", path):
            self.component(comp["accessory"], path + ["accessory"], set(CHILDREN["accessory"]), "as the accessory of a Section", modal)

    def text_display(self, comp, path, _modal):
        if self.required(comp, "content", path):
            self.text += self.length(comp["content"], "message.v2_text", path + ["content"], 1)

    def media(self, comp, path, _modal=False):
        url = (comp.get("media") or {}).get("url")
        if not url:
            self.bad(path + ["media", "url"], "BASE_TYPE_REQUIRED", "This field is required")
        self.url(url, path + ["media", "url"], ("http://", "https://", "attachment://"))
        self.length(comp.get("description"), "media.description", path + ["description"])

    def gallery(self, comp, path, _modal):
        for i, item in enumerate(self.count(comp.get("items"), 1, LIMITS["gallery.items"], path + ["items"], "items")):
            self.media(item, path + ["items", i])

    def file(self, comp, path, _modal):
        url = (comp.get("file") or {}).get("url") or ""
        if not url.startswith("attachment://"):
            self.bad(path + ["file", "url"], "URL_TYPE_INVALID_SCHEME", "A File component only takes attachment://<filename>",
                     "Upload the file with the message and use its name")

    def separator(self, comp, path, _modal):
        if comp.get("spacing", 1) not in (1, 2):
            self.bad(path + ["spacing"], "BASE_TYPE_CHOICES", "spacing is 1 (small) or 2 (large)")

    def container(self, comp, path, modal):
        kids = comp.get("components")
        if self.required(comp, "components", path):
            self.nested(kids, path + ["components"], "container", modal)
        color = comp.get("accent_color")
        if color is not None and not (isinstance(color, int) and 0 <= color <= 0xFFFFFF):
            self.bad(path + ["accent_color"], "NUMBER_TYPE_MAX", "Must be a number from 0 to 16777215 (0xFFFFFF)")

    def collapsible(self, comp, path, modal):
        for i, item in enumerate(self.count(comp.get("items"), 1, LIMITS["collapsible.items"], path + ["items"], "items")):
            here = path + ["items", i]
            if self.required(item, "label", here):
                self.length(item["label"], "collapsible.label", here + ["label"], 1)
            self.length(item.get("description"), "collapsible.description", here + ["description"])
            if self.required(item, "components", here):
                self.nested(item["components"], here + ["components"], "collapsible", modal)

    def overflow(self, comp, path, modal):
        items = 0
        for i, group in enumerate(self.count(comp.get("groups"), 1, LIMITS["overflow.groups"], path + ["groups"], "groups")):
            here = path + ["groups", i]
            self.length(group.get("label"), "overflow.group_label", here + ["label"])
            for j, item in enumerate(self.count(group.get("components"), 1, LIMITS["overflow.items"], here + ["components"], "items")):
                items += 1
                self.component(item, here + ["components", j], {MENU_ITEM}, "inside an Overflow Menu", modal)
                self.menu_item(item, here + ["components", j])
        if items > LIMITS["overflow.items"]:
            self.bad(path + ["groups"], "BASE_TYPE_BAD_LENGTH", f"At most {LIMITS['overflow.items']} items across all groups, has {items}")

    def menu_item(self, item, path):
        if self.required(item, "label", path):
            self.length(item["label"], "menu_item.label", path + ["label"], 1)
        self.length(item.get("description"), "menu_item.description", path + ["description"])
        if item.get("style", 1) == 3:
            if self.required(item, "url", path):
                self.length(item["url"], "menu_item.url", path + ["url"])
        else:
            self.custom_id(item, path)

    # modals ------------------------------------------------------------------
    def modal(self, modal, path=()):
        path = list(path)
        self.camel(modal, path)
        if self.required(modal, "custom_id", path):
            self.length(modal["custom_id"], "modal.custom_id", path + ["custom_id"], 1)
        if self.required(modal, "title", path):
            self.length(modal["title"], "modal.title", path + ["title"], 1)
        comps = self.count(modal.get("components"), 1, LIMITS["modal.components"], path + ["components"], "components")
        for i, comp in enumerate(comps):
            self.component(comp, path + ["components", i], TOP_MODAL, "at the top of a modal", modal=True)
            if isinstance(comp, dict) and comp.get("type") == ROW:
                self.bad(path + ["components", i], "DEPRECATED", "Action Rows with text inputs in modals are deprecated",
                         "Use a Label (type 18) with the input in 'component'", "warning")
        return self.problems

    def label(self, comp, path, modal):
        if self.required(comp, "label", path):
            self.length(comp["label"], "label.label", path + ["label"], 1)
        self.length(comp.get("description"), "label.description", path + ["description"])
        if self.required(comp, "component", path):
            self.component(comp["component"], path + ["component"], set(CHILDREN["label"]), "inside a Label", modal)

    def text_input(self, comp, path, _modal):
        self.custom_id(comp, path)
        if comp.get("style") not in (1, 2):
            self.bad(path + ["style"], "BASE_TYPE_CHOICES", "style is 1 (one line) or 2 (paragraph)")
        self.length(comp.get("placeholder"), "text_input.placeholder", path + ["placeholder"])
        size = self.length(comp.get("value"), "text_input.value", path + ["value"])
        low, high, top = comp.get("min_length"), comp.get("max_length"), LIMITS["text_input.length"]
        if low is not None and not 0 <= low <= top:
            self.bad(path + ["min_length"], "NUMBER_TYPE_MAX", f"min_length is 0 to {top}")
        if high is not None and not 1 <= high <= top:
            self.bad(path + ["max_length"], "NUMBER_TYPE_MAX", f"max_length is 1 to {top}")
        elif low is not None and high is not None and low > high:
            self.bad(path + ["min_length"], "50035", "min_length is larger than max_length")
        elif high is not None and size > high:
            self.bad(path + ["value"], "50035", f"The prefilled value has {size} characters but max_length is {high}")

    def upload(self, comp, path, modal):
        self.custom_id(comp, path)
        self.min_max(comp, path, LIMITS["file_upload.values"], modal)
        if len(comp.get("file_types") or []) > LIMITS["file_upload.types"]:
            self.bad(path + ["file_types"], "BASE_TYPE_BAD_LENGTH", f"At most {LIMITS['file_upload.types']} file types")

    def choices(self, comp, path, modal):
        self.custom_id(comp, path)
        radio = comp["type"] == RADIO
        opts, defaults = self.options(comp, path, LIMITS["radio.min_options"] if radio else 1,
                                      LIMITS["radio.options" if radio else "checkbox_group.options"])
        if radio and defaults > 1:
            self.bad(path + ["options"], "50035", "Only one radio option can be the default")
        if not radio:
            self.min_max(comp, path, LIMITS["checkbox_group.options"], modal, len(opts), max(len(opts), 1))

    # interaction responses ----------------------------------------------------
    def response(self, body):
        kind, data = body.get("type"), body.get("data") or {}
        if kind in (4, 7):
            self.message(data, ["data"], empty_ok=kind == 7)
        elif kind == 9:
            self.modal(data, ["data"])
        elif kind == 8:
            for i, choice in enumerate(self.count(data.get("choices"), 0, LIMITS["autocomplete.choices"], ["data", "choices"], "choices")):
                self.choice(choice, ["data", "choices", i])
        elif kind == 5 and (data.get("flags") or 0) & ~EPHEMERAL:
            self.bad(["data", "flags"], "50035", "A deferred reply can only set the EPHEMERAL flag",
                     "Set IS_COMPONENTS_V2 when you edit the reply")
        elif kind not in (1, 5, 6, 10, 12):
            self.bad(["type"], "BASE_TYPE_CHOICES", f"{kind} is not an interaction callback type")
        return self.problems

    # commands ----------------------------------------------------------------
    def commands(self, body):
        many = isinstance(body, list)
        items = body if many else [body]
        seen, counts = {}, {1: 0, 2: 0, 3: 0}
        for i, cmd in enumerate(items):
            path = [i] if many else []
            kind = cmd.get("type") or 1
            counts[kind] = counts.get(kind, 0) + 1
            key = (kind, cmd.get("name"))
            if key in seen:
                self.bad(path + ["name"], "APPLICATION_COMMANDS_DUPLICATE_NAME", f"Application command names must be unique, '{cmd.get('name')}' is listed twice")
            seen[key] = True
            self.command(cmd, path, kind)
        for kind, key in ((1, "command.slash_count"), (2, "command.user_count"), (3, "command.message_count")):
            if counts[kind] > LIMITS[key]:
                self.bad([], "30032", f"Maximum number of application commands reached ({LIMITS[key]}), has {counts[kind]}",
                         "Group related commands as subcommands")
        return self.problems

    def command(self, cmd, path, kind):
        self.camel(cmd, path)
        if self.required(cmd, "name", path):
            if kind == 1:
                self.name(cmd["name"], path + ["name"])
            else:
                self.length(cmd["name"], "command.name", path + ["name"], 1)
        if kind == 1:
            if self.required(cmd, "description", path):
                self.length(cmd["description"], "command.description", path + ["description"], 1)
            self.command_options(cmd.get("options") or [], path + ["options"], 0)
            size = characters(cmd)
            if size > LIMITS["command.total_characters"]:
                self.bad(path, "APPLICATION_COMMAND_TOO_LARGE", f"Command exceeds maximum size ({LIMITS['command.total_characters']}), has {size}")
        else:
            for key in ("description", "options"):
                if cmd.get(key):
                    self.bad(path + [key], "50035", f"A context menu command cannot have '{key}'")
        perms = cmd.get("default_member_permissions")
        # The docs say string. Numbers are accepted too, discord.py sends one.
        if perms is not None and not (str(perms).isdigit() and not isinstance(perms, bool)):
            self.bad(path + ["default_member_permissions"], "50035", "Must be the permission number as a string, for example \"8192\"")

    def name(self, name, path):
        if not isinstance(name, str):
            self.bad(path, "STRING_TYPE_CONVERT", "Must be a string")
            return
        ok = all(c in "-_\u02bc" or unicodedata.category(c)[0] in "LN" or "\u0900" <= c <= "\u097f" or "\u0e00" <= c <= "\u0e7f"
                 for c in name)
        if not ok or not 1 <= len(name) <= LIMITS["command.name"]:
            self.bad(path, "APPLICATION_COMMAND_INVALID_NAME", f"'{name}' is not a valid name",
                     f"1 to {LIMITS['command.name']} letters, digits, - or _ and no spaces")
        elif name != name.lower():
            self.bad(path, "APPLICATION_COMMAND_INVALID_NAME", f"'{name}' must be lower case", f"Use '{name.lower()}'")

    def command_options(self, options, path, depth):
        if len(options) > LIMITS["command.options"]:
            self.bad(path, "BASE_TYPE_BAD_LENGTH", f"At most {LIMITS['command.options']} options, has {len(options)}")
        names, optional, subs = set(), None, 0
        for i, opt in enumerate(options):
            here, kind = path + [i], opt.get("type")
            if kind not in range(1, 12):
                self.bad(here + ["type"], "BASE_TYPE_CHOICES", "type must be 1 to 11")
            for key in ("name", "description"):
                if self.required(opt, key, here):
                    if key == "name":
                        self.name(opt["name"], here + ["name"])
                    else:
                        self.length(opt["description"], "command.description", here + ["description"], 1)
            if opt.get("name") in names:
                self.bad(here + ["name"], "APPLICATION_COMMAND_OPTIONS_NAME_DUPLICATED", f"Option name '{opt.get('name')}' is used twice")
            names.add(opt.get("name"))
            if kind in (1, 2):
                subs += 1
                if (kind == 2 and depth > 0) or depth > 1:
                    self.bad(here, "50035", "Only command > group > subcommand nesting is possible")
                self.command_options(opt.get("options") or [], here + ["options"], depth + (1 if kind == 2 else 2))
                continue
            if opt.get("required") and optional is not None:
                self.bad(here, "APPLICATION_COMMAND_OPTIONS_REQUIRED_INVALID",
                         f"Required options must be placed before non-required options, '{optional}' comes first")
            if not opt.get("required"):
                optional = optional or opt.get("name")
            if opt.get("choices"):
                if opt.get("autocomplete"):
                    self.bad(here + ["autocomplete"], "50035", "An option has either choices or autocomplete, not both")
                if len(opt["choices"]) > LIMITS["command.choices"]:
                    self.bad(here + ["choices"], "BASE_TYPE_BAD_LENGTH", f"At most {LIMITS['command.choices']} choices, has {len(opt['choices'])}",
                             "Use autocomplete for longer lists")
                for j, choice in enumerate(opt["choices"]):
                    self.choice(choice, here + ["choices", j])
            for key in ("min_length", "max_length"):
                if opt.get(key) is not None and (kind != 3 or not 0 <= opt[key] <= LIMITS["command.string_length"]):
                    self.bad(here + [key], "50035", f"Only for string options, up to {LIMITS['command.string_length']}")
        if subs and subs != len(options):
            self.bad(path, "50035", "Subcommands cannot be mixed with normal options")

    def choice(self, choice, path):
        if self.required(choice, "name", path):
            self.length(choice["name"], "command.choice_name", path + ["name"], 1)
        if choice.get("value") is None:
            self.bad(path + ["value"], "BASE_TYPE_REQUIRED", "This field is required")
        elif isinstance(choice["value"], str):
            self.length(choice["value"], "command.choice_value", path + ["value"])


def characters(node):
    """Characters that count towards the size limit of one slash command."""
    total = 0
    for key in ("name", "description"):
        texts = [node.get(key) or ""] + list((node.get(f"{key}_localizations") or {}).values())
        total += max(len(t) for t in texts)
    if isinstance(node.get("value"), str):
        total += len(node["value"])
    for key in ("options", "choices"):
        total += sum(characters(x) for x in node.get(key) or [])
    return total


LISTS = ("embeds", "fields", "components", "options", "choices", "items", "groups", "answers", "files", "attachments")
OBJECTS = ("footer", "author", "image", "thumbnail", "video", "data", "media", "accessory", "component", "emoji", "poll", "question", "poll_media",
           "allowed_mentions", "file")

STRINGS = ("content", "title", "description", "label", "placeholder", "custom_id", "name", "text", "url", "filename", "sku_id")
NUMBERS = ("type", "style", "flags", "min_values", "max_values", "min_length", "max_length", "min_value", "max_value", "duration", "spacing",
           "color", "accent_color")
PLAIN_LISTS = ("parse", "roles", "users", "contexts", "integration_types", "channel_types", "values")


def without_null(node):
    """null means "not set" everywhere in these payloads, and the libraries send it a lot."""
    if isinstance(node, dict):
        return {k: without_null(v) for k, v in node.items() if v is not None}
    return [without_null(v) for v in node] if isinstance(node, list) else node


def wrong_shapes(node, path=()):
    """Lists and objects that are something else, checked first so that the other rules can rely on them."""
    if isinstance(node, list):
        for i, item in enumerate(node):
            yield from wrong_shapes(item, path + (i,))
    elif isinstance(node, dict):
        for key, value in node.items():
            here = path + (key,)
            if key in LISTS and not isinstance(value, list):
                yield Problem(list(here), "BASE_TYPE_BAD_LIST", "Must be a list")
            elif key in LISTS and not all(isinstance(v, dict) for v in value):
                yield Problem(list(here), "MODEL_TYPE_CONVERT", "Every entry must be an object")
            elif key in OBJECTS and not isinstance(value, dict):
                yield Problem(list(here), "MODEL_TYPE_CONVERT", "Must be an object")
            elif key in PLAIN_LISTS and not (isinstance(value, list) and all(isinstance(v, (str, int)) for v in value)):
                yield Problem(list(here), "BASE_TYPE_BAD_LIST", "Must be a list of plain values")
            elif key in STRINGS and not isinstance(value, str):
                yield Problem(list(here), "STRING_TYPE_CONVERT", f"Must be a string, is {json.dumps(value)[:40]}")
            elif key == "type" and path[-2:-1] == ("embeds",):
                continue        # always the word "rich"
            elif key in NUMBERS and (isinstance(value, bool) or not isinstance(value, (int, float)) or value != value):
                yield Problem(list(here), "NUMBER_TYPE_COERCE", f"Must be a number, is {json.dumps(value)[:40]}")
            elif key == "value" and isinstance(value, (list, dict)):
                yield Problem(list(here), "STRING_TYPE_CONVERT", "Must be a plain value")
            else:
                yield from wrong_shapes(value, here)


def check(kind, payload):
    """kind: message, edit, modal, commands or response. Returns a list of Problem."""
    payload = without_null(payload)
    if not isinstance(payload, dict) and not (kind == "commands" and isinstance(payload, list) and all(isinstance(c, dict) for c in payload)):
        return [Problem([], "MODEL_TYPE_CONVERT", "Must be a JSON object")]
    shapes = list(wrong_shapes(payload))
    if shapes:
        return shapes
    checker = Checker()
    if kind == "edit":
        return checker.message(payload, empty_ok=True)
    return getattr(checker, kind)(payload)


def guess(payload):
    if not isinstance(payload, (dict, list)):
        return "message"
    if isinstance(payload, list) or ("name" in payload and ("description" in payload or payload.get("type") in (2, 3))):
        return "commands"
    if "title" in payload and "custom_id" in payload:
        return "modal"
    if isinstance(payload.get("type"), int) and set(payload) <= {"type", "data"}:
        return "response"
    return "message"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check a Discord payload against the documented limits.")
    ap.add_argument("kind", choices=["auto", "message", "edit", "modal", "commands", "response"])
    ap.add_argument("file", help="JSON file, or - for standard input")
    ap.add_argument("--json", action="store_true", help="machine readable output")
    args = ap.parse_args(argv)
    try:
        if args.file == "-":
            payload = json.load(sys.stdin)
        else:
            with open(args.file, encoding="utf-8") as fh:
                payload = json.load(fh)
        if not isinstance(payload, (dict, list)):
            raise ValueError("the payload must be an object or a list")
        kind = guess(payload) if args.kind == "auto" else args.kind
        if isinstance(payload, list) and kind != "commands":
            raise ValueError(f"a {kind} is one object, this is a list")
    except (OSError, ValueError) as exc:
        print(f"cannot read the payload: {exc}", file=sys.stderr)
        return 2
    problems = check(kind, payload)
    errors = [p for p in problems if p.level == "error"]
    if args.json:
        print(json.dumps({"kind": kind, "ok": not errors, "problems": [p.as_dict() for p in problems]}, indent=2, ensure_ascii=False))
        return 1 if errors else 0
    for p in problems:
        print(f"{p.level.upper():7} {dotted(p.path)}: {p.message}")
        if p.fix:
            print(f"        Fix: {p.fix}")
    if errors:
        print(f"{kind}: Discord would answer 400 Invalid Form Body (50035), {len(errors)} problem{'s' if len(errors) > 1 else ''}")
    else:
        print(f"{kind}: fine, within the documented limits")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
