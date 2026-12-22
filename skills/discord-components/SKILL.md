---
name: discord-components
description: Build Discord messages with buttons, select menus, modals (forms) and Components V2 (containers, sections, galleries, separators), in discord.js, discord.py or raw JSON. A validator checks a message, modal or command payload against the documented limits and names each wrong field, so "Invalid Form Body" (50035) is found before sending. Use when someone wants buttons, a dropdown, a form, an embed or a nicer message layout, when buttons stop working after a restart ("This interaction failed"), or when Discord refuses a payload.
license: MIT
compatibility: Scripts need Python 3.9+ (standard library only).
metadata:
  tested-with: discord.js 14.28, discord.py 2.7, started against the fake Discord of discord-bot-testing
---

# Buttons, selects, modals and Components V2

## Choose the format first

| | Classic message | Components V2 |
|---|---|---|
| Text | `content` and `embeds` | Text Displays, no `content`, no `embeds` |
| Layout | up to 5 rows under the text | containers, sections with a picture or button at the side, galleries, separators |
| Limit | 5 rows, 2000 characters, 10 embeds | 40 components counting nested ones, 4000 characters |
| Turn on | nothing | flag `IsComponentsV2` (`1 << 15`) |

* The flag stays on a message for good. A classic message can be edited into V2, not back.
* Never mix: with the flag, `content`, `embeds`, `poll` and `stickers` are refused.
* Use V2 for new layouts, keep classic for short answers.

A complete V2 example with a section, select and buttons that survive a restart:
[assets/shop.js](assets/shop.js), [assets/shop.py](assets/shop.py). All component types and where
they may be nested: [references/components-v2.md](references/components-v2.md).

## Buttons that still work tomorrow

"This interaction failed" after a restart means nobody listens any more. Collectors (discord.js) and
views with a timeout (discord.py) live in memory only. Use them for a question that is over in a
minute, and for everything else:

1. Put what the click needs into the `custom_id`, for example `ticket:close:4711` (100 characters).
   Too much data? Store it and put only the key there.
2. Handle clicks in one global place.

```js
client.on(Events.InteractionCreate, async (interaction) => {
  if (!interaction.isButton()) return;
  const [area, action, id] = interaction.customId.split(':');
});
```

```python
class CloseTicket(discord.ui.DynamicItem[discord.ui.Button], template=r"ticket:close:(?P<id>\d+)"):
    ...                                  # see assets/shop.py
bot.add_dynamic_items(CloseTicket)       # in setup_hook, on every start
```

Everybody who sees a button can click it. Check `interaction.user` when it is meant for one person, and
do not trust the `custom_id` for permissions: check them again on the click.

## Answer the click

Same 3 seconds as for commands.

| Result | discord.js | discord.py |
|---|---|---|
| change the message with the button | `interaction.update(...)` | `interaction.response.edit_message(...)` |
| slow work, then change it | `deferUpdate()`, `editReply(...)` | `response.defer()`, `edit_original_response(...)` |
| new message | `interaction.reply(...)` | `interaction.response.send_message(...)` |
| form | `interaction.showModal(...)` | `interaction.response.send_modal(...)` |

## Modals

A modal has a title (45 characters) and 1 to 5 parts. Each input sits in a **Label** (type 18) with a
title and an optional description. Inputs: text, all selects, radio group, checkbox group, checkbox,
file upload. Text Displays may stand between them. Text inputs in action rows are the old form.

* A modal is only possible as the **first** answer to a command or a component. Not after a defer, and
  not as the answer to another modal. Slow check before the form? Show a button first.
* The user can close it. You get no event, so do not wait for one.
* Selects inside a modal are required unless `required` is false.

Example: `/feedback` in the templates of `discord-bot-setup`. Details and code for every input:
[references/modals.md](references/modals.md).

## Check a payload

```bash
python3 scripts/check_payload.py message message.json
python3 scripts/check_payload.py modal - < modal.json
python3 scripts/check_payload.py auto payload.json --json
```

Kinds: `message`, `edit`, `modal`, `commands`, `response` (type and data of an interaction answer), `auto`.
It prints path, problem and fix for every mistake at once, Discord often names only the first ones.
Get the JSON from a builder with `JSON.stringify(builder.toJSON())` or `view.to_components()`.

| Mistake it finds | Rule |
|---|---|
| two components with the same `custom_id` | must be unique in one message |
| button without label and emoji, link button with `custom_id` | link buttons have a `url`, all others a `custom_id` |
| select and button in one row | a row holds 5 buttons or 1 select |
| empty embed field | name and value need text |
| 26 options | 25 is the limit, use pages, a search or autocomplete |
| embeds over 6000 characters together | all embeds of a message count |
| Text Display without the flag | set `IsComponentsV2` |

## Test it

```bash
python3 fake_discord.py run --do "/shop" --do "click More" --do 'expect "2 for 6 coins"' -- npm start
```

With the `discord-bot-testing` skill. A step `restart` before the click proves that the button survives it.
