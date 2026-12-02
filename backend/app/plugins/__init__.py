"""Export/integration plugins registry.

A "plugin" is a self-contained post-save hook (push to GitHub, upload to a
classroom tool, email a parent, ...). Importing this package triggers every
plugin module's registration as a side effect — add a new plugin by adding
a module here and importing it below, nothing in the generation pipeline
needs to change.
"""

from . import github  # noqa: F401
from .base import Plugin, PluginResult, SavedArtifact, SettingsField  # noqa: F401
from .registry import all, get, register  # noqa: F401
