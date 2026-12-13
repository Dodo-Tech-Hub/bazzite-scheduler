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
refuse_remote() {
    printf '%s\n' '{"id": "not-local", "title": "Bazzite Scheduler", "body": "Quick Actions work only on files on this computer."}' |
        flatpak run --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler notify
    exit 0
}
refuse_selection() {
    printf '%s\n' '{"id": "invalid-selection", "title": "Bazzite Scheduler", "body": "Files could not pass the selection safely. Nothing ran."}' |
        flatpak run --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler notify
    exit 0
}
# GVFS can give remote items local-looking paths. Check every encoded URI before using any path.
set -f
IFS='
'
for uri in ${NAUTILUS_SCRIPT_SELECTED_URIS:-}; do
    case $uri in
        file:///*) ;;
        *) refuse_remote ;;
    esac
done
case ${NAUTILUS_SCRIPT_SELECTED_URIS:-} in
    *%25*)
        # Files can expand percent codes in arguments. Recover names from the encoded selection.
        count=$#
        set -- $NAUTILUS_SCRIPT_SELECTED_URIS
        [ "$#" -eq "$count" ] || refuse_selection ;;
    *)
        if [ "$#" -eq 0 ] && [ -n "${NAUTILUS_SCRIPT_SELECTED_URIS:-}" ]; then
            refuse_remote
        fi
        for arg do
            case $arg in
                '') refuse_selection ;;
                /*) ;;
                *) arg=$PWD/$arg ;;
            esac
            set -- "$@" "$arg"
            shift
        done ;;
esac
exec flatpak run --command=bazzite-scheduler io.github.dodotechhub.bazzitescheduler run --trigger "Quick Action (Files)" {workflow_id} -- "$@"
```

## Behavior

| Nautilus gives | Script does |
|----------------|-------------|
| local selection, relative names | turns each into `$PWD/<name>` and runs the workflow with them, in order |
| local selection, absolute names (search, Recent, Starred) | passes them unchanged |
| encoded selection contains `%25` | checks the count and local URI prefixes, then passes one encoded URI per argument after `--` for strict decoding in the runner |
| any non-local URI, even with a GVFS path, or a nonempty URI list without arguments | shows the local-files-only notification through the app's hidden `notify` command (001 research R22), starts no run |
| empty selection (no arguments, no URIs) | runs the workflow with no items; the run fails with "Nothing was selected" (FR-033) |

## Guarantees

- Rebuilding `"$@"` preserves ordinary filenames as separate arguments. Locality checks and recovery split only encoded URIs at literal newlines with pathname expansion disabled. An embedded newline remains `%0A` until decoding.
- A name starting with `-` becomes an absolute path starting with `/` and is also after `--` (FR-050).
- Never parse `NAUTILUS_SCRIPT_SELECTED_FILE_PATHS`. The Files trigger decodes each recovery URI exactly once and rejects remote authorities, encoded separators, NULs, malformed escapes, invalid UTF-8, and empty or relative path components (FR-050).
- Line 2 is the shared owned-file marker (001 research R24): line 1 is `#!`. The notification JSON is constant text.
- A unit test runs the rendered script with `sh` and a fake `flatpak` first in `PATH` that writes its arguments NUL-separated, for the SC-003 hostile name set, from a working folder whose own name is hostile.
