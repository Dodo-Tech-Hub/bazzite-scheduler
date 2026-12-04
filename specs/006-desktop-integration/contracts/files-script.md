# Contract: GNOME Files (Nautilus) script

One file per trusted Quick Action with Files selected. Decisions: [research.md](../research.md) D2, D4.

- Path: `<host data>/nautilus/scripts/<menu name>` (menu name cleaned and made unique, research D2)
- Mode: `0700` (Nautilus lists only executable scripts)
- Encoding: UTF-8, `\n` line ends, final newline
- Runs on the host, started by Nautilus, with the selected items as arguments (relative to the shown folder or absolute) and the shown folder as working folder

## Template

The text is constant except `{workflow_id}`. The menu name appears only in the file name, never in the content.

```sh
#!/bin/sh
# Managed by Bazzite Scheduler for workflow {workflow_id}. Do not edit: the app rewrites this file.
if [ "$#" -eq 0 ] && [ -n "${NAUTILUS_SCRIPT_SELECTED_URIS:-}" ]; then
    printf '%s\n' '{"id": "not-local", "title": "Bazzite Scheduler", "body": "Quick Actions work only on files on this computer."}' |
        flatpak run --command=bazzite-scheduler io.github.Dodo_Tech_Hub.BazziteScheduler notify
    exit 0
fi
for arg do
    case $arg in
        /*) ;;
        *) arg=$PWD/$arg ;;
    esac
    set -- "$@" "$arg"
    shift
done
exec flatpak run --command=bazzite-scheduler io.github.Dodo_Tech_Hub.BazziteScheduler run --trigger "Quick Action (Files)" {workflow_id} -- "$@"
```

## Behavior

| Nautilus gives | Script does |
|----------------|-------------|
| local selection, relative names | turns each into `$PWD/<name>` and runs the workflow with them, in order |
| local selection, absolute names (search, Recent, Starred) | passes them unchanged |
| any non-local item (no arguments, `NAUTILUS_SCRIPT_SELECTED_URIS` set) | shows the fixed notification through the app's hidden `notify` command (001 research R22, the one notification path), starts no run |
| empty selection (no arguments, no URIs) | runs the workflow with no items; the run fails with "Nothing was selected" (FR-033) |

## Guarantees

- The `for` list is expanded once, so rebuilding `"$@"` inside the loop keeps the order and every argument as one word; no argument is ever evaluated, split, or globbed (all expansions are quoted, or are assignments and `case` words, which are not split).
- A name starting with `-` becomes an absolute path starting with `/` and is also after `--` (FR-050).
- `NAUTILUS_SCRIPT_SELECTED_FILE_PATHS` and the content of `NAUTILUS_SCRIPT_SELECTED_URIS` are never read (FR-050).
- Line 2 is the shared owned-file marker (001 research R24): line 1 is `#!`. The notification JSON is constant text.
- A unit test runs the rendered script with `sh` and a fake `flatpak` first in `PATH` that writes its arguments NUL-separated, for the SC-003 hostile name set, from a working folder whose own name is hostile.
