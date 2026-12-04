# Data Model: Action Library (002)

Settings of every action, plus the few shared value types this feature adds. Workflow, action instance, item list, variable, run record, and the `SettingField` / `Touch` structures are defined in [001 data-model](../001-workflow-core/data-model.md) and [001 action-definition contract](../001-workflow-core/contracts/action-definition.md) and are not repeated. The one-line definition of each action (id, kinds, person, host, touches, permission) is in [contracts/actions.md](contracts/actions.md).

Notation in the tables: **Type** is a 001 `FieldType` (plus `file_rules`, a change listed in [plan.md](plan.md)). **Default** is the value used when the workflow file has no entry. **Req** means required: empty is a card warning and the run does not start. **Shown when** is the new `shown_when` attribute (plan.md, Changes needed in 001): the field is shown, required, and checked only when the named setting has that value. **Touch** is the 001 `Touch` for the review summary (FR-024). Every action also gets 001's `if_nobody_can_answer` setting from the registry when it needs a person or can be shown when run; it is not listed below.

## Shared value types

### Name clash rule (`if_exists`)

A `choice` setting on every action that writes a file (FR-007).

| Value | Label | Effect |
|-------|-------|--------|
| `keep_both` | Keep both | Default. Write under the first free name `stem (2).ext`, `stem (3).ext`, …; a folder gets `name (2)`. |
| `replace` | Replace | Move the existing item to the trash (research A2), then write. Fails if the trash cannot be used (FR-010). |
| `skip` | Skip | Do not write; the item is left out of the output; one log line. |
| `fail` | Fail the run | The action fails and names the existing path. |
| `append` | Append to the file | New Text File only: add the lines to the end of the existing file. |

Rename Files offers `keep_both`, `skip`, `fail` only (spec 6).

### Filter rule (`file_rules` value)

One string per rule: `<property> <test> <value>`, single spaces between the first three parts, the value is the rest of the string (it may contain spaces). The editor (003) shows each rule as three controls; the file keeps it readable, for example `"modified more_than 30"`.

| Property | Tests | Value |
|----------|-------|-------|
| `name` | `contains`, `not_contains`, `starts_with`, `ends_with`, `is` | any text, compared with `str.casefold` |
| `extension` | `is`, `is_not` | text without the dot, case ignored |
| `kind` | `is`, `is_not` | `folder`, `image`, `video`, `audio`, `text`, `archive`, `other` |
| `size` | `more_than`, `less_than` | `<number> <unit>`, unit `KB`, `MB`, or `GB` (1 KB = 1000 bytes) |
| `modified` | `more_than`, `less_than` | whole number of days before the run start |

A rule that does not parse is a card warning naming the rule (definition check) and the run does not start. Matching: research A12.

### Question and Answer (engine/questions.py)

The types 001 left to 002 for its `Answerer` hook; sent as JSON to and from `bazzite-scheduler ask` (research A9).

| Question field | Type | Use |
|----------------|------|-----|
| `kind` | `confirm` or `text` | Two buttons only, or an answer entry too. |
| `title` | str | The workflow name. |
| `message` | str | The message or question, plain text. |
| `continue_label`, `stop_label` | str | Button texts (Ask for Text uses `OK` and `Cancel`). |
| `default_text` | str | Ask for Text: prefilled answer. |
| `require_answer` | bool | Ask for Text: OK disabled while the entry is empty. |
| `hide_typing` | bool | Ask for Text: hidden characters. |

| Answer field | Type | Use |
|--------------|------|-----|
| `proceed` | bool | true for the continue or OK button; false for the stop or Cancel button, Escape, or closing the window. |
| `text` | str | Ask for Text: the answer; empty otherwise. |

The JSON never reaches a log; a hidden answer is passed to `ctx.mark_secret` before it leaves the action.

### Trash entry (actions/trash.py)

| Part | Rule |
|------|------|
| Trash folder | Home trash for items on the home trash's device; otherwise `$topdir/.Trash/$uid` (sticky, real folder) or `$topdir/.Trash-$uid` (created 0700). Research A2. |
| `info/<name>.trashinfo` | Created with `O_EXCL` to reserve `<name>`; holds `[Trash Info]`, `Path=` (percent-encoded; absolute in the home trash, relative to `$topdir` in a top-folder trash), `DeletionDate=` (local time `YYYY-MM-DDThh:mm:ss`). |
| `files/<name>` | The moved item. |

States per item: `reserved` (info written) → `trashed` (rename done), or `reserved` → `failed` (info removed, item untouched).

### Partial output

A hidden item `.<final name>.bs-part-<8 hex>` in the destination folder, renamed to the final name when complete and removed on failure or stop (research A3).

## Settings per action

### 1. Get Specified Files (`files.get-specified`)

| Key | Label | Type | Default | Req | Shown when | Touch |
|-----|-------|------|---------|-----|------------|-------|
| `items` | Items | `path_list` | `[]` | yes | | path, read |

Duplicates are removed after resolution (first one kept). Input files come first, then the picked items.

### 2. Get Folder Contents (`files.get-folder-contents`)

| Key | Label | Type | Default | Req | Shown when | Touch |
|-----|-------|------|---------|-----|------------|-------|
| `subfolders` | Include subfolders | `switch` | `false` | | | |
| `hidden` | Include hidden items | `switch` | `false` | | | |

### 3. Filter Files (`files.filter`)

| Key | Label | Type | Default | Req | Shown when | Touch |
|-----|-------|------|---------|-----|------------|-------|
| `match` | Match | `choice`: `all` All rules, `any` Any rule | `all` | | | |
| `rules` | Rules | `file_rules` | `[]` | yes (at least 1) | | |

### 4. Copy Files (`files.copy`)

| Key | Label | Type | Default | Req | Shown when | Touch |
|-----|-------|------|---------|-----|------------|-------|
| `destination` | To folder | `folder` | `""` | yes | | path, write |
| `if_exists` | If the name exists | `choice`: `keep_both`, `replace`, `skip`, `fail` | `keep_both` | | | |

### 5. Move Files (`files.move`)

Same keys as Copy Files.

### 6. Rename Files (`files.rename`)

| Key | Label | Type | Default | Req | Shown when | Touch |
|-----|-------|------|---------|-----|------------|-------|
| `mode` | Mode | `choice`: `add_text` Add text, `replace_text` Replace text, `change_case` Change case, `number` Number in order | `add_text` | | | |
| `text` | Text | `text` | `""` | yes | `mode` = `add_text` | |
| `add_where` | Where | `choice`: `before` Before name, `after` After name | `after` | | `mode` = `add_text` | |
| `find` | Find | `text` | `""` | yes | `mode` = `replace_text` | |
| `replace_with` | Replace with | `text` | `""` | | `mode` = `replace_text` | |
| `match_case` | Match case | `switch` | `false` | | `mode` = `replace_text` | |
| `case` | To | `choice`: `lower` lower case, `upper` UPPER CASE, `title` Title Case | `lower` | | `mode` = `change_case` | |
| `base_name` | Base name | `text` | `""` | yes | `mode` = `number` | |
| `start_at` | Start at | `number`, integer, minimum 0 | `1` | | `mode` = `number` | |
| `digits` | Digits | `number`, integer, 1 to 9 | `2` | | `mode` = `number` | |
| `number_where` | Where | `choice`: `after` After name, `before` Before name | `after` | | `mode` = `number` | |
| `if_exists` | If the name exists | `choice`: `keep_both`, `skip`, `fail` | `keep_both` | | | |

New name rule: not empty, no `/`, no NUL, at most 255 bytes in UTF-8; otherwise the action fails naming the item. Number in order builds `<base name> <number padded to digits>` (or `<number> <base name>` before), keeps the extension, in input order.

### 7. Move to Trash (`files.trash`)

| Key | Label | Type | Default | Req | Shown when | Touch |
|-----|-------|------|---------|-----|------------|-------|
| `permanently` | Delete permanently instead | `switch` | `false` | | | |

Input touch: path, move to trash; delete permanently when `permanently` is `true`. When on, the definition check returns the non-blocking card warning "Files will be deleted for good and cannot be restored."

### 8. Create Archive (`files.archive`)

| Key | Label | Type | Default | Req | Shown when | Touch |
|-----|-------|------|---------|-----|------------|-------|
| `name` | Archive name | `text` | `Archive` | yes | | |
| `save_in` | Save in | `choice`: `first_item_folder` Same folder as the first item, `folder` A folder | `first_item_folder` | | | |
| `folder` | Folder | `folder` | `""` | yes | `save_in` = `folder` | path, write |
| `if_exists` | If the name exists | `choice`: `keep_both`, `replace`, `skip`, `fail` | `keep_both` | | | |

`.zip` is added to the name unless it already ends with `.zip` (case ignored). The name follows the Rename Files new-name rule.

### 9. New Text File (`text.new-file`)

| Key | Label | Type | Default | Req | Shown when | Touch |
|-----|-------|------|---------|-----|------------|-------|
| `file_name` | File name | `text` | `""` | yes | | |
| `save_in` | Save in | `folder` | `${documents_folder}` | yes | | path, write |
| `if_exists` | If the name exists | `choice`: `keep_both`, `replace`, `append`, `skip`, `fail` | `keep_both` | | | |

### 10. Read Text File (`text.read-file`)

| Key | Label | Type | Default | Req | Shown when | Touch |
|-----|-------|------|---------|-----|------------|-------|
| `output` | Output | `choice`: `lines` One item per line, `file` One item per file | `lines` | | | |

### 11. Open URL (`internet.open-url`)

| Key | Label | Type | Default | Req | Shown when | Touch |
|-----|-------|------|---------|-----|------------|-------|
| `addresses` | Addresses | `text_list` | `[]` | | | address |

### 12. Download URLs (`internet.download`)

| Key | Label | Type | Default | Req | Shown when | Touch |
|-----|-------|------|---------|-----|------------|-------|
| `save_in` | Save in | `folder` | `${downloads_folder}` | yes | | path, write |
| `if_exists` | If the name exists | `choice`: `keep_both`, `replace`, `skip`, `fail` | `keep_both` | | | |

Input touch: address.

### 13. Launch Application (`apps.launch`)

| Key | Label | Type | Default | Req | Shown when | Touch |
|-----|-------|------|---------|-----|------------|-------|
| `launch` | Launch | `choice`: `app` An app, `steam_game` A Steam game | `app` | | | |
| `app` | App | `app` | `""` | yes | `launch` = `app` | app |
| `open_files` | Open input files with the app | `switch` | `false` | | `launch` = `app` | |
| `steam_app_id` | App ID | `text` | `""` | yes | `launch` = `steam_game` | app |

`steam_app_id` is text so the card can warn instead of refusing typing. Check (blocking): a value without `${` must match `^[0-9]{1,10}$`; a value with a variable is checked the same way at run time. Help text: "The number in the game's Steam store address."

### 14. Quit Application (`apps.quit`)

| Key | Label | Type | Default | Req | Shown when | Touch |
|-----|-------|------|---------|-----|------------|-------|
| `app` | App | `app` | `""` | yes | | app |
| `how` | How | `choice`: `ask` Ask the app to quit, `force` Force quit | `ask` | | | |
| `wait` | Wait up to | `number`, integer, 1 to 600, unit seconds | `10` | | | |

The app's own ID is a blocking check problem.

### 15. Run Shell Script (`utilities.shell-script`)

| Key | Label | Type | Default | Req | Shown when | Touch |
|-----|-------|------|---------|-----|------------|-------|
| `shell` | Shell | `choice`: `bash`, `sh`, `zsh`, `fish`, `python3` | `bash` | | | command |
| `pass_input` | Pass input | `choice`: `stdin` To standard input, `arguments` As arguments | `stdin` | | | |
| `run_on` | Run on | `choice`: `host` This PC, `app` Inside the app | `host` | | | |
| `script` | Script | `script` | the bash, stdin sample: `while IFS= read -r line; do printf '%s\n' "$line"; done` | yes | | always listed with its text |

Check: a script over 100 000 bytes is a blocking problem (research A11). The editor replaces an unchanged sample with `sample_script(shell, pass_input)` when Shell or Pass input changes, and offers only `available_shells(...)` (research A11).

### 16. Display Notification (`dialogs.notification`)

| Key | Label | Type | Default | Req | Shown when | Touch |
|-----|-------|------|---------|-----|------------|-------|
| `title` | Title | `text` | `""` | | | |
| `message` | Message | `text` | `""` | | | |

### 17. Ask for Confirmation (`dialogs.confirm`)

| Key | Label | Type | Default | Req | Shown when | Touch |
|-----|-------|------|---------|-----|------------|-------|
| `message` | Message | `text` | `""` | yes | | |
| `continue_label` | Continue button text | `text` | `Continue` | yes | | |
| `stop_label` | Stop button text | `text` | `Cancel` | yes | | |
| `default_answer` | Default answer | `choice`: `stop` Stop, `continue` Continue | `stop` | | `if_nobody_can_answer` = `use_default` | |

### 18. Ask for Text (`dialogs.ask-text`)

| Key | Label | Type | Default | Req | Shown when | Touch |
|-----|-------|------|---------|-----|------------|-------|
| `question` | Question | `text` | `""` | yes | | |
| `default_answer` | Default answer | `text` | `""` | | | |
| `require_answer` | Require an answer | `switch` | `true` | | | |
| `hide_typing` | Hide typing | `switch` | `false` | | | |

Check (non-blocking): `if_nobody_can_answer` = `use_default`, empty `default_answer`, and `require_answer` on gives "Nobody can answer this question when the workflow runs on its own." A headless run then fails at this action.

### 19. Pause (`flow.pause`)

| Key | Label | Type | Default | Req | Shown when | Touch |
|-----|-------|------|---------|-----|------------|-------|
| `wait` | Wait | `number`, integer, minimum 0 | `5` | | | |
| `unit` | Unit | `choice`: `seconds`, `minutes`, `hours` | `seconds` | | | |

Check (non-blocking): a wait longer than the workflow timeout warns "The run will time out before this pause ends."

### 20. Loop (`flow.loop`)

| Key | Label | Type | Default | Req | Shown when | Touch |
|-----|-------|------|---------|-----|------------|-------|
| `repeat` | Repeat | `choice`: `times` A number of times, `ask` Ask to continue each time | `times` | | | |
| `times` | Times | `number`, integer | `2` | | `repeat` = `times` | |
| `next_input` | Next pass uses | `choice`: `results` Current results, `original` Original input | `results` | | | |
| `default_answer` | Default answer | `choice`: `stop` Stop, `continue` Continue | `stop` | | `repeat` = `ask` | |

Needs a person when `repeat` = `ask` (new `needs_person_when`, plan.md). Check (blocking): a second Loop in the workflow. Check (non-blocking): Times below 1 warns "Times is less than 1, so the actions run once." and the run treats it as 1 (spec 20).

Loop state per run: `ctx.pass_number` (1 on the first pass). At the Loop: Times mode repeats while `pass_number < times`; Ask mode asks "Run the actions above again?" with Continue and Stop. Repeat raises `RepeatRun(items)` with the current input (Current results) or `ctx.run_input` (Original input); not repeating passes the input on.

### 21. Run Workflow (`flow.run-workflow`)

| Key | Label | Type | Default | Req | Shown when | Touch |
|-----|-------|------|---------|-----|------------|-------|
| `workflow` | Workflow | `workflow` | `""` | yes | | workflow |
| `give_items` | Give items | `choice`: `all` All at once, `each` One at a time | `all` | | | |
| `output` | Output | `choice`: `results` The workflow's results, `input` This action's input | `results` | | | |

Check (blocking): `workflow` equals this workflow's own id. Deeper cycles and depth over 5 are found at run time before the nested run starts (research A13). With `each`, the outputs are joined in order; they must share one kind, else the action fails with "The workflow gave different kinds of items."

### 22. Set Value of Variable (`variables.set`)

| Key | Label | Type | Default | Req | Shown when | Touch |
|-----|-------|------|---------|-----|------------|-------|
| `variable` | Variable | `variable` | `""` | yes | | |

Stores the input `ItemList` with `ctx.set_variable(name, items)`; `${name}` then gives the values joined by `\n` (001).

### 23. Get Value of Variable (`variables.get`)

| Key | Label | Type | Default | Req | Shown when | Touch |
|-----|-------|------|---------|-----|------------|-------|
| `variable` | Variable | `variable` | `""` | yes | | |
| `add_to_input` | Add to input | `switch` | `false` | | | |

"No value" means the variable's text is empty and it holds no items. With Add to input, the input and stored items must share one kind (`file` and `url` with `text` become `text`, 001 kind rules); otherwise the action fails naming both kinds.
