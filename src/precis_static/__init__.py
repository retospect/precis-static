"""Stateless tools for an assistant, as plugins of mcp-dispatch.

Each sub-package is one plugin and wraps a Python library, with no database,
no network and nothing kept between calls: ``calc`` (sympy, pint), ``time``
(the standard library), ``random`` (``secrets``) and ``chem`` (rdkit, an
optional extra). They were distilled from the kinds of the same names in
precis-mcp; what stayed there, and why, is in the README.
"""

__version__ = "0.1.0.dev0"
