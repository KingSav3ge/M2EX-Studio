"""Historical and custom battles, and multiplayer battle rules.

  * descr_battle.txt under data/world/maps/battle/<folder>/: a battle's
    factions, armies and units, checked against the mod's factions and units.
  * descr_custom_battle_categories.txt: the categories a custom or
    multiplayer battle can be played under (unit lists, limits, budgets),
    read as the M2EX/REX parser reads it, checked and edited.
  * What every multiplayer player must have the same: the engine compares a
    data certificate (the data folder, export_descr_unit.txt, the custom battle
    categories, water settings) before letting players into one battle.

Facts from the engine source (KingSav3ge/m2tw at 51f3291); written for this
project.
"""
