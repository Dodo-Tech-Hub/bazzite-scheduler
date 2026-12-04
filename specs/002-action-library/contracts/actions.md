# Contract: the built-in action library

Every action this feature registers, as `ActionDefinition` values of the [001 action contract](../../001-workflow-core/contracts/action-definition.md). The registry (`actions.DEFINITIONS`) holds exactly these 23 plus 001's hidden test actions (FR-001). A test checks this file's tables against the registry: ids, categories, kinds, flags, setting keys, types, and defaults.

Settings (labels, choices, shown-when, checks) are detailed in [data-model.md](../data-model.md); the compact schema here is `key: type = default`, with `*` for required and `[when key=value]` for `shown_when`.

## Categories

In library order: `Files and Folders`, `Text`, `Internet`, `Apps and System`, `Utilities`, `Notifications and Dialogs`, `Flow Control`, `Variables`. These strings are the `category` values (001 FR-012).

## Definitions

Columns: **Accepts** (`input_optional` shown as "opt"), **Provides** (`None` = nothing), **Person** (`needs_person`, or `needs_person_when`), **Host** (`runs_on_host`), **SWR** (`can_show_when_run`), **Runs where** (research section), **Permission or portal**. Every definition has `version = 1` and `upgrades = {}`.

| # | id | name | category | Accepts | Provides | Person | Host | SWR | Runs where | Permission or portal |
|---|----|------|----------|---------|----------|--------|------|-----|------------|----------------------|
| 1 | `files.get-specified` | Get Specified Files | Files and Folders | `file` opt | `file` | no | no | yes | app (A12) | `--filesystem=home`, `/run/media`, `/var/mnt` |
| 2 | `files.get-folder-contents` | Get Folder Contents | Files and Folders | `file` | `file` | no | no | yes | app (A12) | same |
| 3 | `files.filter` | Filter Files | Files and Folders | `file` | `file` | no | no | yes | app (A12) | same |
| 4 | `files.copy` | Copy Files | Files and Folders | `file` | `file` | no | no | yes | app (A3) | same |
| 5 | `files.move` | Move Files | Files and Folders | `file` | `file` | no | no | yes | app (A3) | same |
| 6 | `files.rename` | Rename Files | Files and Folders | `file` | `file` | no | no | yes | app (A12) | same |
| 7 | `files.trash` | Move to Trash | Files and Folders | `file` | `None` | no | no | yes | app (A2) | same |
| 8 | `files.archive` | Create Archive | Files and Folders | `file` | `file` | no | no | yes | app (A4) | same |
| 9 | `text.new-file` | New Text File | Text | `text` opt | `file` | no | no | yes | app (A3) | same |
| 10 | `text.read-file` | Read Text File | Text | `file` | `text` | no | no | yes | app (A12) | same |
| 11 | `internet.open-url` | Open URL | Internet | `url` opt | `url` (passes input) | no | no | yes | in app: `gio open` (A6) | OpenURI portal |
| 12 | `internet.download` | Download URLs | Internet | `url` | `file` | no | no | yes | app (A5) | `--share=network`, home access |
| 13 | `apps.launch` | Launch Application | Apps and System | `any` opt | `any` (passes input) | no | yes | yes | host: `gtk-launch` (A7) | host bridge (001) |
| 14 | `apps.quit` | Quit Application | Apps and System | `any` opt | `any` (passes input) | no | yes | yes | host: `systemctl --user` (A8) | host bridge (001) |
| 15 | `utilities.shell-script` | Run Shell Script | Utilities | `text` opt | `text` | no | yes | yes | host, or in app (A11) | host bridge (001) |
| 16 | `dialogs.notification` | Display Notification | Notifications and Dialogs | `any` opt | `any` (passes input) | no | no | yes | in app: `bazzite-scheduler notify` (A10) | Notification portal |
| 17 | `dialogs.confirm` | Ask for Confirmation | Notifications and Dialogs | `any` opt | `any` (passes input) | yes | no | **no** | in app: `bazzite-scheduler ask` (A9) | window permissions (003) |
| 18 | `dialogs.ask-text` | Ask for Text | Notifications and Dialogs | `any` opt | `text` | yes | no | **no** | in app: `bazzite-scheduler ask` (A9) | window permissions (003) |
| 19 | `flow.pause` | Pause | Flow Control | `any` opt | `any` (passes input) | no | no | yes | app | none |
| 20 | `flow.loop` | Loop | Flow Control | `any` opt | `any` | when `repeat` = `ask` | no | yes | app; dialog in Ask mode (A9, A13) | window permissions (003) in Ask mode |
| 21 | `flow.run-workflow` | Run Workflow | Flow Control | `any` opt | `any` | no (the child may) | no | yes | app (A13) | none |
| 22 | `variables.set` | Set Value of Variable | Variables | `any` opt | `any` (passes input) | no | no | yes | app | none |
| 23 | `variables.get` | Get Value of Variable | Variables | `any` opt | `any` | no | no | yes | app | none |

`any` in Accepts means `frozenset({Kind.ANY})`. "Passes input" returns the input `ItemList` unchanged. Run Shell Script declares `runs_on_host = True` even when "Run on" is "Inside the app", so the review summary never under-reports.

## Settings schema (compact)

| # | Settings |
|---|----------|
| 1 | `items*: path_list = []` |
| 2 | `subfolders: switch = false`, `hidden: switch = false` |
| 3 | `match: choice(all, any) = all`, `rules*: file_rules = []` |
| 4, 5 | `destination*: folder = ""`, `if_exists: choice(keep_both, replace, skip, fail) = keep_both` |
| 6 | `mode: choice(add_text, replace_text, change_case, number) = add_text`, `text*: text = "" [when mode=add_text]`, `add_where: choice(before, after) = after [when mode=add_text]`, `find*: text = "" [when mode=replace_text]`, `replace_with: text = "" [when mode=replace_text]`, `match_case: switch = false [when mode=replace_text]`, `case: choice(lower, upper, title) = lower [when mode=change_case]`, `base_name*: text = "" [when mode=number]`, `start_at: number(int, min 0) = 1 [when mode=number]`, `digits: number(int, 1..9) = 2 [when mode=number]`, `number_where: choice(after, before) = after [when mode=number]`, `if_exists: choice(keep_both, skip, fail) = keep_both` |
| 7 | `permanently: switch = false` |
| 8 | `name*: text = "Archive"`, `save_in: choice(first_item_folder, folder) = first_item_folder`, `folder*: folder = "" [when save_in=folder]`, `if_exists: choice(keep_both, replace, skip, fail) = keep_both` |
| 9 | `file_name*: text = ""`, `save_in*: folder = "${documents_folder}"`, `if_exists: choice(keep_both, replace, append, skip, fail) = keep_both` |
| 10 | `output: choice(lines, file) = lines` |
| 11 | `addresses: text_list = []` |
| 12 | `save_in*: folder = "${downloads_folder}"`, `if_exists: choice(keep_both, replace, skip, fail) = keep_both` |
| 13 | `launch: choice(app, steam_game) = app`, `app*: app = "" [when launch=app]`, `open_files: switch = false [when launch=app]`, `steam_app_id*: text = "" [when launch=steam_game]` |
| 14 | `app*: app = ""`, `how: choice(ask, force) = ask`, `wait: number(int, 1..600, seconds) = 10` |
| 15 | `shell: choice(bash, sh, zsh, fish, python3) = bash`, `pass_input: choice(stdin, arguments) = stdin`, `run_on: choice(host, app) = host`, `script*: script = <bash stdin sample>` |
| 16 | `title: text = ""`, `message: text = ""` |
| 17 | `message*: text = ""`, `continue_label*: text = "Continue"`, `stop_label*: text = "Cancel"`, `default_answer: choice(stop, continue) = stop [when if_nobody_can_answer=use_default]` |
| 18 | `question*: text = ""`, `default_answer: text = ""`, `require_answer: switch = true`, `hide_typing: switch = false` |
| 19 | `wait: number(int, min 0) = 5`, `unit: choice(seconds, minutes, hours) = seconds` |
| 20 | `repeat: choice(times, ask) = times`, `times: number(int) = 2 [when repeat=times]`, `next_input: choice(results, original) = results`, `default_answer: choice(stop, continue) = stop [when repeat=ask]` |
| 21 | `workflow*: workflow = ""`, `give_items: choice(all, each) = all`, `output: choice(results, input) = results` |
| 22 | `variable*: variable = ""` |
| 23 | `variable*: variable = ""`, `add_to_input: switch = false` |

The registry adds `if_nobody_can_answer: choice(fail, use_default) = fail` to every definition with a person or Show when run (001).

## Touches (FR-024, 001 FR-072)

| # | Setting touches | `input_touch` |
|---|-----------------|---------------|
| 1 | `items`: path, read | none |
| 2, 3, 10 | none | path, read |
| 4 | `destination`: path, write | path, read |
| 5 | `destination`: path, write | path, move |
| 6 | none | path, move |
| 7 | none | path, move to trash; when `permanently` = `true`: delete permanently |
| 8 | `folder`: path, write | path, read |
| 9 | `save_in`: path, write | none |
| 11 | `addresses`: address | none |
| 12 | `save_in`: path, write | address |
| 13 | `app`: app; `steam_app_id`: app | none |
| 14 | `app`: app | none |
| 15 | `shell`: command; `script`: always listed with its text (001 Script type) | none |
| 21 | `workflow`: workflow | none |
| 16 to 20, 22, 23 | none | none |

## Host and in-app commands

Every value is one `argv` entry or one environment value (FR-017); the only shell text is constant.

| Action | Where | Program and arguments |
|--------|-------|-----------------------|
| Open URL | in app | `gio open <url>` |
| Launch Application (app) | host | `sh -c 'exec "$@" >/dev/null 2>&1' sh gtk-launch <app id> [<path>…]` |
| Launch Application (Steam game) | host | `sh -c 'exec "$@" >/dev/null 2>&1' sh gtk-launch steam steam://rungameid/<App ID>` |
| Quit Application | host | `systemctl --user list-units --type=scope,service --state=active --plain --no-legend -o json app-*`, then `systemctl --user kill --signal=<SIGTERM or SIGKILL> -- <unit>…`, then `systemctl --user is-active -- <unit>…` |
| Run Shell Script | host or in app | see research A11 table; env `BS_VAR_<name>` |
| Shell picker (`available_shells`) | host or in app | `sh -c 'for s do command -v -- "$s" >/dev/null && echo "$s"; done' sh bash sh zsh fish python3` |
| Display Notification | in app | `<python> -m bazzite_scheduler notify`, Notification JSON on stdin `{"id": "action-<run-id>-<index>", "title": <title>, "body": <message>}` (001 cli.md, research R22) |
| Ask for Confirmation, Ask for Text, Loop (Ask) | in app | `<python> -m bazzite_scheduler ask`, Question JSON on stdin, Answer JSON on stdout |

## Hidden command `bazzite-scheduler ask`

Internal; not in `--help`. Reads one Question JSON object from stdin ([data-model.md](../data-model.md), Question), shows the dialog, prints one Answer JSON object and a newline to stdout.

| Exit | Meaning |
|------|---------|
| 0 | Answered (Continue, OK, Cancel, Escape, or window closed); the Answer says which. |
| 2 | Bad Question JSON (a programming error). |
| 3 | No display could be opened. The action fails with "The question could not be shown on the desktop." |

## Errors (messages in the log and run record)

Raised as `ActionError` unless noted. Paths, apps, addresses, and variable names are quoted in the message.

| Case | Message |
|------|---------|
| Missing input or picked path | `"<path>" does not exist.` |
| Trash not usable | `"<path>" cannot be moved to the trash on this drive, so it was not deleted.` |
| Name exists, `fail` | `"<path>" already exists.` |
| Bad new name | `The new name for "<path>" is not allowed.` |
| Copy into itself | `"<folder>" cannot be copied into itself.` |
| Not https / bad redirect | `Only https:// addresses can be downloaded: "<address>".` |
| HTTP status | `"<address>" answered with status <n>.` |
| Scheme not allowed (Open URL) | `Only https, http, and steam addresses can be opened: "<address>".` |
| No desktop (Open URL) | `No desktop session is open, so the address cannot be opened.` |
| Host tool missing | the bridge's `ProgramNotFound` text, or `The program "gtk-launch" was not found on the host system.` |
| App not started | `The app "<name>" could not be started. It may no longer be installed.` |
| Steam not started | `Steam could not be started. Is Steam installed?` |
| App did not quit | `The app did not quit.` |
| Script failed | `The script ended with status <n>.` (last 20 stderr lines logged before it) |
| Read limits | `"<path>" is larger than 10 MB.` / `"<path>" is not UTF-8 text.` / `"<path>" is a folder.` |
| Workflow cycle / depth / missing / untrusted | `This workflow calls itself.` / `Workflows are nested more than 5 deep.` / `The workflow "<name or id>" no longer exists.` / `Review this workflow before running it.` |
| Variable empty | `The variable "<name>" has no value.` |
| Person cancelled | `StopRun("<button label> was chosen.")`, result `stopped` |
