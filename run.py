"""Restaurant scraper CLI; preserve the run module for existing callers."""
import sys
from pathlib import Path

# File-based loaders do not add the launcher's directory to sys.path.
_root = str(Path(__file__).resolve().parent)
_add_root = _root not in sys.path
if _add_root:
    sys.path.insert(0, _root)
try:
    from restaurant import orchestrator
finally:
    if _add_root:
        sys.path.remove(_root)


def __getattr__(name):
    """Forward lookups on the wrapper retained by module_from_spec callers."""
    return getattr(orchestrator, name)


if __name__ == "__main__":
    orchestrator.main()
elif __name__ in sys.modules:
    sys.modules[__name__] = orchestrator
