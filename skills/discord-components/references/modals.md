# Modals

## discord.js

```js
const modal = new ModalBuilder()
  .setCustomId('signup')
  .setTitle('Sign up')
  .addLabelComponents(
    new LabelBuilder().setLabel('Name').setTextInputComponent(
      new TextInputBuilder().setCustomId('name').setStyle(TextInputStyle.Short).setMinLength(2).setMaxLength(32)),
    new LabelBuilder().setLabel('Team').setRadioGroupComponent(
      new RadioGroupBuilder().setCustomId('team').addOptions({ label: 'Red', value: 'r' }, { label: 'Blue', value: 'b' })),
    new LabelBuilder().setLabel('Rules').setDescription('I read them').setCheckboxComponent(
      new CheckboxBuilder().setCustomId('rules')),
  );
await interaction.showModal(modal);
```

Read the answer in `interactionCreate` with `interaction.isModalSubmit()`:

| Input | `interaction.fields.` |
|---|---|
| text | `getTextInputValue('name')` |
| string select | `getStringSelectValues('topic')` |
| radio group | `getRadioGroup('team')` |
| checkbox | `getCheckbox('rules')` |
| user select | `getSelectedUsers('friend')` |
| file upload | `getUploadedFiles('picture')` |

`awaitModalSubmit({ time })` waits in memory and rejects when the time is over. A global handler is safer.

## discord.py

```python
class SignUp(discord.ui.Modal, title="Sign up"):
    name = discord.ui.Label(text="Name", component=discord.ui.TextInput(min_length=2, max_length=32))
    team = discord.ui.Label(text="Team", component=discord.ui.RadioGroup(options=[
        discord.RadioGroupOption(label="Red", value="r"), discord.RadioGroupOption(label="Blue", value="b")]))
    rules = discord.ui.Label(text="Rules", description="I read them", component=discord.ui.Checkbox())

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.send_message(f"Hi {self.name.component.value}", ephemeral=True)

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        ...
```

`component.value` for text, radio group and checkbox, `component.values` for selects and files.

## Rules that surprise

* `min_values: 0` in a modal also needs `required: false`.
* A required text input needs at least 1 character. Discord checks lengths in the client.
* No buttons and nothing disabled inside a modal.
* The answer to a modal that was opened by a button can update the message with that button
  (`interaction.update`, `edit_message`). Opened by a command there is no message yet.
