"""DLVA Forge as an M2EX Studio plugin.

The Forge began as a hosted workbench (a board of work items, the faction
registry, validation records and bounded browser editors that export
changesets) with a Codex/Claude plugin around it; Studio stage 18 sent the
Studio's selection out to that plugin. This turns it round: the Forge runs
inside the Studio, as its plugin.

- **Board**: work items with area, status, priority and revision; one can
  hold the Studio selections it is about. A hosted Forge snapshot can be
  imported (read-only, dated); changes made here are listed for Codex to
  record in the hosted Forge.
- **Factions**: the registry index from the snapshot, searchable; the
  selected province's owner is offered as the search.
- **Validation**: test results someone ran, kept apart by check
  (offline, editor, compile, faction selection, campaign start, battle,
  movement / end turn, save / reload) on an exact commit.
- **Changesets**: the hosted Forge's native-file and region-map changesets
  checked and applied through the Studio's undo and reviewed save, and the
  Studio's painted region pixels exported as a Forge map changeset.
- **Handoff**: the Claude/Codex handoff entry and summary, ready to copy.

It reads and writes only its own workspace file beside the Studio settings,
and the mod only through the Studio's own save.
"""
from __future__ import annotations


def register(ctx) -> None:
    from .ui import ForgePlugin
    ctx.forge = ForgePlugin(ctx)
