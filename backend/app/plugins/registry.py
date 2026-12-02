from ..errors import E_UNKNOWN_PLUGIN, HarnessError
from .base import Plugin

_REGISTRY: dict[str, Plugin] = {}


def register(plugin: Plugin) -> None:
    _REGISTRY[plugin.id] = plugin


def get(plugin_id: str) -> Plugin:
    try:
        return _REGISTRY[plugin_id]
    except KeyError:
        raise HarnessError(E_UNKNOWN_PLUGIN, detail=plugin_id) from None


def all() -> list[Plugin]:
    return list(_REGISTRY.values())
