"""Releases: a manifest of a mod's files, the difference between two versions,
a hotfix of only what changed, a clean release zip, and which changes need a
new campaign.

The rule TWEX applies (Ian's AWiTW rule, worked out from the files): a change a
saved game picks up can go in a hotfix players load their saves with; a change
the campaign took in when it started, or one that moves the records a save
refers to by number, needs a new campaign.

  * New campaign: anything under data/world/maps/campaign/ or
    data/world/maps/base/ (the campaign's start, its map, regions, events, win
    conditions), and records removed or reordered in export_descr_unit.txt,
    export_descr_buildings.txt, the traits and ancillaries, or
    descr_sm_factions.txt (saves refer to them by position: M2EX's save
    stream stores a building's record index, for one).
  * Save picks it up: values changed in those files with the records in the same
    order (and new records only at the end); text, models, textures, sounds,
    animations, UI, scripts, settings.

That rule is TWEX's reading of the engine and of modders' practice, not a test
in the game: try a saved game on the hotfix before release.

Written for this project.
"""
