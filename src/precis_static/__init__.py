"""Stateless tools for an assistant, as plugins of mcp-dispatch.

Each sub-package provides a read-only plugin. The tools use local libraries,
packaged data, the clock, the server's zone or system randomness. They store
no user data. The README describes which parts stayed in precis-mcp.
"""

from ._refuse import BadInput, Unavailable

__all__ = ["BadInput", "Unavailable"]

__version__ = "0.2.0"
