# Campaign editors

Family trees, campaign rules, data files and settlements in bulk. Each is on the window's **Campaign editors** page, has a
`twex` command and MCP tools, and works through one function in `twex.campaign`. All of them change only the lines
concerned, show a plan first (`--save` writes), back up what they replace, and can be taken back with `twex undo MOD`.

Based on RMCE (Rome and Medieval Campaign Editor) by Pfadfinder (Adam) - https://github.com/Pfadfinder-Adam/Rome-and-Medieval-Campaign-Editor#rmce-origin-pfadfinder

Some ideas for the data forms come from Mylae's M2TW Mod Editor, https://m2tw-editor.base44.app (ideas only).
No code, text, layout or art of either is used.

Operations are JSON, on the command line or in a file given as `@ops.json`: one object, or a list of them. If one can't be
done, nothing is.

## Family trees: `twex family`

    twex family show MOD [--faction england]
    twex family edit MOD england '[{"op": "marry", "husband": "William", "wife": "Matilda"}]' --save

Reads and writes the `character`, `character_record` and `relative` lines of `descr_strat.txt`, for both games. `show`
lists what the game would drop or refuse: children out of order, too many of them, names missing from `descr_names.txt`,
ages that can't be. The limits are the mod's own where its settings change them.

| Operation | Fields |
|---|---|
| `set_age` | person, age |
| `set_role` | person, role: `leader`, `heir` or null |
| `set_portrait` | person, portrait (a folder of `ui/custom_portraits`) or null |
| `set_life` | person, alive, dead_for, past_leader |
| `rename` | person, name |
| `add_person` | name, sex, age, alive, dead_for, past_leader, father, husband |
| `remove_person` | person |
| `marry`, `unmarry` | husband and wife; person |
| `add_child`, `remove_child`, `sort_children` | father and child; child; father |

People on the map (with a tile) are added and removed with `twex strat edit` or on the Map page.

## Campaign rules: `twex rules`

    twex rules show MOD [--section family_tree] [--find heretic]
    twex rules set MOD family_tree.max_age=90 revolt.max_effective_turns=default --save

Medieval II's `descr_campaign_db.xml`: 272 settings with type, range, default and what they do. The meanings and ranges
were worked out from what the engine does with each value; where that didn't settle it, TWEX says **unknown**. `show` also
lists lines the engine passes over: a setting in the wrong section, with the wrong type (`float=` for a `uint=`), out of
range, or never read. Rome keeps such settings in `descr_ex.txt` (`twex ex`).

## Data forms: `twex forms`

    twex forms show MOD                          the forms this game has
    twex forms show MOD mounts                   its entries, and what is wrong in the file
    twex forms show MOD mounts "grey horse"      one entry, line by line
    twex forms edit MOD mounts '{"op": "set", "entry": "grey horse", "key": "mass", "value": 5}' --save

| Form | File | Games |
|---|---|---|
| `mercenaries` | `descr_mercenaries.txt` (campaign) | both |
| `rebels` | `descr_rebel_factions.txt` | both |
| `events` | `descr_events.txt` (campaign) | both |
| `religions` | `descr_religions.txt` | Medieval II |
| `cultures` | `descr_cultures.txt` | both |
| `mounts` | `descr_mount.txt` | both |
| `resources` | `descr_sm_resources.txt` | both |
| `names` | `descr_names.txt` | both |
| `guilds` | `export_descr_guilds.txt` (not its triggers) | Medieval II |
| `disasters` | `descr_disasters.txt` (campaign or maps/base) | both |

| Operation | Fields |
|---|---|
| `set` | entry, key, value; index for the second, third ... line with that key; part for one value on the line |
| `add_line`, `remove_line` | entry, key, value or index |
| `new` | name, and values (key: value, or a list of them) or copy_of |
| `rename`, `delete` | entry, name |
| `text` | entry, text: the whole entry as typed |

- **A line TWEX doesn't know is kept exactly as it is**, and shown as such.
- A value that isn't in a list TWEX knows is shown and kept too. The window's lists are read from the open mod's own files.
- A file that isn't there is said once, and what it would have settled isn't checked.
- A change that would give the file a new error is refused: a missing or late line, a word for a number, a unit that
  doesn't exist, riders without seats.
- An entry that other files still name can't be removed or renamed; the message says where it is used. TWEX looks in the
  files where the engine reads such names, not in scripts.
- `part` names the values TWEX shows: `cost` on a mercenary's line, `y (up)` on a seat. A null value takes an optional
  part of a unit line out.

Rome's `descr_beliefs.txt` has no form yet. The new text of a name, rebel or religion goes in the strings files as before.

## Settlements in bulk: `twex settlements`

    twex settlements show MOD --faction england --level town
    twex settlements edit MOD --faction england --kind city --without port \
        '[{"op": "building", "building": "barracks", "level": "town_watch"}, {"op": "add_units", "unit": "Peasants", "count": 2}]' --save

Filters: `--faction`, `--region`, `--level`, `--kind city|castle`, `--has BUILDING`, `--without BUILDING`, each as often as
needed; `--all` for every settlement. They are applied once, before the first operation.

| Operation | Fields |
|---|---|
| `building` | building, level: adds it or raises it; `lower: true` lets it go down |
| `remove_building` | building |
| `add_units` | unit, count, exp, armour, weapon_lvl |
| `remove_units` | unit (or every one), count (or all) |

Units join the army of a character standing on the settlement's tile. With nobody there they go in the settlement's own
`garrisoned_army` lines, which both engines read, so no captain is needed. An army on the map always keeps one unit.

A settlement that can't take a change is left as it was and named with the reason: too small for the building, a castle, a
unit its faction can't have, more than 20 units (`--army-size 40` for players on the larger armies).

A building's `requires` line is checked too, the way both engines read it (from the right: `a and b or c` is `a` and either
`b` or `c`). TWEX can tell factions, resources, hidden resources, religions and the settlement's other buildings from the
files. A settlement that fails is left alone, unless the operation says `"ignore_requires": true`. What depends on play (an
event counter, a governor, who is the player) can't be told from the files: the building goes in, and the settlement is
listed under `undecided` with what it depends on.

## Rename a faction: `twex faction rename`

    twex faction rename MOD england angevins --save

Changes the internal name in every file of the mod that means the faction: `descr_sm_factions.txt`, names, units,
buildings, campaigns, battles, victory conditions, traits, sounds, AI files, campaign scripts, Squirrel and Lua strings,
text keys and `battle_models.modeldb`. The pictures the game finds by the name (unit cards, menu symbols, captains) move
with it; those that only the game has are copied. The name players read stays.

A faction's name is often another word too: a town, part of a unit's name, an event counter. Those are left alone and
listed under `left` with file and line. Script tables that use the name as a bare key (`england = { ... }`) are listed
too, or changed with `--script-keys`. `slave` can't be renamed, and saves from before won't load.

## One emblem: `twex faction emblem`

    twex faction emblem MOD england lions.png --save

Puts one picture where the faction's old emblem is in the menu buttons (plain, greyed, lit, chosen), the big menu symbol,
the battle and loading symbols, the map banner and the two logos on the interface sheets, each at that file's size. A
square picture that is see-through around the emblem works best. `left` lists what wasn't written: DDS files, pictures
other factions share, and old pictures that are only a narrow strip (`--whole` fills those). Needs Pillow and NumPy.

## Join two regions: `twex regions merge`

    twex regions merge MOD Kent_Province Essex_Province --save

The first region's land goes to the second, which must touch it. Its settlement and names go, and it leaves the lists in
mercenary pools, victory conditions and the music file. Its port stays only if the other has none (`--drop-port` takes it
out anyway). Script lines that still name it are listed for you to change.

## Radar maps: `twex radar draw`

    twex radar draw MOD [--width 1600] [--no-borders] --save

Draws `radar_map1.tga` and `radar_map2.tga` from `map_regions.tga`, each region in its owner's `primary_colour` at the
start; regions without an owner are grey. The game stretches the picture over the radar, so any width works; without
one, the size stays as it is.

## Effects text: `twex effects write`

    twex effects write MOD traits [--name GoodCommander] [--overwrite] --save

The game shows only the text under `EffectsDescription`, not the effects themselves. This writes that text from the
`Effect` lines (`Command 2` and `Law -1` give "+2 Command, -1 Law"), where it is missing or empty; `--overwrite` also
replaces what is there. The trait and ancillary forms (Edit menu of the Map page) have a button for one entry.

## Several campaigns: `twex campaigns`

    twex campaigns list MOD
    twex campaigns new MOD early_1100 --from imperial_campaign --title "The Year 1100" --save
    twex campaigns text MOD --campaign custom/early_1100 --faction england --title "England" --description "..." --save
    twex campaigns rename MOD custom/early_1100 start_1100 --save

The menu's campaign button starts `imperial_campaign`. Other campaigns show only when their folder is in
`data/world/maps/campaign/custom`, so that is where TWEX puts them. A copy has the first one's `descr_strat.txt`, script,
events and pictures, and texts under its own name. It uses the same map and region names until you give it a map of its
own. `--no-script` starts it with an empty `campaign_script.txt`.

`imperial_campaign` can't be renamed; change its title. After a rename, `left` lists script and `.cfg` lines with the old
name. TWEX's other tools take the new campaign as `--campaign custom/early_1100`.

## Unit list for unit cards: `twex portraits list`

    twex portraits list MOD --faction england --folder my_mod --out C:/cards/inputfile.txt

Writes the list that [Feral Interactive's unit card scene for Blender](https://github.com/FeralInteractive/medieval2-unitcards)
reads: a line per unit and faction, with the model and textures from `battle_models.modeldb`. The scene needs the models as
`<model>_lod0.dae` and the textures as `.dds`, in its `source_assets` folders. The pose is the first of each kind of unit
(1 on foot, 200 mounted, 500 engines, 600 ships). Mounts and engines are left as `/`: their names are the scene's own.

## Unit models in 3D: `twex models`

    twex models show MOD "Feudal Knights" --faction france --out knight.png --yaw -25 --pitch 8
    twex models cards MOD --faction england --save
    twex models mix MOD great_helm_axemen billmen --take dismounted_english_knights:Head --take varangian_guard:primaryactive0,shield0 --drop Helmet --weapons-from varangian_guard --faction england --out new.png

`show` draws a unit (its type or dictionary name) or a battle model in a faction's textures, standing in its skeleton's
ready pose or in the one `--pose` names, on its mount, with its weapon in hand. It lists the parts the model is made of;
`--part Head=2` or `--part shield0=none` chooses what is seen. The window's **Unit models** tab shows the same picture to turn
and zoom. No graphics card is needed. Poses come from the packed animations; without them the model stands as it was
made. Rome's `.cas` soldiers are drawn as they were made.

`cards` draws the unit cards (48x64, see-through) and info pictures (160x210, or the size the faction's others have) that
are missing, for every owner of every unit. `--unit` and `--faction` narrow it, `--overwrite` also replaces those that are
there, `--background` takes a colour or a picture for the info pictures. It stops after 300 pictures unless `--most` says
otherwise. A siege engine is drawn with its crew beside it. A ship is drawn from its faction's ship on the campaign map, as
battles have none; `--ship` names another model.

`mix` makes a new Medieval II battle model: the first model, with parts taken from others or left out. It writes a `.mesh`
for each distance, joins the models' textures into one sheet a side, and adds an entry to `battle_models.modeldb`. The
models must have the same body skeleton. It also draws the new model's sprites, which a battle shows far away
(`--no-sprites` keeps the first model's). **The result is not proven game-ready.** Nobody has seen it in a battle, and seams
between parts may show. Try it in a custom battle before you release it.
A weapon of another kind needs `--weapons-from`, the model whose skeletons and way of fighting the new one gets. To use
the model, name it in a unit's `soldier` and `armour_ug_models` lines.

    twex models mix MOD crested_knight feudal_knights --take C:/work/helm.ms3d:Helmet --skin C:/work/helm.png --out new.png

A part can also come from a Milkshape file (`.ms3d`). Its picture is the one the file names, if that lies beside it, or `--skin`.
The file must use the game's bones. It has one level of detail, so the part looks the same at every distance, and without a
normal map beside it the part has a flat one.

    twex models sprites MOD                              (which battle models name a sprite that isn't there)
    twex models sprites MOD --missing --save             (draw those)
    twex models sprites MOD "Feudal Knights" --faction france --out sheet.png --save

`sprites` draws the small flat pictures a battle shows instead of a far-away model: its walk, run, attack and other
movements from four sides, from the model's own clips. With a `.spr` file it shows what is in it. They look close to
the game's own beside each other, but none of them has been seen in a battle yet.

## The campaign map in 3D: `twex places map`

    twex places map MOD Venice --across 24 --out venice.png
    twex places map MOD --across 400 --colours owners --pitch 65 --out europe.png

Draws the map around a settlement or region, `port:NAME`, or a tile `x,y`: the ground from the map's heights, ground types
and climates, with rivers, borders, mountain rock, trees, roads with their bridges, and the models of the settlements, ports, forts,
watchtowers, resources and characters there at the start of the campaign. `--winter` shows the climates that have a winter in
theirs, and `--without trees` (or `mountains`, `roads`, `characters`) leaves something out. Wider than 130 tiles, places are pins. `--colours` also takes `regions` and `owners`, `--relief 3`
makes hills three times as high, `--only port` leaves the rest out. In the window, the **Map in 3D** tab shows it: drag to
move, right button to turn and tilt, wheel to go nearer, click a place to choose it.

It is not the game's picture. Which rock, trees, road and bridge models are used comes from the mod's files. Where each tree
stands, how the rock is turned and the line of a road are worked out by the game while it runs, so there TWEX's picture is
like the game's, not the same. TWEX draws without a graphics card, so a view that moves is coarse and sharpens when it stops.

## A model for one place: `twex places`

    twex places show MOD --kind port --find venice
    twex places set MOD Venice C:/models/san_marco.cas --size 1.2 --turn 90 --save
    twex places set MOD port:Venice data/models_strat/residences/my_port.cas --second data/models_strat/residences/my_dock.cas
    twex places set MOD scenery:210,96 C:/models/lighthouse.cas --save
    twex places clear MOD Venice --save
    twex places bridge MOD stone C:/models/rialto.cas --save

The game chooses these models by culture and level. `set` gives one place its own, whatever its level later: M2EX and REX
scripts can do that, so TWEX writes `twex_places.nut` into the mod, which sets the models each time the campaign map opens.
`--also` draws the model over the game's instead of in its place. A model from the disk, or one that is changed by `--size`,
`--turn`, `--lift` or `--picture`, is copied with its pictures to `data/models_strat/own`; `clear` takes the copy away again.
A model that moves can't be resized or turned. `show` lists the places, and says when a settlement no longer stands where
its model is.

Bridges have no such call. There is one model for each kind of road, `dirt`, `stone` and `highway`, for the whole map, and
`bridge` replaces it. For a single bridge, set scenery on its tile; the two are drawn together.

**Not proven in the game yet.** Look at the place on the campaign map, and in `system.log.txt` for lines that start with
`[TWEX PLACES]`. `twex models show MOD data/models_strat/....cas --out model.png` draws a campaign map model by itself.

## The size of the whole map: `twex mapsize`

    twex mapsize MOD --north 40 --east 100 --save      (open sea added at those sides)
    twex mapsize MOD --west -20 --save                  (tiles taken away; refused if a town, army or object stands there)
    twex mapsize MOD --times 1.5 --save                 (the same land on one and a half times as many tiles each way)

Every map layer, `map_heights.hgt` and `descr_terrain.txt` get the new size. In each campaign on this map, the coordinates in
`descr_strat.txt`, `descr_events.txt`, `descr_disasters.txt` and the campaign script's commands and conditions move with the
land, and so do historic battles, `custom_locations.txt` and TWEX's own models of places. On a finer map, a distance or
radius grows with it, rivers stay one tile wide and still reach the sea, and ports stay on the water's edge.

Squirrel and Lua scripts aren't changed, because they can work their coordinates out: the result lists the files to look at
under `left`. On a finer map everything is further apart in tiles, so armies take more turns to get anywhere unless you raise
`starting_action_points` in `descr_character.txt`; the coast keeps its old steps. After adding sides, draw the radar maps
again (`twex radar draw`). Saved games from before don't fit.

**Not proven in the game yet.** Start a new campaign after resizing, and try it on a copy first.

## The real world: `twex earth`

    twex earth fit MOD London=51.51,-0.13 Rome=41.90,12.50 Cairo=30.04,31.24 --save
    twex earth picture MOD europe.png --north 72 --south 20 --west -25 --east 60 --out over_the_map.png

`fit` works out where on Earth the map lies from two or more of its towns, and says how far each is from its true place, in
tiles and km. `--save` keeps the answer in `.twex/realworld.json`, where the Map page finds it. `picture` redraws a map
picture of your own, with known edges, so that it lies over the campaign map, with borders and towns on it. Add `--plain`
when its latitudes are evenly spaced; web maps are Mercator. A map in no regular
projection doesn't fit any box; then give the towns again with `--town London=51.51,-0.13` (as often as needed), and the
picture is bent to pass through them. Show it on the Map page with View > Tracing picture. Nothing
is downloaded.

## Try it in the game: `twex testpack kit`

    twex testpack kit C:/work/tests --base-data GAME --save
    twex testpack kit C:/work/tests --base-data GAME --only mixed-model --only larger-map --save

Some of these changes can only be proven in the game. This makes a small mod for each of them, from the game folder's own
unpacked data: a mixed battle model, a place with its own model, a renamed faction, two joined regions, a copied campaign and
a larger map. Each has a `WHAT-TO-LOOK-FOR.txt` with boxes to fill in. TWEX doesn't put them in the game or start it. They
hold the game's own files, so don't pass them on. The window has it on the **Test packs** page.

## Battle maps: `twex battles maps` and `twex iwte`

    twex battles maps MOD --base-data GAME [--all] [--match village]
    twex check MOD --base-data GAME --only battlemap

Medieval II only; reading only. A settlement, fort or building in battle is a set of files. The `.worldpkgdesc` says what it is
for (culture, type) and which `.world` it is. The `.world` names its `.worldterrain`, `.worldpathfinding`, `.worldvegetation` and
`.animinstances`, and the `.worldcollision` lies beside it. TWEX lists the sets, says which file is missing in the mod and the
game, and reports `.world` files nothing names, sets that are copies with the old contents, missing textures, and cultures without
maps of their own (`package_mapping` in `descr_cultures.txt` lends them another culture's).

    twex iwte status --exe C:/tools/IWTE_v26_08_A
    twex iwte view MOD settlements/north_european/settlements/village/north_european_village_a.world --out village.png
    twex iwte open MOD settlements/.../x.world --save
    twex iwte bring MOD --save

This part needs your own copy of IWTE, a separate program by wilddog and Makanyane, from
https://github.com/makanyane/IWTE or https://www.twcenter.net/resources/iwte.2741/. TWEX doesn't include or download it. It needs
version 25_02_beta_2 or newer. `view` lets IWTE turn the model into one TWEX can draw, in a scratch folder that is deleted again.
The window's **Battle maps** tab shows it to turn and zoom; a huge city takes about half a minute, and Stop ends it. `open`
copies the set to a scratch folder and starts IWTE's window with it. Save there in the same folder, over the copy or under another
name, then `bring` puts what changed into the mod as a plan, with a backup and undo, under the names the set had.

## Saves: `twex saves`

    twex saves info FILE.sav
    twex saves tool --folder C:/tools/m2sav
    twex saves show FILE.sav settlements --faction england
    twex saves compare OLD.sav NEW.sav
    twex saves edit FILE.sav EDITED.sav --edit "set-treasury england 50000" --edit 'set-age "Henry Plantagenet" 40 --alive' --save
    twex saves antitraits MOD

`info` and `list` read a save's header, and need nothing else. The rest needs your own copy of Med2 Save Parser (m2sav), a separate
program by Myarta / Grommit, from https://github.com/grommit/m2sav-release/releases. TWEX doesn't include or download it. It reads
saves of Medieval II and M2EX, not Rome's.

`show` takes `overview`, `problems`, `factions`, `characters`, `settlements`, `armies` or `diplomacy`, and gives the line of the mod's
files a thing comes from where there is one. If the save isn't in its mod's `saves` folder, name the mod with `--mod`; without the
mod's files many names are numbers.

`edit` never touches the save it starts from. The new save is made in a scratch folder first, and TWEX compares every value in it with
the old one and lists what differs. Only with `--save` is it written, to a new file. TWEX refuses a file that is there already and
any `saves` folder: copy it there yourself. All edits are made, or none. **No save edited this way has been loaded in the game yet.**

The check group `antitraits` runs with `twex check` when the program is there.

## Pictures and sounds

    twex texture change data/ui/units/england --scale 2 --save
    twex texture change knight_england.texture --swap "#A01010 #1030A0" --near 90 --out knight_france.texture --save
    twex texture change picture.png --to texture --width 1024 --height 1024 --fit crop --save
    twex sound trim data/sounds/music/battle.mp3 --start 12.5 --end -3 --save

`texture change` works on one picture or a folder of them: `.texture`, `.dds`, `.tga`, `.png`, `.jpg`. `--swap` gives everything
like the first colour the second, light and dark kept; raise `--near` when too little changes. `--tint`, `--hue`,
`--saturation`, `--brightness` and `--contrast` work on the whole picture. How see-through it is stays as it was. `sound trim`
cuts `.wav` and `.mp3`; an mp3 isn't encoded again, so nothing is lost. Without times it says how long the sound is. Fades need a
plain `.wav`. A sound the game plays from a pack has to be packed again. Both write over the file, with a backup, unless you
give `--out`.
