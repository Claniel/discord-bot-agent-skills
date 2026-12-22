# All components

Numbers come from the official docs, the machine readable copy is `scripts/limits.json`.

| Type | Name | Where | Main limits |
|---|---|---|---|
| 1 | Action Row | message, container | 5 buttons or 1 select |
| 2 | Button | row, section accessory | label 80 |
| 3 | String Select | row, label | 25 options, placeholder 150 |
| 5, 6, 7, 8 | User, Role, Mentionable, Channel Select | row, label | 25 values |
| 4 | Text Input | label | 4000 characters |
| 9 | Section | message, container | 1 to 3 Text Displays and one accessory |
| 10 | Text Display | message, container, section, modal | 4000 characters in the whole message |
| 11 | Thumbnail | section accessory | |
| 12 | Media Gallery | message, container | 1 to 10 items |
| 13 | File | message, container | only `attachment://name` |
| 14 | Separator | message, container | `spacing` 1 or 2 |
| 17 | Container | message | |
| 18 | Label | modal | label 45, description 100 |
| 19 | File Upload | label | 10 files |
| 21 | Radio Group | label | 2 to 10 options |
| 22 | Checkbox Group | label | 10 options |
| 23 | Checkbox | label | |

Discord announced more types in December 2026 (collapsible sections, an overflow menu, a color picker).
The validator knows them, discord.js 14.28 and discord.py 2.7 have no builders yet. Send raw JSON if you
need them now, both libraries pass unknown components through in REST calls.

## In code

| Component | discord.js | discord.py |
|---|---|---|
| whole message | `flags: MessageFlags.IsComponentsV2`, `components: [...]` | `discord.ui.LayoutView`, sets the flag by itself |
| Container | `ContainerBuilder` | `ui.Container(..., accent_color=...)` |
| Section | `SectionBuilder().setButtonAccessory(...)` or `.setThumbnailAccessory(...)` | `ui.Section(..., accessory=...)` |
| Text Display | `TextDisplayBuilder` | `ui.TextDisplay("...")` |
| Gallery | `MediaGalleryBuilder` | `ui.MediaGallery(discord.MediaGalleryItem(url))` |
| File | `FileBuilder().setURL('attachment://a.pdf')` | `ui.File("attachment://a.pdf")` |
| Separator | `SeparatorBuilder` | `ui.Separator()` |

## Files

Uploaded files do not show up by themselves in V2. Attach the file as usual and point to it with
`attachment://name.png` from a gallery, a thumbnail or a File component.

## Pings

Text Displays can ping, embeds never do. If the text has user input in it, limit pings:
`allowedMentions: { parse: [] }` or `allowed_mentions=discord.AllowedMentions.none()`.

## Raw JSON

```json
{
  "flags": 32768,
  "components": [
    {
      "type": 17,
      "accent_color": 4175499,
      "components": [
        { "type": 10, "content": "## Server status" },
        {
          "type": 9,
          "components": [{ "type": 10, "content": "**Online**, 12 players" }],
          "accessory": { "type": 2, "style": 2, "label": "Refresh", "custom_id": "status:refresh" }
        }
      ]
    }
  ]
}
```
