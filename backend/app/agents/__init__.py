"""Agents package — exports base classes and concrete agent implementations."""
from app.agents.base import BaseAgent, TaskEnvelope, TaskResult

# ---------------------------------------------------------------------------
# Concrete agent imports
# Each agent lives in its own module.  Lazy imports with graceful fallback
# mean the package can be loaded even when a particular agent module is not
# yet implemented or has unmet optional dependencies.
# ---------------------------------------------------------------------------

_AGENT_MODULES = {
    "TeachingAgent": "app.agents.teaching",
    "NotetakingAgent": "app.agents.notetaking",
    "AnalyticsAgent": "app.agents.analytics",
}

__all__ = [
    "BaseAgent",
    "TaskEnvelope",
    "TaskResult",
    "TeachingAgent",
    "NotetakingAgent",
    "AnalyticsAgent",
]


def __getattr__(name: str):
    """Lazy-load agent classes on first access.

    Uses PEP-562 module-level ``__getattr__`` so that ``from app.agents
    import TeachingAgent`` works even if the teaching module hasn't been
    imported yet, and surfaces a clear error when a module is missing.
    """
    if name in _AGENT_MODULES:
        module_path = _AGENT_MODULES[name]
        try:
            module = __import__(module_path, fromlist=[name])
            cls = getattr(module, name)
            # Cache on the module so the import only happens once.
            globals()[name] = cls
            return cls
        except ImportError as exc:
            raise ImportError(
                f"Cannot import {name} from {module_path!r}. "
                f"Ensure the module exists and all dependencies are installed. "
                f"Original error: {exc}"
            ) from exc
        except AttributeError as exc:
            raise ImportError(
                f"Module {module_path!r} was loaded but does not export {name!r}. "
                f"Original error: {exc}"
            ) from exc

    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
