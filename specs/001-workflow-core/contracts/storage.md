# Contract: storage API

What 003's editor, the CLI, and 004 to 006 call to read and write app files. All modules are in `bazzite_scheduler.storage` and import no `gi`. Covers FR-004 to FR-011, FR-042 to FR-045, FR-054, FR-068. Decisions: research R7 to R11, R15, R21, R24. Added on request of 003 (store API as a contract), 004 and 006 (paths, write mode, owned files).

## Workflow store (`storage/workflows.py`)

```python
@dataclass(frozen=True)
class StoredWorkflow:
    id: str                             # from the file name
    workflow: Workflow | None           # None when the file cannot be loaded
    error: str | None                   # first problem, plain language (FR-004)
    modified: str | None                # the file's `modified` value

class WorkflowStore:
    def list(self) -> list[StoredWorkflow]          # every file in the workflows folder
    def load(self, id: str) -> Workflow             # validate, migrate, settings upgrades; raises WorkflowNotFound, WorkflowLoadError
    def save(self, workflow: Workflow) -> str       # atomic 0600 write; returns the saved `modified`; backup before the first migrated save (FR-006)
    def update_fields(self, id: str, *, trust: Trust | None = None, enabled: bool | None = None) -> str
                                                    # re-read, change only these fields and `modified`, write; returns `modified` (research R21)
    def delete(self, id: str) -> None               # workflow file and its run records folder (FR-011)
    def set_trust(self, id: str) -> str             # = update_fields(id, trust=TRUSTED) after a confirmed review (FR-056)
    def path(self, id: str) -> Path
    def import_bytes(self, data: bytes) -> Workflow # validate, new id if taken, trust untrusted, trigger.enabled false, save (FR-054)
    def export_bytes(self, id: str, registry: Registry) -> bytes   # secrets blanked (FR-058); the registry tells which Text settings are secret (analysis A6)
    def raw_bytes(self, id: str) -> bytes           # the file as is, for a rescue export of a file that cannot be loaded
```

Bytes, not paths, cross the import and export API because the file chooser portal may grant only the chosen file, so 003 reads and writes it with Gio.

Writers other than the editor (CLI trust confirmation, 004 `schedules remove-all`, 005 loop guard) change a stored workflow only through `update_fields` (research R21).

## Run record store (`storage/runs.py`)

```python
class RunRecordStore:
    def create(self, record: RunRecord) -> None     # at run start, ended and result null
    def finish(self, record: RunRecord) -> None     # completes the same file, then retention (100 per workflow)
    def list(self, workflow_id: str) -> list[RunRecord]   # newest first; an unfinished record of no active run reads as failed/interrupted
    def latest(self, workflow_id: str) -> RunRecord | None
```

## Paths (`storage/paths.py`)

```python
def data_home() -> Path               # $XDG_DATA_HOME/bazzite-scheduler (sandbox folder inside Flatpak)
def state_home() -> Path              # $XDG_STATE_HOME/bazzite-scheduler
def runtime_dir() -> Path             # research R10
def host_config_home() -> Path        # $HOST_XDG_CONFIG_HOME if set, else ~/.config under the real home (research R15)
def host_data_home() -> Path          # $HOST_XDG_DATA_HOME if set, else ~/.local/share under the real home (006)
def systemd_user_unit_dir() -> Path   # host_config_home() / "systemd/user" (004, 005)
```

## Atomic writes (`storage/atomic.py`)

```python
def write_atomic(path: Path, data: bytes, *, mode: int = 0o600) -> None   # research R9; 006 passes 0o700
def make_dir(path: Path) -> None                                          # mode 0o700
```

## Owned files outside the app's data (`storage/owned_files.py`)

One rule for systemd units (004, 005) and desktop entries (006), research R24.

```python
def marker_line(workflow_id: str) -> str
    # "# Managed by Bazzite Scheduler for workflow <id>. Do not edit: the app rewrites this file."
def owner_of(path: Path) -> str | None
    # workflow id when the path is an owned file: a regular file (os.lstat), marker on line 1
    # (line 2 after a "#!" line), id equal to the one in the name when the name carries one;
    # reads at most 64 KiB; None otherwise
```

The app never writes over or removes a symbolic link or a file for which `owner_of` returns None; callers report it instead.
