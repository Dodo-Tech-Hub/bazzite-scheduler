"""Each Folder change invocation owns its own scan state."""

from bazzite_scheduler.engine.model import Trigger
from bazzite_scheduler.triggers import TRIGGER_HOOKS
from bazzite_scheduler.triggers.folder_run import FolderRunHooks


def test_folder_hook_factory_returns_fresh_instances() -> None:
    factory = TRIGGER_HOOKS[Trigger.FOLDER_CHANGE]
    hooks = factory()
    assert isinstance(hooks, FolderRunHooks)
    assert factory() is not hooks
