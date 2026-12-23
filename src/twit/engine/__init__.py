"""The engine track: the REX/M2EX source tree, building it, telling which
build is installed, and putting a build into a game folder safely.

The facts and the working order come from the M2TW Build Tool by
Warrior_Queen (https://github.com/unlimited-fun-ship-it/m2tw-build-tool) and
from the engine repository's own build.py and docs/HOW_COMPILE.md. The Build
Tool remains the full pipeline (Windows VM, provisioning, branches,
retention); this package is the part an assistant or a script needs to plan
and check that work, written anew in Python.
"""
