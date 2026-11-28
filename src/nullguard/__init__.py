"""nullguard: catch null-after-``.get`` bugs before they reach production."""

from .checker import Finding, check_source

__version__ = "0.1.0"
__all__ = ["Finding", "check_source", "__version__"]
