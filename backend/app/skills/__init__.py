"""Content-generation skills registry.

A "skill" is a self-contained generation recipe (prompt + sampling params +
how to finalize/edit the result) for one content type. Importing this
package triggers every skill module's registration as a side effect — add a
new skill by adding a module here and importing it below, nothing else
needs to change.
"""

from . import animatie, lectie, poveste, prezentare, quiz  # noqa: F401
from .base import EditResult, FinalizeResult, Skill  # noqa: F401
from .registry import all, get, register  # noqa: F401
