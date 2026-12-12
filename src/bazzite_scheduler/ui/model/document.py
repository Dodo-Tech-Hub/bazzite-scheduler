"""The open workflow, its undo history, and its edits (data-model: WorkflowDocument)."""

import copy
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Literal, Protocol

from bazzite_scheduler.engine.model import (
    Action,
    SettingValue,
    TriggerSettings,
    Trust,
    Variable,
    Workflow,
    WorkflowType,
)
from bazzite_scheduler.engine.registry import Registry
from bazzite_scheduler.engine.variables import BUILTINS, NAME_PATTERN
from bazzite_scheduler.storage.workflows import (
    WorkflowLoadError,
    WorkflowNotFound,
    WorkflowStore,
)
from bazzite_scheduler.triggers import probes
from bazzite_scheduler.triggers.event_model import (
    AutomaticOptions,
    default_event_settings,
    serialize_event_settings,
    serialize_options,
)
from bazzite_scheduler.triggers.schedule import default_schedule, serialize_schedule

UNTITLED = "Untitled Workflow"
MAX_NAME = 100
_AUTOMATIC_TYPES = {
    WorkflowType.SCHEDULED,
    WorkflowType.EVENT,
    WorkflowType.FOLDER_ACTION,
}
_AUTOMATIC_FIELDS = ("conditions", "ask_before_running", "notify_when_run")

MergeKey = tuple[str, ...]


class Edit(Protocol):
    """One change to a workflow: pure, so it can be tested without a window."""

    @property
    def merge_key(self) -> MergeKey | None: ...

    def apply(self, workflow: Workflow, registry: Registry) -> Workflow: ...


def _new_id() -> str:
    return str(uuid.uuid4())


@dataclass(frozen=True)
class AddAction:
    """Insert a new action with the definition's defaults (FR-023)."""

    definition_id: str
    index: int
    action_id: str = field(default_factory=_new_id)

    @property
    def merge_key(self) -> MergeKey | None:
        return None

    def apply(self, workflow: Workflow, registry: Registry) -> Workflow:
        definition = registry.get(self.definition_id)
        if definition is None:
            raise ValueError(f"There is no action {self.definition_id}.")
        # The registry already added its own settings (if_nobody_can_answer) to the definition.
        settings = {f.key: copy.deepcopy(f.default) for f in definition.settings}
        action = Action(
            id=self.action_id,
            definition=definition.id,
            settings=settings,
            definition_version=definition.version,
        )
        at = max(0, min(self.index, len(workflow.actions)))
        actions = (*workflow.actions[:at], action, *workflow.actions[at:])
        return replace(workflow, actions=actions)


@dataclass(frozen=True)
class SetSetting:
    """Set one setting of one action (FR-031).

    `text_like` is true for fields typed key by key; those edits merge into one undo step.
    """

    action_id: str
    key: str
    value: SettingValue
    text_like: bool = False

    @property
    def merge_key(self) -> MergeKey | None:
        if not self.text_like:
            return None
        return ("setting", self.action_id, self.key)

    def apply(self, workflow: Workflow, registry: Registry) -> Workflow:
        if all(a.id != self.action_id for a in workflow.actions):
            raise ValueError(f"There is no action {self.action_id} in this workflow.")
        actions = tuple(
            replace(a, settings={**a.settings, self.key: copy.deepcopy(self.value)})
            if a.id == self.action_id
            else a
            for a in workflow.actions
        )
        return replace(workflow, actions=actions)


Switch = Literal["disabled", "ignore_input", "show_when_run"]
SWITCHES: tuple[Switch, ...] = ("disabled", "ignore_input", "show_when_run")


@dataclass(frozen=True)
class SetSwitch:
    """Turn one of the three card switches on or off (FR-034, FR-035); never merged."""

    action_id: str
    switch: Switch
    value: bool

    @property
    def merge_key(self) -> MergeKey | None:
        return None

    def apply(self, workflow: Workflow, registry: Registry) -> Workflow:
        if self.switch not in SWITCHES:
            raise ValueError(f"There is no switch {self.switch}.")
        if all(a.id != self.action_id for a in workflow.actions):
            raise ValueError(f"There is no action {self.action_id} in this workflow.")
        actions = tuple(
            self._set(a) if a.id == self.action_id else a for a in workflow.actions
        )
        return replace(workflow, actions=actions)

    def _set(self, action: Action) -> Action:
        match self.switch:
            case "disabled":
                return replace(action, disabled=self.value)
            case "ignore_input":
                return replace(action, ignore_input=self.value)
            case "show_when_run":
                return replace(action, show_when_run=self.value)


def _index_of(workflow: Workflow, action_id: str) -> int:
    for index, action in enumerate(workflow.actions):
        if action.id == action_id:
            return index
    raise ValueError(f"There is no action {action_id} in this workflow.")


@dataclass(frozen=True)
class RemoveAction:
    """Take one action out of the workflow (FR-039); never merged."""

    action_id: str

    @property
    def merge_key(self) -> MergeKey | None:
        return None

    def apply(self, workflow: Workflow, registry: Registry) -> Workflow:
        at = _index_of(workflow, self.action_id)
        return replace(
            workflow, actions=(*workflow.actions[:at], *workflow.actions[at + 1 :])
        )


@dataclass(frozen=True)
class MoveAction:
    """Put one action at `index` of the resulting list; past the ends means first or last (FR-035, FR-037)."""

    action_id: str
    index: int

    @property
    def merge_key(self) -> MergeKey | None:
        return None

    def apply(self, workflow: Workflow, registry: Registry) -> Workflow:
        at = _index_of(workflow, self.action_id)
        action = workflow.actions[at]
        rest = [*workflow.actions[:at], *workflow.actions[at + 1 :]]
        target = max(0, min(self.index, len(rest)))
        rest.insert(target, action)
        return replace(workflow, actions=tuple(rest))


@dataclass(frozen=True)
class DuplicateAction:
    """Insert a copy with a new id below the original, with the same settings and switches (FR-036)."""

    action_id: str
    new_id: str = field(default_factory=_new_id)

    @property
    def merge_key(self) -> MergeKey | None:
        return None

    def apply(self, workflow: Workflow, registry: Registry) -> Workflow:
        at = _index_of(workflow, self.action_id)
        original = workflow.actions[at]
        settings = {k: copy.deepcopy(v) for k, v in original.settings.items()}
        copied = replace(original, id=self.new_id, settings=settings)
        actions = (*workflow.actions[: at + 1], copied, *workflow.actions[at + 1 :])
        return replace(workflow, actions=actions)


@dataclass(frozen=True)
class RenameAction:
    """Give one card a custom title; an empty title clears it, and at most 100 characters are kept (US4.3)."""

    action_id: str
    title: str

    @property
    def merge_key(self) -> MergeKey | None:
        return ("title", self.action_id)

    def apply(self, workflow: Workflow, registry: Registry) -> Workflow:
        _index_of(workflow, self.action_id)
        title = self.title.strip()[:MAX_NAME].strip() or None
        actions = tuple(
            replace(a, title=title) if a.id == self.action_id else a
            for a in workflow.actions
        )
        return replace(workflow, actions=actions)


@dataclass(frozen=True)
class RenameWorkflow:
    """Set the workflow name: trimmed, blank means "Untitled Workflow", at most 100 characters (FR-015)."""

    name: str

    @property
    def merge_key(self) -> MergeKey | None:
        return ("name",)

    def apply(self, workflow: Workflow, registry: Registry) -> Workflow:
        name = self.name.strip()[:MAX_NAME].strip() or UNTITLED
        return replace(workflow, name=name)


@dataclass(frozen=True)
class ChangeType:
    """Replace the workflow type and its trigger settings (004 FR-035)."""

    type: WorkflowType

    @property
    def merge_key(self) -> MergeKey | None:
        return None

    def apply(self, workflow: Workflow, registry: Registry) -> Workflow:
        if self.type is workflow.type:
            return workflow
        trigger = trigger_defaults(self.type, workflow.trust)
        if workflow.type in _AUTOMATIC_TYPES and self.type in _AUTOMATIC_TYPES:
            shared = {
                name: workflow.trigger.extra[name]
                for name in _AUTOMATIC_FIELDS
                if name in workflow.trigger.extra
            }
            trigger = replace(trigger, extra={**trigger.extra, **shared})
        return replace(workflow, type=self.type, trigger=trigger)


def trigger_defaults(workflow_type: WorkflowType, trust: Trust) -> TriggerSettings:
    if workflow_type is WorkflowType.SCHEDULED:
        return TriggerSettings(
            enabled=trust is Trust.TRUSTED,
            notify_on_failure=True,
            schedule=serialize_schedule(default_schedule()),
        )
    if workflow_type is WorkflowType.EVENT:
        settings = default_event_settings(probes.capabilities())
        return TriggerSettings(
            enabled=trust is Trust.TRUSTED,
            notify_on_failure=True,
            extra={
                **serialize_options(AutomaticOptions()),
                "event": serialize_event_settings(settings),
            },
        )
    if workflow_type is WorkflowType.FOLDER_ACTION:
        return TriggerSettings(enabled=False, notify_on_failure=True)
    return TriggerSettings()


@dataclass(frozen=True)
class SetTriggerSettings:
    trigger: TriggerSettings

    @property
    def merge_key(self) -> MergeKey | None:
        return None

    def apply(self, workflow: Workflow, registry: Registry) -> Workflow:
        return replace(workflow, trigger=self.trigger)


NAME_RULE = "Use letters, digits, and underscores, starting with a letter (at most 64 characters)."


def check_variable_name(
    workflow: Workflow, name: str, *, replacing: str | None = None
) -> None:
    """Raise ValueError with a plain message unless `name` can be a new variable name (001 Variable.name)."""
    if not NAME_PATTERN.match(name):
        raise ValueError(f'"{name}" is not a valid variable name. {NAME_RULE}')
    if name in BUILTINS:
        raise ValueError(f'"{name}" is the name of a built-in variable.')
    if name != replacing and any(v.name == name for v in workflow.variables):
        raise ValueError(f'There is already a variable named "{name}".')


def _variable_at(workflow: Workflow, name: str) -> int:
    for index, variable in enumerate(workflow.variables):
        if variable.name == name:
            return index
    raise ValueError(f'There is no variable named "{name}".')


def _with_variable(workflow: Workflow, index: int, variable: Variable) -> Workflow:
    variables = (
        *workflow.variables[:index],
        variable,
        *workflow.variables[index + 1 :],
    )
    return replace(workflow, variables=variables)


@dataclass(frozen=True)
class AddVariable:
    """Append a variable; the name must be valid, unique, and not a built-in (FR-047)."""

    name: str
    value: str = ""
    secret: bool = False

    @property
    def merge_key(self) -> MergeKey | None:
        return None

    def apply(self, workflow: Workflow, registry: Registry) -> Workflow:
        check_variable_name(workflow, self.name)
        added = Variable(self.name, self.value, self.secret)
        return replace(workflow, variables=(*workflow.variables, added))


@dataclass(frozen=True)
class RemoveVariable:
    """Remove a variable; cards that use it then warn (FR-047)."""

    name: str

    @property
    def merge_key(self) -> MergeKey | None:
        return None

    def apply(self, workflow: Workflow, registry: Registry) -> Workflow:
        at = _variable_at(workflow, self.name)
        return replace(
            workflow,
            variables=(*workflow.variables[:at], *workflow.variables[at + 1 :]),
        )


@dataclass(frozen=True)
class RenameVariable:
    """Change a variable's name; `${old}` in settings is not rewritten, those cards warn (FR-047)."""

    old: str
    new: str

    @property
    def merge_key(self) -> MergeKey | None:
        return ("var-name", self.old)

    def apply(self, workflow: Workflow, registry: Registry) -> Workflow:
        at = _variable_at(workflow, self.old)
        check_variable_name(workflow, self.new, replacing=self.old)
        return _with_variable(
            workflow, at, replace(workflow.variables[at], name=self.new)
        )


@dataclass(frozen=True)
class SetVariableValue:
    """Set the value a variable has at the start of a run; typing merges into one undo step."""

    name: str
    value: str

    @property
    def merge_key(self) -> MergeKey | None:
        return ("var-value", self.name)

    def apply(self, workflow: Workflow, registry: Registry) -> Workflow:
        at = _variable_at(workflow, self.name)
        return _with_variable(
            workflow, at, replace(workflow.variables[at], value=self.value)
        )


@dataclass(frozen=True)
class SetVariableSecret:
    """Mark a variable secret or not; never merged."""

    name: str
    secret: bool

    @property
    def merge_key(self) -> MergeKey | None:
        return None

    def apply(self, workflow: Workflow, registry: Registry) -> Workflow:
        at = _variable_at(workflow, self.name)
        return _with_variable(
            workflow, at, replace(workflow.variables[at], secret=self.secret)
        )


class WorkflowDocument:
    """The workflow being edited, with undo, redo, and the state of its last save."""

    def __init__(self, workflow: Workflow, registry: Registry) -> None:
        self.registry = registry
        self.workflow = workflow
        self.past: list[Workflow] = []
        self.future: list[Workflow] = []
        self.merge_key: MergeKey | None = None
        self.dirty = False
        self.saved_modified = workflow.modified
        self.saved = workflow
        self.save_error: str | None = None
        self.read_only = False
        self._subscribers: list[Callable[[], None]] = []
        self._edit_subscribers: list[Callable[[], None]] = []

    @property
    def can_undo(self) -> bool:
        return bool(self.past)

    @property
    def can_redo(self) -> bool:
        return bool(self.future)

    def subscribe(self, callback: Callable[[], None]) -> Callable[[], None]:
        """Call `callback` after every change; the returned function unsubscribes."""
        self._subscribers.append(callback)

        def unsubscribe() -> None:
            if callback in self._subscribers:
                self._subscribers.remove(callback)

        return unsubscribe

    def subscribe_edits(self, callback: Callable[[], None]) -> Callable[[], None]:
        """Call `callback` only when the workflow content changes (edit, undo, redo), not on saves."""
        self._edit_subscribers.append(callback)

        def unsubscribe() -> None:
            if callback in self._edit_subscribers:
                self._edit_subscribers.remove(callback)

        return unsubscribe

    def _notify(self) -> None:
        for callback in list(self._subscribers):
            callback()

    def _notify_edit(self) -> None:
        for callback in list(self._edit_subscribers):
            callback()
        self._notify()

    def set_read_only(self, read_only: bool) -> None:
        """An editor run holds the canvas (FR-051); subscribers hear about it so widgets can lock."""
        if self.read_only != read_only:
            self.read_only = read_only
            self._notify()

    def apply(self, edit: Edit) -> bool:
        """Apply an edit; False when refused because a run holds the canvas (read only)."""
        if self.read_only:
            return False
        changed = edit.apply(self.workflow, self.registry)
        if changed == self.workflow:
            return True
        key = edit.merge_key
        if key is None or key != self.merge_key or not self.past:
            self.past.append(self.workflow)
        self.future.clear()
        self.merge_key = key
        self.workflow = changed
        self.dirty = True
        self._notify_edit()
        return True

    def undo(self) -> None:
        if self.read_only or not self.past:
            return
        self.future.append(self.workflow)
        self.workflow = self.past.pop()
        self.merge_key = None
        self.dirty = True
        self._notify_edit()

    def redo(self) -> None:
        if self.read_only or not self.future:
            return
        self.past.append(self.workflow)
        self.workflow = self.future.pop()
        self.merge_key = None
        self.dirty = True
        self._notify_edit()

    def clear_history(self) -> None:
        """Forget every undo and redo step (the workflow was trusted, so earlier content must not come back)."""
        self.past.clear()
        self.future.clear()
        self.merge_key = None
        self._notify()

    def end_merge(self) -> None:
        """The next edit starts a new undo step (focus left the field, or one second of rest)."""
        self.merge_key = None

    def mark_saved(self, modified: str) -> None:
        self.saved_modified = modified
        self.saved = replace(self.workflow, modified=modified)
        self.dirty = False
        self.save_error = None
        self._notify()

    def save(self, store: WorkflowStore, sync: Callable[[str], None]) -> bool:
        """Save pending edits, preserving trust and schedule switches changed on disk."""
        if not self.dirty:
            return self.save_error is None
        workflow_id = self.workflow.id
        try:
            try:
                on_disk = store.load(workflow_id)
            except WorkflowLoadError, WorkflowNotFound:
                pass
            else:
                if on_disk.modified != self.saved_modified:
                    self.merge_external(on_disk)
            modified = store.save(self.workflow)
        except (OSError, ValueError) as error:
            self.mark_save_failed(str(getattr(error, "strerror", None) or error))
            return False
        self.mark_saved(modified)
        sync(workflow_id)
        return True

    def mark_save_failed(self, reason: str) -> None:
        self.save_error = reason
        self._notify()

    def reload(self, workflow: Workflow) -> None:
        """Replace everything with the file's content; the history goes (research R9)."""
        self.workflow = workflow
        self.saved = workflow
        self.saved_modified = workflow.modified
        self.past.clear()
        self.future.clear()
        self.merge_key = None
        self.dirty = False
        self.save_error = None
        self._notify()

    def merge_external(self, on_disk: Workflow) -> None:
        """Take `trust` and `trigger.enabled` written by someone else (001 research R21).

        A value the user did not change since the last save is replaced by the one on disk, in the open workflow and in every undo snapshot, so a later save cannot write the old value back. A value the user changed stays; the file's value becomes the saved one.
        """
        old = self.saved

        def merged(workflow: Workflow) -> Workflow:
            trust = workflow.trust
            if trust == old.trust:
                trust = on_disk.trust
            enabled = workflow.trigger.enabled
            if enabled == old.trigger.enabled:
                enabled = on_disk.trigger.enabled
            trigger = replace(workflow.trigger, enabled=enabled)
            return replace(workflow, trust=trust, trigger=trigger)

        self.workflow = merged(self.workflow)
        self.past = [merged(w) for w in self.past]
        self.future = [merged(w) for w in self.future]
        self.saved = replace(
            old,
            trust=on_disk.trust,
            trigger=replace(old.trigger, enabled=on_disk.trigger.enabled),
            modified=on_disk.modified,
        )
        self.saved_modified = on_disk.modified
        self._notify()
