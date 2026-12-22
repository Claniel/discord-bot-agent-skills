# Errors in code

## Where the code is

| | discord.js | discord.py |
|---|---|---|
| API error | `DiscordAPIError`, `error.code` is the JSON code, `error.status` the HTTP status | `discord.HTTPException`, `error.code`, `error.status` |
| 403 | same class, `status === 403` | `discord.Forbidden` |
| 404 | same class, `status === 404` | `discord.NotFound` |
| wrong fields | `error.rawError.errors` | in the text of the exception |
| inside a command | the error itself | wrapped in `app_commands.CommandInvokeError`, the real one is `error.original` |

```js
import { DiscordAPIError, RESTJSONErrorCodes } from 'discord.js';

try {
  await user.send('Hello');
} catch (error) {
  if (error instanceof DiscordAPIError && error.code === RESTJSONErrorCodes.CannotSendMessagesToThisUser) return; // DMs closed
  throw error;
}
```

```python
try:
    await user.send("Hello")
except discord.Forbidden:       # DMs closed
    pass
```

## One place for everything else

discord.js: try/catch around the handler in `interactionCreate`, and answer with `followUp` when
`interaction.replied || interaction.deferred`, else with `reply`. See `src/index.js` in the template.

discord.py: `tree.on_error` for slash commands, `on_error` in views and modals, `on_command_error` for prefix
commands. Check `interaction.response.is_done()` before you answer. See `bot.py` in the template.

Do not show the text of an exception to users, it can contain ids, paths or parts of a request.

## Rate limits

Both libraries read the limits from the answers and wait by themselves. Do not add your own retry loop.

* 50 requests per second in total, plus a limit per route that is not published.
* 10,000 refused requests (401, 403, 429) in 10 minutes lead to a block of the IP address for a while. A bot that
  tries the same forbidden thing in a loop gets there. Stop after the first 403.
* `scope: shared` in a 429 means that others use up the limit of this resource, it does not count against the bot.

## Gateway close codes

The libraries connect again after most codes. After 4004, 4010, 4011, 4012, 4013 and 4014 a new try is useless, the
configuration has to change. A process manager that restarts the bot for ever makes it worse: after 1000 logins in
24 hours Discord resets the token.

## All codes

`scripts/errors.json` has every documented code, generated from the official docs. `scripts/advice.json` has the
causes and fixes, one entry can match codes and log texts.
