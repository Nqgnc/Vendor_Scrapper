"""Compatibility launcher for tools.login_account."""
import asyncio
import sys
from pathlib import Path

# File-based loaders do not add the launcher's directory to sys.path.
_root = str(Path(__file__).resolve().parent)
_add_root = _root not in sys.path
if _add_root:
    sys.path.insert(0, _root)
try:
    from tools import login_account as implementation
finally:
    if _add_root:
        sys.path.remove(_root)


def __getattr__(name):
    """Forward lookups on the wrapper retained by module_from_spec callers."""
    return getattr(implementation, name)


if __name__ == "__main__":
    asyncio.run(implementation.main())
elif __name__ in sys.modules:
    sys.modules[__name__] = implementation
