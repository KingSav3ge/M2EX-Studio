# M2EX Studio 2.0.0-stage22

An editor for Medieval II: Total War campaign maps on M2EX, written from the
ground up. It reads and writes the game's files with its own code - Python,
numpy, Pillow and Qt.

Stage 22 gives the plugin version the Campaign system: campaign settings and
faction lists, factions and diplomacy, characters and armies, and resources,
forts and watchtowers (15 more `studio_*` tools, 35 in all). Stage 21 is the plugin version of the Studio: `run.py --mcp` puts the
Studio's engine behind tools Claude or Codex can use (see *The Studio as a
plugin*). Stage 20 let the Forge inbox read the hosted Forge's own downloads. Stage 19
made the DLVA Forge part of the Studio: a plugin system, the Forge as
its first plugin, and a **Forge inbox** through which work Codex does in the
Forge comes straight into the Studio (see *The Forge*). Stage 18 added a
visible **Selection** panel: click a map tile, province,
campaign object or character to identify it and see its details. Stage 4 was
the first with everything 0.8.0 did. Stage 1 brought map files, provinces,
the campaign file, painting, undo
and saving; stage 2 Check map with its fixes and the Generate menu; stage 3
the Map menu (delete province, resize, bundle), campaign objects and
scattering, the Campaign tab and the real-world tools. Stage 4 adds whole-mod
checks and importing units and factions from another mod (what
`CampaignCompiler.ps1` and `Build-M2EXCompleteKingdoms.ps1` did), the
Characters tab (characters and factions in the campaign), mercenary, event
and terrain-texture checks, features from OpenStreetMap, rotated real-world
boxes, **New map and campaign**, and faster generators, saves, resizes and
Check map. M2EX Mod Studio 0.8.0 can stay installed next to it; nothing here
needs it.

## Starting it

Double-click **M2EX Studio.cmd**, then **File > Open mod...** and pick the mod
folder (the one with `data` inside; picking `data` itself also works). The
last mod opens again next time.

The launcher uses the library's `Runtime\python\python.exe` (or `python` on
PATH). Qt is taken from M2EX Mod Studio's `vendor` folder next door, so
nothing is downloaded or installed. `run.py --check "path\to\mod"` reports
Python, numpy, Pillow and Qt and reads the mod's map without opening a window.

## Files it changes, and how

- **Every map image is written back in the shape it came in**: same
  compression, row order, bit depth, alpha and footer. All 18 map images of
  the two test maps come back byte for byte when read and rewritten, so a
  save changes only the pixels that were painted.
- **Text files keep their own encoding and line endings**, and an edit
  changes only the lines it is about. descr_regions.txt, descr_strat.txt,
  the names file (UTF-16) and the lookup file all round-trip byte for byte.
- Only files that actually differ from the disk are saved. Painting
  something and undoing it saves nothing.
- **Review and save** lists each file and why before anything is written.
  Each file replaced is first copied to the mod's own
  `.m2ex-studio\history\<number>-<time>\before\` folder. When a map image or
  descr_regions.txt changes, the game's compiled `map.rwm` is moved into that
  backup so the game rebuilds it.
- **History > Undo selected save** puts every file back as it was before that
  save, after listing any file changed since (by a later save, the game or
  another tool). Undoing a save is itself a save in the history, so it can
  be undone too.
- History is kept inside each mod, so it travels with the mod. 0.8.0's
  history (in its own `config` folder) is separate and still works from 0.8.0.

## A new mod folder

**File > New mod folder...** creates a mod from scratch: the folder layout an
M2TW / M2EX mod keeps under `data` (78 folders: unit_models, ui/units and
ui/unit_info with their mercs folders, each culture's ui folders, sounds,
fmv, models_strat, text, world/maps/base, the imperial_campaign folder and
the rest) and the standard files with their proper names, in groups you
tick: factions, units, buildings and characters; campaign rules; battles and
effects; look, interface and world; sound and movies; advice and lookup
lists; text; the campaign and its map. Hover over a group to see its files.

Each file is, in this order: the mod you name to copy from's own file;
else the base game's own copy (with **Fill files from the base game**
ticked, from its data folder and then its packs; text the packs hold only
compiled, as `.txt.strings.bin`, is written out as the `.txt` a mod keeps);
else an empty placeholder (a comment line; a strings file in data/text is
UTF-16 with the `¬` line the game expects). The base game is used only when
the new mod goes into a game's mods folder. A blank all-sea
starter map of the size you choose lets the Studio open the new mod straight
away (paint it, use Generate, then make provinces), and `<name>.bat` /
`<name>.cfg` start it with M2EX from the game's mods folder.

An empty file is not a missing one: the game reads the mod's file instead of
its own, so an empty descr_sm_factions.txt means a game with no factions. The
review says how many placeholders there are; delete one you don't need and
the game uses its own copy again. Everything is one save inside the new
folder, so History can undo it, folders included.

## Painting

Turn on **Paint on the map**, choose a layer, a tool and a colour.

- **Tools:** brush, pencil, line, freehand shape, polygon, rectangle,
  ellipse, bucket, make sea, make land, pick colour, move settlement, move
  port, select area, paste. Keys: B N L F G R E K W D I S P M V; `[` and `]`
  change the brush size; Esc drops an unfinished shape, then leaves painting.
  Polygons close with a double-click or Enter. **Outline only** draws the edge
  of a shape instead of filling it.
- Left button paints; right or middle drag pans; the wheel zooms; Alt+click
  picks up the colour (or the height) under the pointer.
- **Every gesture is one undo step** - a whole drag, a shape, a bucket. The map
  redraws only the tiles that changed.
- **Settlement and port pixels are never painted over** by anything except
  the move tools; a stroke that crosses one leaves that tile alone on every
  layer.
- **Layers the game reads by colour** (regions, ground types, features, and
  climates when the mod declares them) only take colours that mean something
  there. A province is painted by name, so the colour written is exactly the
  one in descr_regions.txt.
- **Paint over** limits a stroke to everything, sea and unowned tiles, or
  tiles the colour of where the stroke starts. It applies to the bucket and
  make-sea tools too.
- **Fill what the stroke encloses** (brush, pencil, line): when a stroke closes
  a shape - by itself, with earlier strokes, or against tiles already that
  colour - the inside is painted in the same undo step. Only what this stroke
  shuts in is filled; lakes and enclaves that were already closed in are left
  alone. A freehand stroke that ends within **close gaps up to** tiles of its
  start is joined up first. On by default for regions, ground types and
  climates.
- **Make land where a province is painted over sea** (on by default): the sea
  tiles get a low grey height and fertile ground in the same step.
- **Heights:** the brush can set a height, raise, lower, smooth, flatten to
  where you start, or roughen. Each tile changes once per drag, land only,
  kept between 1 and 255, so a height brush never moves the coastline. Each
  action remembers its own strength.
- **Make sea** writes the map's own sea colours (measured from its sea tiles)
  to regions, heights and ground types together.
- **Move settlement / Move port:** select a province, then click one of its
  tiles. Refused on impassable or sea ground, on a river, crossing, source
  or volcano, on water (settlements), away from the sea (ports), or where the
  game's neighbour rules would hand the pixel to another province - with the
  reason.
- **New province...** declares a province everywhere the game needs it in one
  undo step: its record in descr_regions.txt (in the file's own style,
  `legion:` line included when the file uses them), both names in the names
  file and the lookup file, and a settlement for its starting owner in
  descr_strat.txt. It starts on an unused colour; then paint it and place its
  settlement. Undo takes it all back.
- **Recolour province...** repaints every tile of the selected province and
  changes its record's colour, in one undo step.
- **Select area / Copy / Paste:** drag a box, tick layers, Copy, then click
  where its top-left tile goes; flip it first if wanted. "Where the copy is
  sea, leave the map as it is" drops an island into the sea without a box of
  water round it. The copy survives opening another mod; there, provinces the
  map doesn't declare and colours outside a fixed table are skipped, and the
  status bar says how many.
- **Check provinces and rivers after each stroke** (on by default): warnings in
  the Problems tab and status bar, never refusals - a province left with no
  tiles, a province split into pieces, a settlement or port the stroke handed
  to another province, and on features the river rules (a tile joined only
  at a corner, a lone tile, a loop, four-way junction, no source).

## Signed heights (map_heights.hgt)

M2EX maps can carry their heights in `map_heights.hgt` instead of the grey
`map_heights.tga`: an 8-byte header (width, height as little-endian uint32)
and then one little-endian float32 per corner-grid point, rows from the
south edge, x fastest - sample (x, y) is at byte `8 + 4 * (width * y + x)`.
DLVA's grid is 6801 x 3081 for its 3400 x 1540 tiles. Land is above 0, sea
below.

- **When a map folder has map_heights.hgt the Studio edits that file** and
  leaves map_heights.tga alone. The Heights layer is labelled "(signed)",
  the Heights view is coloured from the HGT's own values (north up; the file
  is south-up, flipped for the screen only) with a note saying so, and the
  status bar reads the signed height with its fraction (`signed height
  98.897`, or `-1203.500 (water)`).
- **A HGT that isn't exactly right is refused, never replaced by the TGA:**
  a short or long file, a zero or absurd size, a size that isn't
  (2W+1) x (2H+1) for the map, or a NaN or infinity. The problem is listed,
  the Heights view shows dark red, and heights can't be edited until it's
  fixed.
- **The height brushes work in game units** (Set, Raise, Lower, Smooth,
  Flatten, Roughen; amounts and levels to three decimals) and move **inland
  land only**: a sample is moved only if it is above 0 and every tile it
  touches is land, carries no settlement or port, and has nothing on the
  features layer. Coastlines, rivers, crossings and map markers stay
  exactly as they were. Land never goes below 1.0 or above descr_terrain's
  max_land_height. Undo and redo put back the exact bits.
- **Off on a signed map, until they can write the HGT safely:** Make sea,
  Make land, "make land where a province is painted over sea", the
  Generate menu's Adjust heights, Scale land heights, Land and heights from
  a picture and Heights from the real world, Map > Resize, the two Check map
  fixes that write heights, and pasting the Heights layer. They write
  map_heights.tga, and a save that writes the TGA beside a HGT is refused.
- **Saving** goes through the usual Review and save: the HGT is written only
  when its bytes differ, backed up in the mod's history first, map.rwm is
  moved into the backup so the game rebuilds its cache, and an undone save
  restores the exact original file. After the save the Studio reads the
  files back and checks that the game will still take its heights from the
  HGT (it decodes, holds the document's samples, the TGA is byte-for-byte
  unchanged and not newer than the HGT, map.rwm is gone); the result is in
  the history entry, and a failure is shown.
- From the command line: `run.py --signed-check MOD` runs that check on a
  mod as it is on disk; `run.py --signed-candidate CANDIDATE.json MOD`
  applies a sparse HGT candidate (DLVA's `dlva-caux-eawy-sparse-pair/1`,
  heights only) with the same land-only rules - a dry run unless `--save`,
  refused if any sample no longer holds the candidate's old value.

## Check map

**Map > Check map** (F5), or the button on the Problems tab, looks over the
whole map and the campaign file in a few seconds and lists what it finds by
rule, worst first. Double-click a finding to go to its tile. Fatal means the
game crashes, refuses to load, or silently loses something (a province with
no settlement); warnings play or look wrong; notes are worth knowing and
often harmless.

It checks: layer sizes; region colours (duplicates, marker colours,
provinces with no tiles, colours on the map nobody declares - those only on
sea are noted as sea shades); province records (religions adding up to 100,
triumph value, farming level, a resource listed twice); every settlement and
port (missing, more than one, belonging to no province, on ground nothing
can stand on, on a river or volcano, on water, ports with no sea beside
them); ground, feature and climate colours that mean nothing; the river
rules over every river; river crossings in open water or on uneven ground;
pure-black heights on land; in descr_strat.txt, lines that won't read as
intended (misspelt unit keywords, characters without an age, a garbled
settlement header, map objects in the wrong shape, unknown words), factions
after the diplomacy section, settlements in undeclared or doubled provinces,
provinces nobody starts with, port buildings with no port, resources, forts
and watchtowers off the map or in the sea, characters off the map; and names
missing from the names and lookup files.

On the EUREX sample it finds what 0.8.0's Check map found (the stray
feature colour, the five ports and settlements on bad ground, the six uneven
crossings, the nine bad descr_strat lines, the two doubled resources) plus a
watchtower standing in the sea, which 0.8.0 didn't look for.

**Fix these...** (or **Map > Fix problems...**) clears four kinds of finding
automatically, each as one undo step: pure-black heights on land become
1 1 1; river crossings in open water are removed; the land around a crossing
on uneven ground is drawn toward the crossing's height, easing back into the
hills, until a battle there sits level (the crossing itself never moves);
resources, forts and watchtowers in the sea move to the nearest land. Check
map runs again afterwards.

Stage 14 adds the MapBuilder's integrity repairs to the same menu: a
province with no settlement, several, or one on water, impassable ground, a
river or a volcano keeps the good one or gets one on the nearest tile whose
eight neighbours are all its own, on standable land with no feature (too-thin
provinces are named); a province with several ports keeps the one with sea
beside it (on DLVA that clears the two double ports, Tartu and Baqubah, that
make M2EX stop with "we already have a port position in this region");
unknown ground colours become the nearest real ground type of the same kind
(land on land, sea on water); unknown feature colours become no feature;
specks of colour no province declares (up to 16 tiles of a colour) join the
province around them or the sea. Stage 15: a province too thin for a
settlement is widened - the few land tiles needed round one of its tiles
are taken from neighbours that keep at least 12 tiles, never near a
marker - before falling back to a tile with its own province on one side.

**Across the mod** (new in stage 4; these read the mod's data folder, not
just the map): a faction, unit, model or trait declared twice; more factions
than `descr_ex.txt` allows; factions whose culture, religion or name block is
missing; every unit's models, owners, era lists (and their order), accent,
mount, engine and its three text entries; models' skeletons and texture
factions; sound accents naming unknown factions; text files without the `¬`
header line; and in descr_strat.txt, factions, army units, traits and
ancillaries the mod doesn't declare. Stage 14 adds the checks FynnTW's
ModdingTool makes that the Studio lacked: the words in unit lines (voice,
weapon, tech, damage and sound types, weapon abilities, armour sounds,
formations, discipline and training), soldier counts (4 to 100 men, 0 to
300 extras, at most three animals per handler), an empty unit name, building
materials and settlement levels, mounts, siege engines, traits and
ancillaries defined twice, and (as notes) battle models and mounts nothing
uses. The unit editor shows the same problems. Stage 15 adds what the
game log showed Check map missing: faction names the mod doesn't have in
the sound files (fatal: one bad name drops the whole sound database), the
campaign script, events, mercenaries, movie lists, banners and
descr_sounds_db.xml (any Medieval II or Kingdoms faction name is caught
even where the line's shape isn't known; comments don't count); movies the
movie lists name that exist nowhere (when the game's files can be looked
in); projectiles unit weapons fire that descr_projectile.txt lacks;
character types defined twice; and building classifications.

**Unit cards:** the pictures the game won't find for a faction's units. A
picture counts as found in the faction's own folder, in the fallback the game
uses (`ui/units/mercs`, `ui/unit_info/merc`), in a folder the unit names with
EOP's `card_pic_dir` / `info_pic_dir`, or in the game's own data folder or
packs. A faction with no folder at all is a warning, with the folder that
holds most of its pictures suggested.

**Battle models:** each model's skeletons against descr_skeleton.txt and its
texture factions against the factions (in the modeldb as in a text
descr_model_battle.txt). On DLVA: 103 models carry textures for four
factions it doesn't have (normans, timu, turkey, knights_templar), so those
texture sets are never used.

**Files the mod names:** every mesh, texture and sprite in the battle models
(the binary modeldb or the text descr_model_battle.txt), and the files
named in descr_model_strat.txt, descr_banners_new.xml and the faction
symbols and loading logos in descr_sm_factions.txt, looked for in the mod,
the game's data folder and the game's packs. One finding per file that
names them, with the first few missing. When the mod isn't inside a game's
mods folder the packs can't be looked in, and the finding says so.

**The game's packs:** the Studio reads `packs/*.pack` itself (their index,
and the LZO1X-compressed blocks), so a file that exists only in vanilla's
packs is no longer reported as missing.

**Triggers:** traits and ancillaries testing for a faction the mod doesn't
have (`FactionType`, `CharFactionType` and the like) - the game logs an error
every time one is tested. **Text in two places:** when a mod keeps both
`data/text/x.txt` and `data/text/english/x.txt` (M2EX loads the english one),
every save and import writes the same entries to both.

**Mercenaries, events and textures:** mercenary units the EDU doesn't have,
pools naming unknown provinces, provinces in two pools (warning) or none
(note), mercenary year and event conditions against descr_events.txt and the
script; events placed off the map or in the sea; and every ground type on
land in each climate checked for a texture in descr_aerial_map_ground_types
(the climate's own, else the default; winter too where the climate has one),
with land drawn in a sea ground type reported.

## Generate

Each generator shows a dialog, works in the background, and puts its result
on the map as one undo step, switching the view to the layer it wrote. Look,
then Undo or Review and save.

- **Ground types from heights:** every land corner gets the ground type of
  its height band (editable). Forests, swamps, wilderness and impassable land
  can be kept. Optionally the sea is typed by distance from land: shallow,
  deep, ocean.
- **Climates from ground types:** each ground type's corners get the climate
  chosen for it, from this mod's own descr_climates.txt. The choices start
  from the climates' names (alpine for mountains, steppe for wilderness and
  so on). Or set every corner to one climate.
- **Adjust heights:** brightness, contrast, gamma, equalize, and the lowest
  and highest land height. Land only; the coastline never moves.
- **Land and heights from a picture:** a picture stretched over the map; its
  brightness becomes height. Either keep the coastline (heights of land only)
  or let the picture decide land and sea by its sea colour (the commonest
  colour, or one you pick, with a tolerance). Then heights and ground types
  are written, new land fertile and new sea shallow; provinces are left for
  you to repaint and the result says how many tiles need it. A picture that
  would drown a settlement or port is refused. Land and sea can also be told
  apart the MapBuilder's ways: automatically (the commonest colour against
  the rest, cut where they separate best, without assuming the edge is
  sea), by the colour round the picture's edge, by brightness, or from a
  black-and-white land mask; land and sea can be swapped, the coast smoothed
  (majority passes), and islands under a size dropped. New map and campaign
  offers the same.
- **Scale land heights:** every land height times a percentage, relief kept,
  sea and coastline untouched.
- **Rivers from the heights:** each land tile drains to its lowest side
  neighbour (hollows filled so everything reaches the coast); tiles enough
  land drains through become river, built out from each mouth as a
  one-tile-wide tree with a source at the top of each branch, no loops, no
  tile with river on four sides, never touching another river, and clear of
  settlements, ports (and the tiles round them) and other features. Short
  rivers are dropped; the old rivers can be kept or taken away first. The
  result passes the river checks (on DLVA's 3400 x 1540 map: 28 rivers,
  about 10 s). New map and campaign can draw them too.
- **Climates by latitude:** land corners get the climate of their latitude
  band (north or south alike), from the map's bottom latitude to its top
  (descr_terrain.txt's lattitude by default); up to seven bands, started
  from the mod's climate names (tropical, deserts, semi-arid,
  mediterranean, deciduous and coniferous forest, steppe); mountains can
  have their own. Sea is left alone.

## The Map menu

- **New map and campaign...** makes a new campaign on a map of its own -
  see the next section.

- **Delete the selected province...** removes it from descr_regions.txt, the
  names file, and the lookup file and descr_strat.txt of *every* campaign
  that shares the map, and gives its land whole to one neighbour you choose
  (listed by how much border they share). Its settlement pixel goes; its port
  can stay for the heir if the heir has none. Script and event lines that
  name it are listed for you to edit by hand. One undo step.
- **Resize the map...** adds open sea (positive) or takes tiles away
  (negative) on each side. Every tile layer is padded with the map's own sea
  colours or cropped, descr_terrain.txt gets the new size, and every
  coordinate in every campaign's descr_strat.txt (resources, forts,
  watchtowers, landmarks, characters) moves with the map. A shrink that would
  cut off a settlement, port, object or character is refused, naming each.
  Because every layer changes size, a resize is saved straight away after you
  review it (save or undo other changes first); History undoes it. Files
  that might hold coordinates and aren't moved (campaign scripts, events)
  are listed. The front-end and water-surface pictures keep their size.
- **Export the map as a bundle (zip)...** - every layer file as it is on
  disk, descr_terrain.txt, descr_regions.txt and
  `reference/map_regions.txt` (name, settlement, colour per province).
- **Scatter resources...** - see Objects.

## New map and campaign

**Map > New map and campaign...** makes everything a map needs to load, in
one reviewed plan: every layer at the size you ask (24 to 4,095 tiles a
side, up to 4,096 provinces; past DLVA's 4,080 tiles a side or 1,874
provinces the plan warns that nothing that size is known to run in game yet), descr_terrain.txt, descr_regions.txt, descr_strat.txt, the name
lookup, names for every province and settlement, a campaign script, events,
one mercenary pool over the whole map, and victory terms.

- **Where it goes:** the new campaign's own folder under
  `data/world/maps/campaign`. The game reads a campaign's own map files before
  the base map's, so the base map and the other campaigns are not touched.
  The campaign list on the toolbar marks it "(own map)" and opening it edits
  that map: painting, saving, Check map, resize, the real-world box (kept per
  map) all work on it. A separate mod folder is not offered: it would need a
  copy of all the mod's models and textures to load.
- **The land:** an island grown from noise over the share of the map you
  choose (the same seed gives the same island; **Another** tries the next);
  a picture (its commonest colour is sea, brightness is height); or the real
  world under a box you set (internet needed), with rivers, cliffs,
  volcanoes, forests and wetlands from OpenStreetMap and, if you give one, a
  Koppen-Geiger file for the climates.
- **Provinces:** cut around evenly spread seeds, every sizeable island
  getting its share, with borders that wander; each is in one piece. Islets
  too small for a province join the nearest one. Each settlement stands with
  its own province on all four sides, and each province with a coast gets a
  port on one of its own coast tiles beside open sea, the way working mods
  place them (a land tile, never on the water, and not one that would cut
  the province in two). A DLVA-sized map (3,400 x 1,540, 1,900 provinces)
  builds in about 40 seconds.
- **Who holds what:** each faction you tick gets one province, spread across
  the map, with its leader (the first name in descr_names.txt) in the
  settlement and the faction's general_unit from the EDU as bodyguard; the
  rebels hold the rest. Factions keep the starting lines (AI, money) they
  have in the campaign you copy from.
- **Copied:** the other top-level files of the campaign you copy from (menu
  pictures and so on); its subfolders are not (they usually hold scripts that
  name its provinces) and the review says so. The menu title and blurb go in
  `text/campaign_descriptions.txt` under the new campaign's key.
- Ground types follow the heights, the sea is typed by distance from land,
  and climates follow the ground types by the mod's climate names (or one
  climate you pick). Everything after that is ordinary painting.

## Objects

The **Objects** tab lists the campaign's resources, forts and watchtowers
(filter by kind or type; double-click to go there). **Place on the map**
then click a land tile; select one and **Move selected** then click; or
**Delete selected**. Resource types come from descr_sm_resources.txt; forts
take a type and culture. Turn on **View > Campaign objects** to see them.

**Scatter resources...** puts many resources on random land tiles at once:
how many of each type, how far apart, how far from settlements, optionally
only inside the selected province, with a seed so the same settings give
the same result. Never on water, impassable ground, rivers or markers. One
undo step.

## Characters

The **Characters** tab lists a faction's characters in the campaign. **Add**,
**Edit** (name, type, gender, leader or heir, age, position, the rest of the
line such as portrait and label, traits with levels, ancillaries, and the
army, its units chosen from the EDU), **Delete**, and **Move on the map**
then click a tile. **Add a faction** gives the campaign a faction the mod
declares (its section and the playable list); **Remove a faction** hands its
settlements to another faction or removes them, and drops its section, list
entries and diplomacy. Each is one undo step.

## Editing units, buildings, traits and ancillaries

Under **Mod**: **Edit units...**, **Edit buildings...**, **Edit traits...**
and **Edit ancillaries...** each open a window on one file
(export_descr_unit.txt, export_descr_buildings.txt,
export_descr_character_traits.txt, export_descr_ancillaries.txt) and the
text it shows in game (export_units, export_buildings, export_VnVs,
export_ancillaries in data/text).

- The list on the left has every entry, with a find box; traits and
  ancillaries can show only the entries or only the triggers. **New**
  starts from a template, **Duplicate** copies an entry with its text (a
  unit gets its own dictionary name, an ancillary its own text keys),
  **Rename** and **Delete** do what they say.
- **Lines**: the entry's lines, key and value, in a table you can edit. Each
  key says what it's for, and a line with several values (stat_pri,
  stat_cost, formation...) gets a labelled box per value: attack, charge,
  missile, range... Add and remove lines. Lines the Studio doesn't know are
  kept as they are.
- **Text**: the whole entry as text, to edit freely.
- **In game**: the text keys the entry shows ({dictionary}, {_descr},
  {_descr_short}; a level's name and descriptions; a trait level's title,
  description and effects), with the text, editable; missing ones are pink.
- **Owners** (units): tick the factions and cultures for the ownership line.
- **Levels and recruitment** (buildings): each level, and a table of what it
  recruits (unit, starting points, points per turn, most points,
  experience, requirements), editable, with units to add from a list.
- **Used in**: where else in the mod's data files the name appears - what to
  change by hand after a rename.

The checks under it run on the entry after every change: a unit's value
counts (taken from every unit in DLVA and the Kingdoms Americas campaign:
stat_pri 11 or 12 values, stat_cost 8, ...), numbers where numbers go,
category and class words, battle models, mount, engine, owners, accent, a
dictionary another unit uses too, missing text, and (as a note) a unit no
building recruits; a building's recruited units, its requires factions and
hidden resources, upgrades, convert_to targets, level names used twice in
the file, cost and construction lines; a trait's character types, rising
thresholds, anti-traits and effect lines; an ancillary's excluded
ancillaries and picture; a trigger's Affects / AcquireAncillary naming
something that exists. Lines nobody edited are written back byte for byte;
Undo and Redo cover everything in the window; **Review and save** shows the
files before writing, and History can undo the save. On DLVA the four files
open at once (504 units, 120 buildings, 2,777 traits and triggers, 1,970
ancillaries and triggers); checking every entry takes 1-8 s.

## Creating units, buildings, ancillaries and traits

**Mod > Create a unit, building, ancillary or trait...** makes a new entry,
from scratch or as a variant of an existing one, **for** everyone or for
the factions, cultures or religions you tick. Medieval II has no religion
owner, so a religion stands for the factions that follow it (shown as you
tick); a culture is used as a culture where the game takes one.

- **Unit**: a copy of any unit (or a fresh one), owned by the target, its
  custom battle eras given to the target's factions. Choose its **battle
  model** from the modeldb; give the target's factions a **look** taken from
  any model's texture set (added to that model, so the men wear it); choose
  a **card** and an **info picture** from every one the mod and the game
  have, with a preview (copied into each target faction's folder, or the
  mercs folders for everyone); tick the **building levels** that recruit it
  (a recruit_pool for the target only); and write its name and descriptions
  (or keep the copied unit's).
- **Building**: a copy of any building with each level renamed (a suffix
  you choose), every `factions { }` requirement set to the target (other
  conditions kept), its text copied, and each level's picture and
  construction picture copied for the target's cultures - the copied
  building's own (another culture's, if the target's has none), or one
  picture you choose for every level. Or a fresh one-level building.
- **Ancillary** / **Trait**: a copy (a trait gets its own level names and
  text) or a fresh one, with its picture chosen from every ancillary picture
  (ancillaries), its Type or Characters, effects, its name, description and
  effects line, kept from cultures outside the target (ExcludeCultures),
  and given by a trigger: one per target faction (`Condition FactionType
  <faction>`, plus any condition you add) on the event and with the chance
  you choose.

The plan lists every file before anything is written, and History undoes it.

**What's selected:** the Create window and the four editors have a pane on
the right that shows whatever you click: a unit (its type, men, battle
model, attack, armour, morale, cost, owners, where it's recruited, its short
description and its card), a battle model (mesh, the factions it has looks
for, skeletons, the units that use it, and its texture), a look (the
texture, normal map and sprite, whether they exist, who wears it), a
building (each level with its name in game, who may build it and what it
recruits, and a picture), a level, an ancillary or trait (its name in
game, type or characters, effects, levels, description, picture), a faction,
culture or religion (its culture and religion, its factions, its units), and
any picture (shown, enlarged if small, and which unit, building level or
ancillary it belongs to). In the editors, clicking a line that names
something - a soldier or officer model, an Affects or AcquireAncillary, an
Image - shows that thing; clicking a recruit row or a level shows the unit or
level. Building names stored per culture (DLVA keeps "DO NOT TRANSLATE" in
the plain key) are shown with the culture's name.

## The interface

**Mod > Interface...** has five tabs. Everything is written into the mod
(the game's own files are never touched) and shown before it's saved.

- **Pictures**: every interface picture the game can find - unit cards, info
  pictures, building pictures, portraits, event pictures, the interface
  sheets, ancillary pictures, faction symbols, loading screens, menu
  pictures, and everything else under ui - from the mod, the game's data
  folder and the packs, the mod's own in blue. Click one to see it (enlarged
  if small), its size, and what it belongs to. **Replace with my picture**
  (PNG, TGA, JPG, BMP or DDS; fitted, filled or stretched to the original's
  size, saved as TGA with or without transparency like the original),
  **Recolour** (hue, saturation, brightness and a tint, previewed),
  **Copy the game's into the mod** (to edit elsewhere), **Back to the
  game's** (removes the mod's copy), **Save a copy as PNG**.
- **Interface sprites**: the buttons, panels and icons of the interface as
  ui/strategy.sd.xml, shared.sd.xml and battle.sd.xml define them, on their
  pages in ui/<culture>/interface/ (or ui/). Pick a sprite and a culture's
  look: the page is shown with the sprite outlined, and the piece enlarged.
  Replace it with your picture (fitted into its rectangle), recolour it,
  for one culture's page or every culture's, or move / resize its rectangle
  on the page (the definitions file changes only on that line).
- **Campaign HUD**: the campaign map's bottom panel put together as the game
  draws it, from the mod's own sprites, for a culture's look and a
  faction's logo, at 1024 x 768 or stretched to a bigger screen the way the
  game stretches it. Point at a piece to see what it is, click to pick it:
  its place on screen, the sprite and where it's cut from. Replace its
  picture, recolour it, or open its place and size on its sheet. The places
  follow the engine's rules, taken from the RTW-M2TW Campaign Editor (which
  read them from the M2EX engine): everything sits on a 1024 x 768 layout;
  the left, middle and right panels go side by side as wide as their
  sprites; the HUD's top is 768 minus the left panel's height, and every
  button, the radar and the unit cards move with it. So **Left panel's
  height** moves the whole HUD up or down (it resizes STRAT_HUD_LEFT on its
  sheet), a panel sprite's width moves the panels after it, and the buttons
  keep the engine's places, each sprite stretched to its place's size.
- **Faction looks**: per faction, its primary and secondary colours (a
  colour picker), loading_logo, symbol, rebel_symbol, standard_index,
  logo_index and small_logo_index, with its loading-screen logo, its
  ui/faction_symbols picture and its two interface logos (cut from their
  sprite pages) shown; Change... opens the picture or the sprite.
- **Text**: every text file the game reads (menu_english, tooltips, strat,
  shared, campaign_descriptions...; the mod's, the game's loose ones and the
  compiled ones in the packs), searchable, every entry editable, keys added
  or deleted. Saving a file the mod doesn't have puts a copy in the mod
  (a compiled one written out as text); M2EX's text/english copy is kept.
- **On screen**: besides the HUD above, a mod can switch campaign interface elements off (the game's
  list of 177 campaign element names; the Studio writes `disable_ui`
  lines in one marked block at the top of campaign_script.txt and keeps it
  up to date), and in M2EX choose the interface style players start with
  (classic or HD) and whether they may change it (the UI section of
  descr_toggles_ex.txt, which works once descr_caps_ex.txt sets
  `enable_file_toggles true`; the window says when it doesn't).

## Factions

Mod > Factions: new and edit (the legacy campaign editor's faction tabs).

- **New faction** starts from a template, a faction of this mod. You give
  the internal name, its name and full name, and if you like a culture,
  religion, colours, AI personality, treasury, which campaign list it goes
  in (playable, unlockable, nonplayable), a capital (taken from its
  owner), a leader and heir (first names and surnames offered from the
  template's name lists), diplomacy (neutral, or the template's), the
  campaign screen's title and description, and its victory conditions.
  Everything keyed by faction name gets the new faction too, so it plays
  like the template until you change it: descr_sm_factions (before slave;
  a loading logo only the template uses is copied under the new name),
  descr_names, ownership and era lines of export_descr_unit, `factions { }`
  requirements of export_descr_buildings, the template's texture sets in
  battle_models.modeldb and descr_model_strat, its unit cards and info
  pictures, voices, music and banners, traits and ancillary triggers that
  test `FactionType <template>` (copied as `<trigger>_<new>`; triggers that
  test other factions too are listed for you to change by hand), its
  name and every `EMT_<FACTION>_` title in expanded.txt (with the
  template's names swapped), the campaign description, the win
  conditions, and max_factions in descr_ex.txt when the count passes it.
  You see every file before it's written; the descr_strat part is then
  made in the open campaign as one undo step, saved with Review and save.
- **Edit a faction** changes its name in expanded.txt, culture, religion,
  colours, campaign title and description, and long and short victory
  conditions, and shows what it holds at the start; and, in the open
  campaign (saved with Review and save), its AI personality, AI label and
  treasury.
- Stage 15: the new faction's campaign part (its place in the lists, its
  section, capital, leader, heir and diplomacy) is written in the same save
  as its files and the mod opens again afterwards, so a faction is never
  half made; the open changes have to be saved first. Also copied now: its
  movies (each campaign's descr_faction_movies.xml), its place in
  descr_sounds_db.xml, a campaign-map symbol only the template uses (as its
  loading logo already was), and pictures found by the template's name in
  menu/, ui/faction_icons and ui/faction_symbols. Leader's and heir's titles
  can be given. "Start from: nothing" makes a bare faction (culture and
  religion required; the rebels' symbol and logos, a short name list, the
  rebels' accent, no units yet - the result says so). The window's third
  tab brings a faction over from another mod.

On DLVA, a copy of France touches 12 files: 112 unit lines, 198 building
requirements, 187 battle models, 35 triggers and 38 titles.

## Running the mod and reading the log

Mod > Run with M2EX and read the log (F9). It starts M2EX on the mod the
way the M2EX guide says: through the mod's .cfg (`M2EX.exe
@mods\<mod>\<mod>.cfg`, from the game folder; a .cfg named after the mod
or one whose `[features] mod` is this mod), or with
`--features.mod=mods/<mod>` when there is none. When the game closes it
reads system.log.txt (in the game folder, or where the .cfg's `[log] to`
says) and lists the errors, worst first, each once with how often it
came: the file and line the game names (with the lines around it from the
mod's copy, the column marked), what the common ones mean, and the stack
of an assertion. If the game crashed it reads the newest report in the
game's reports folder: the exception, the function and source line it
died in, what the game was doing then (setting up settlements, the AI's
production, the map...) and the game phase. Read the last log, the last
crash report, or any log file without starting the game. Stage 15: while
the game runs the list follows the log as it is written; messages that
differ only in a name or file are one row with every name listed (Ian's
13 Nov log: 314 rows down to 48, 28 of them errors and warnings); messages
that are only information (packs mounted, animations patched, shutdown
notes) are hidden unless asked for; about 25 common messages are explained;
and "Show the line here" opens the mod's file at the line, marked. New mod folders'
launchers now start through the .cfg too (before, `--features.mod` skipped
the mod's M2EX options).

## Importing from another mod

Under **Mod**:

- **Import units from another mod...** - tick units in the other mod's EDU.
  Each is copied with its battle models, its mount (the descr_mount.txt
  block and the mount's model), its text entries, unit cards and info
  pictures, and the mesh, texture and sprite files its models name. Models
  go into the binary battle_models.modeldb (Medieval II's model file; DLVA
  and ROCSS keep theirs there); the entries are appended as they are, and
  only the model count at the top of the file changes. A text
  descr_model_battle.txt is Rome: Total War's file, which Medieval II doesn't
  read: the Studio uses the modeldb when there is one, and Check map says
  so when a mod has a descr_model_battle.txt. Files the other mod keeps in
  its own `packs` folder (the Kingdoms campaigns keep most of theirs there,
  named `mods/<campaign>/data/...`) are read from there, and a file the game
  itself has (its data folder or packs) isn't copied. A model whose name is already here
  is compared with the other mod's: if the meshes, skeletons, scale and
  each shared faction's texture are the same it is left; if not, theirs comes
  in as `<name>_<other mod>` and the imported units (soldier, officer,
  armour upgrades) and mounts are pointed at it, so they keep the look they
  had. Of the 359 model names DLVA and ROCSS share, 283 are different models.
  Texture sets for factions this
  mod doesn't have are left out of the copy (a model always keeps at least
  one, as merc), and so are their files. Owners are kept, with the other
  mod's factions mapped to factions here as you choose, or replaced by
  factions you pick.
- **Import a faction from another mod...** - copies its descr_sm_factions
  block under the name you give, the files it names, its names block, its
  accent, and its expanded.txt keys, and raises max_factions in descr_ex.txt
  if needed.

- **Unit card folders...** - the game finds a unit's card in
  `ui/units/<faction>` and its info picture in `ui/unit_info/<faction>`,
  the folder named exactly after the faction. When factions were renamed and
  their folders weren't, this lists each faction without a folder with the
  folder that holds most of its pictures already chosen (any folder can be
  picked instead), and copies the pictures of the units that faction owns.
  Optionally, pictures that folder lacks are taken from mercs or any other
  folder. The old folders stay.

- **Missing files report...** - every file the mod's models, strat models,
  banners and faction symbols name, and where the game finds each (the
  mod, the game's data, the packs), with the whole list of missing ones,
  saved to a text file.

All of these show every file before writing; nothing already here is overwritten.

## Campaign

The **Campaign** tab edits descr_strat.txt's own settings, each Apply one
undo step: start and end dates, years per turn, brigand and pirate spawn
values, free-upkeep forts and the campaign flags; which factions are
playable, unlockable or not playable; each faction's AI, AI label, treasury
and king's purse; and diplomacy - each faction's standing towards every
other (-1 to 1, or none) and whether they are at war or allied, optionally
set both ways. Only rows you change are written; lines that list several
factions are split rather than lost.

## The real world

Under **Generate**:

- **Real-world box...** - where the map lies on Earth (north, south, west,
  east). Longitude runs evenly across the map and latitude follows the
  Mercator projection, as on web maps and in earlier tools, so a box from
  them lines up the same; Mylae's `bbox_coords.txt` in the map folder is
  read if there's no box yet. The dialog shows how big a tile is and warns
  when tiles would be stretched. Saved in the mod's `.m2ex-studio` folder.
- **Heights from the real world...** - real ground heights from the
  Terrarium elevation tiles (AWS Open Data). This needs the internet;
  downloaded tiles are kept in `config\cache` so a second run is offline.
  Land only (keeps the coastline) or the whole map (the real coastline and
  sea depth replace the map's; refused if it would drown a settlement); true
  to scale against max_land_height, or stretched.
- **Climates from the Koppen-Geiger map...** - each land corner gets the
  climate you choose for the zone under it, from a Beck et al. GeoTIFF on
  disk (the 0.1 or 0.5 degree file). The 30 zones start matched to this
  mod's climates by name; the file and your choices are remembered. The sea
  keeps its climate.
- **Features from OpenStreetMap...** - asks the Overpass service (internet
  needed; answers are kept; if the main server doesn't answer, two public
  mirrors are tried) what lies under the box and draws it on land.
  Rivers (major only; with canals; or with streams too) are walked in
  cardinal steps with one source at the upstream end, end at the sea or where
  they join another river, are cut at settlements and ports, never loop, and
  are dropped if under four tiles, so they pass the river rules. Existing
  rivers can be cleared first. Cliffs and volcanoes go on land, and forests
  and wetlands (as swamp) fill their outlines in the ground types.

The box has a **rotation** too: the map turns about the box's centre, so a
coast that runs at an angle can lie square on the map. Positive turns
clockwise on screen. Mylae's `bbox_coords.txt` may give one as `rotation =`.

## The Forge

The Forge is Ian's modding workbench: a board of work items, the faction
registry, validation results, and bounded editors that export changesets.
Codex works through it. From stage 19 it is also a plugin in the Studio,
the **Forge** tab on the rail, so what Codex does there can be ported
straight into the mod through the Studio's own checks, undo, backup and
History.

| Tab | What it is |
|---|---|
| **Inbox** | What Codex sends. Work items, validation results, handoffs and snapshots come in as they arrive; map and native-file changesets wait for **Apply**. The tab shows how many are waiting. |
| **Board** | Work items: area, status, priority, revision, title, notes, baseline. **Attach selection** keeps the selected tile, province, object or character with an item. **Import snapshot...** brings in a hosted Forge snapshot (dated, read only). |
| **Factions** | The faction registry index, searchable by name (accents ignored), region and year. **Selected owner** searches for the faction holding the selected province. |
| **Validation** | Test results someone ran, one check at a time (offline, editor, map compile, faction selection, campaign start, battle, movement / end turn, save / reload) on an exact commit. Recording a result runs nothing. |
| **Changesets** | Open a Forge changeset by hand, or export region pixels painted here as a Forge map changeset (up to 1,000 pixels). |
| **Handoff** | The Claude/Codex handoff entry and summary. Work items and results made here that the hosted Forge doesn't have are listed under "For Codex to record in Forge". |

### The Forge inbox

Codex writes into `config/plugins/forge/inbox` (beside the settings). Each
file is a package (`m2ex-forge.inbox/1`, described in
`integration/forge-inbox.schema.json`) holding work items, validation
results, changesets and a handoff, or a single Forge changeset, or a hosted
Forge snapshot. It also reads the hosted Forge's own record files, so you can
download from the Forge site and drop the file in yourself:

- **Sources & handoff > Export handoff** (`DLVA_Development_Handoff.md`): its
  work items and validation gates come in. The Markdown has titles but no item
  ids, so an item is found by its title or given an id made from it
  (`forge-<title>`); when the Forge's work-item list arrives later with the
  real ids, those items take the real ids, keeping anything attached.
- The Forge's work-item list (`dlva_list_work_items`) and validation gates
  (`dlva_release_readiness`) as JSON, as Codex can save them.

The Forge's gates map onto the Studio's checks (Source verification to
offline validation, Native map compilation to map compile, and so on;
Archive integrity is its own check). A gate the Forge marks **reported** (an
observation the repository reports, not re-run) stays "reported", never a
pass. A Markdown file that isn't the Forge's handoff, or whose lines aren't
in its shape, is refused rather than guessed at.

- Records come straight in. A work item changed in the Studio and not yet in
  the hosted Forge is kept and the clash noted, never overwritten.
- A **native-file changeset** (`dlva-editor-changeset/1`: unit soldiers,
  health, morale and costs; campaign dates, years per turn and treasuries)
  is checked as the Forge checks it: the hashes, the encoding byte for byte,
  and a replay of only the allowed fields, which must give exactly the edited
  file. The mod's file must still be the changeset's original. **Apply**
  writes it through the reviewed save; undo it in History.
- A **map changeset** (`dlva-map-pixel-changeset/1`) is checked with the
  Forge's rules: city, port, sea and unknown pixels never change, wasteland
  regions are neither source nor target, no region loses its last pixel, and
  the edits must re-encode to exactly the changeset's output bytes. The open
  map's files on disk must be the changeset's originals. **Apply** makes it
  one undo step; review and save to write it.
- Each processed file moves to `inbox/done` or `inbox/refused` with a
  `.receipt.json` beside it saying what happened. Nothing is deleted.

Without the window, `run.py --forge-inbox MOD` checks everything in the inbox
against MOD (a dry run), and `run.py --forge-inbox MOD --apply` saves the
changesets through the same save, each a History entry you can undo. Run it
with the Studio closed, or with nothing unsaved in it.

## The Studio as a plugin

The standalone Studio is this window. The plugin version is the same engine
without the window, as tools an assistant (Claude or Codex) can use:
`run.py --mcp` starts an MCP tool server on stdin/stdout. To connect Codex
desktop/CLI on the same PC, double-click **Connect Codex.cmd**, then restart
Codex. Setup verifies all 35 tools before adding a native Codex registration,
backing up and preserving existing settings. No manual environment variables
or plugin-manifest support are needed. **Check Codex.cmd** checks the server
without changing Codex settings. See [Codex setup](integration/CODEX.md).

The assistant plugin for Claude and Codex (skills, manifests, Forge snapshot
tools) has its source in [integration/assistant-plugin](integration/assistant-plugin/README.md).
In Claude Code it starts these tools itself, given `M2EX_STUDIO_HOME` and
`M2EX_STUDIO_PYTHON`. In Codex it provides the browser editor and Forge tools
and starts no Windows process; the registration above is a separate step.

| Tool | What it does |
|---|---|
| `studio_open`, `studio_status` | Open a mod on a campaign's map; what is open, unsaved changes, undo steps |
| `studio_inspect_tile`, `studio_province`, `studio_list_provinces` | What the Selection panel and Provinces list show |
| `studio_palette`, `studio_paint`, `studio_make_sea`, `studio_make_land`, `studio_heights` | The paint tools: one undo step each, settlement and port tiles left alone, signed heights land-only |
| `studio_edit_province` | The Province panel's fields |
| `studio_check`, `studio_fix` | Check map and its automatic fixes |
| `studio_undo`, `studio_redo` | Undo steps |
| `studio_plan_save`, `studio_save`, `studio_history`, `studio_undo_save` | The reviewed save: what it would write, the save with its backup, History, undoing a save |
| `studio_forge_inbox` | Process the Forge inbox against the open mod |
| `studio_campaign`, `studio_edit_campaign` | The Campaign tab's settings, flags and faction lists (playable, unlockable, nonplayable) |
| `studio_faction`, `studio_edit_faction`, `studio_add_faction`, `studio_remove_faction` | A faction's AI, money, settlements, characters and diplomacy (standings and relations, optionally both ways); adding one, or removing it with an heir for its settlements |
| `studio_characters`, `studio_character`, `studio_edit_character`, `studio_add_character`, `studio_remove_character` | The Characters tab: kind, gender, role, age, position, traits, ancillaries and army |
| `studio_objects`, `studio_add_object`, `studio_move_object`, `studio_delete_object` | Resources, forts and watchtowers |

The campaign tools keep the window's rules: characters stand on land unless
they are admirals (or `allow_water`), objects go on land and never on a
settlement or port, names have no commas. Factions, units, traits and
ancillaries the mod's data files don't define are let through as warnings,
as the window lets them through; when the file is missing the warning says
they couldn't be checked. Characters are named by `name`, with `faction`
or `nth` when several share it. `studio_check` takes rule groups (`strat`,
`region`, `marker`, `mod`...) as well as full codes, and refuses names it
doesn't know.

Nothing reaches the mod until `studio_save`, which backs up what it replaces
just as the window's save does. Don't point the tools at a mod the window has
open with unsaved work. The browser edition runs the Stage 21 engine in its
own in-memory session; it is separate from these local Codex tools.

## Plugins

A plugin adds systems of its own to the rail and hears when a mod opens, the
selection changes or a save is made. The **Plugins** tab lists the plugins
found and whether each loaded; switching one off takes effect at the next
start. Built-in plugins (the Forge) come with the Studio. One of your own is
a folder under `plugins` beside run.py with a `plugin.json`
(`m2ex-studio.plugin/1`: id, name, version, `"api": 1`) and a `plugin.py`
with `register(ctx)`; `m2studio/ui/pluginhost.py` documents what `ctx`
offers. A plugin is Python running with the Studio's own rights: only add
ones you trust. A plugin that fails to load is listed with the reason and
left out; the Studio still starts.

## The window: one tab per system

The left side of the window has a rail with one tab for each system. A
system with parts shows them as a row of tabs of its own:

| System | Its tabs |
|---|---|
| **Paint** | Layers (layer, colour, options), Heights, Copy and paste. The tools and brush size stay above them. |
| **Provinces** | List, New and delete |
| **Campaign** | Settings, Objects, Characters, Factions |
| **Check** | Check map and its fixes; the tab shows the number of stroke warnings |
| **Generate** | From the map, Real world |
| **Map tools** | Resize, bundle, new map and campaign, tracing picture |
| **Mod data** | Units and buildings, From another mod, Interface, Files |
| **Run** | Run with M2EX and read the log |
| **History** | Saves, Undo steps |
| **Forge** (plugin) | Inbox, Board, Factions, Validation, Changesets, Handoff |
| **Plugins** | The plugins found and whether each loaded |

- On the Paint tab, picking a tab picks what the brush does. Heights puts
  the brush on the height layer, Copy and paste picks Select area or Paste,
  and Layers goes back to the layer you were on. It also works the other
  way: picking the Heights layer or the Select tool shows its tab.
- Systems that work in their own window (the unit editor, the generators,
  the factions editor...) get a page with a button per action and a line
  on what each one does. The buttons are the menu items themselves, so a
  button is enabled exactly when its menu item is. When one is off for a
  reason, such as signed heights, the line says why.
- The menus are unchanged. The tab you were on opens again next time.
- The Selection panel stays on the right, beside the map. It opens when you
  select something, including when it was hidden, and scrolls to the new details.

## The rest of the window

- **View:** political (each province in its starting owner's colour from
  descr_sm_factions.txt), regions, and every map layer (keys 1-9). Overlays:
  province borders, coast, rivers and features, grid (when a tile is at least
  8 pixels), settlements and ports, campaign objects (resources, forts,
  watchtowers, characters). **Tracing picture...** stretches any picture over
  the map, see-through, to paint from.
- **Provinces > List**: every province with its settlement and owner; type to
  find; click to select and zoom to it.
- **Selection** panel: the selected tile's map and game coordinates, province,
  settlement and owner, named ground type, feature, climate and height. On a
  signed-height map the value comes from HGT; an unreadable HGT is identified
  instead of substituting the TGA. Settlement and port clicks resolve their
  province using the marker ownership rules. Campaign objects and characters
  on the tile are listed together, so one does not hide another.
- A single click or keyboard selection in **Provinces**, **Campaign > Objects**
  or **Campaign > Characters** shows that item's identity. Characters include
  their faction, army, traits and ancillaries. Inspection is read-only; hovering
  leaves the selection unchanged. Changing map view or undoing an edit refreshes
  the displayed values. Clicking sea clears the previous province highlight.
- **Copy for assistant / Export selection...** shares the displayed selection
  as JSON for a plugin conversation. Copying and exporting happen only when
  you choose them; see [desktop/plugin integration](integration/README.md).
- The province editor beneath the selection summary keeps the names shown in
  game, starting owner and settlement
  level, creator faction, rebels, legion, resources, triumph, farming and
  religions. **Apply changes** is one undo step.
- **Check** tab: stroke warnings and Check map's findings; double-click to
  go to the tile.
- **Campaign** box on the toolbar switches between campaigns that share the
  map.
- Opening, saving and undoing a save run off the window's thread. Anything
  over a quarter of a second shows a small wait box. Closing, reloading or
  switching campaigns asks about unsaved changes.

## Checks

Stage 18 on Linux (Python 3.12, NumPy 2.3, Pillow 13, Qt 6.12 offscreen):
**232 tests pass, 7 external-fixture tests are skipped**. Selection tests cover
map/list/keyboard clicks, marker ownership, layer identities, signed heights,
view/undo refresh and explicit JSON copy/export. See
[the verification record](validation/selection-stage18.md). This update has
not been tested on Windows or in M2EX.

Earlier checks:

On Linux (Python 3.13, numpy 2.5, Pillow 12.3, Qt 6.12 offscreen):
**174 tests pass** (`validation/linux-stage15-tests.txt`). New in stage 15:
the features that weren't integrated - the faction editor finished (one
save, movies, sound list, symbol, titles, a bare faction, campaign fields,
the import tab), the log followed live and grouped with more explanations
and the line shown in the Studio, checks for faction names in sounds,
scripts and movie lists, missing movies and projectiles, character-type
duplicates and building classifications, thin provinces widened, and
climates by latitude. The test run no longer crashes on exit. New in stage 14:
FynnTW's ModdingTool checks, and the MapBuilder's land detection, height
scaling, generated rivers and map integrity repairs. New in stage 13:
the faction editor (a new faction from a template through every file that
names factions, and edits to existing ones) and running the mod with M2EX
then reading its log and crash report. New in stage 12,
after the first run on Windows: M2EX wasteland regions (`wasteland` in
place of the settlement, short or long record) are read as provinces with
no settlement, and the checks no longer call them broken (on DLVA that
removed three false fatal findings: the "incomplete" last record, its
colour "declared by no province", and the wastelands' missing settlement
pixels); the paint colour list no longer scrolls sideways (names shortened
in the middle, the full name and RGB as a tooltip); the province panel is
blank when nothing is picked; the campaign settings show "not set" for
brigand / pirate / fort values a descr_strat leaves out, hide Rome: Total
War's switches unless the file uses them, and the faction list's "Listed
as" column fits. New in stage 11:
the campaign HUD's layout (panels, the engine's button places, a taller
left panel moving everything up), drawing it and stretching it to a
screen. New in stage 10:
pictures found in the mod, the game's data and the packs; a picture
replaced (fitted to the original's size), recoloured, copied in and taken
back; sprite definitions read, a sprite moved (only its line changes) and
painted on one culture's page and on every culture's; faction colours and
logos; a compiled text file from the packs edited and saved as text;
interface elements switched off and back in campaign_script.txt; the M2EX
interface style; the Interface window driven offscreen. Also checked on
ROCSS's real sprite sheets (921 sprites in three files). New in stage 9:
the descriptions of a unit, model, look, building, level, ancillary and
picture; the Create window's pane following the card list and the copied
unit. New in stage 8:
who a religion, culture or faction target means; the assets offered; a unit
variant for a religion (copied unit, swapped model, a look added to the
modeldb, card and info picture per faction, recruitment for the target); a
new unit for everyone; a building variant for a culture (renamed levels,
requirements, text, pictures including another culture's); a new building;
an ancillary for a religion with its triggers; a trait variant for a
culture; the Create window driven offscreen. New in stage 7:
each editor's lines, values, text, renames, copies (with their text), undo
in one step, and its checks with faults planted; a building's levels and
recruit pools read, changed, added (with and without a capability block)
and removed; saving an edit changes one line of the file; the editor window
driven offscreen; importing a unit whose files are only in the other mod's
packs; the modeldb model checks and the missing files report. New in stages
5 and 6: the binary modeldb read and appended byte for byte; units imported
between binary modeldbs; a same-named but different model brought in
renamed, in both kinds of model file; card pictures found through mercs and
`card_pic_dir`; a new mod folder from placeholders, from another mod and
from the base game's loose data and packs (a strings.bin turned into text);
packs built in the test and read back, over and under one block; the LZO1X
decoder; and a broken stream refused. The pack reader was also run on the
real `localized.pack` (all 48 files) and `data_4.pack` (5,870 files, a
300-file sample read). New in stage 4:
every whole-mod, mercenary, event and texture rule with its fault planted;
importing units (including a model whose texture names a faction this mod
lacks) and a faction, and undoing the import without touching map.rwm;
adding, editing, moving and removing characters and factions; OpenStreetMap
drawing from a fake Overpass answer, every drawn river passing the river
rules; rotated boxes round-tripping to 1e-13 degrees; a new island campaign
built, saved, reopened on its own map and checked with no fatal findings,
and the base map left byte for byte; a new map from a picture; saving a
campaign's own map writes and clears map.rwm in its folder only; the faster
encoder byte for byte against the old one on 800 random images and on every
layer of the 3060 x 2922 map.

**On DLVA (Deus Lo Vult: Ascendance Beta 1180, 3400 x 1540, 1,812
provinces, 93 factions):** opens in about 1 s and Check map takes 2.6 s. The
game's own log agrees with it where they overlap: the two provinces Check map
says have two ports (Tartu, Baqubah) are the game's two "we already have a
port position in this region" errors, and the six vanilla faction names it
finds in export_descr_ancillaries.txt's triggers (hre, byzantium, turks,
moors, milan, egypt) are the 5,850 "resolveFaction ... is not a known
faction" lines. Running it there also fixed three false alarms (model names
with apostrophes, one finding per province for values DLVA uses on purpose,
a "crash" M2EX doesn't have) and made Check map ten times faster on big
maps. Importing a faction from it into a copy worked. Importing two units
from the real Americas campaign into a copy found its modeldb, text and
own packs (whose files are named `mods/americas/data/...`), kept two
identical models and brought in two differing ones renamed. The real
elevation download worked (36 tiles at zoom 7 over Britain in 6 s; the
summits come out smoothed to the tile size, Ben Nevis at about 1,040 m on a
1.5 km grid); no Overpass server could be reached from the test machine, so
OpenStreetMap is still untried against the real service.

On the 3060 x 2922 map (`validation/linux-stage4-timings.json`): Check map
4.5 s (was 11 s with the new rules; the river-crossing rule was most of
it), putting a generator's result on the map 1.2 s (was 3-4 s), undo 0.4 s,
planning a resize 4-6 s (was 7-10 s; most of it is writing the run-length
layers, now two at a time), and a new 500 x 400 map with 150 provinces
under 2 s.

Stage 3's checks, still passing:
deleting a province across two campaigns and undoing it; resizing, reopening,
checking, a refused shrink, and undoing the resize byte for byte; the
bundle; objects and scatter spacing; campaign settings and diplomacy
(including splitting shared lines); the real-world box, projection, heights
from a fake tile server (within one grey level of the true value) and
Koppen climates from a synthetic GeoTIFF. The real elevation download itself
could not be tried here (no internet access from the test machine); a
failed download gives a plain message. On the 3060 x 2922 map, deleting a
province takes 0.2 s, planning a resize 7 s and scattering 200 resources
0.5 s (`validation/linux-stage3-timings.json`).

Stage 2's checks, still passing: 16 of them new for
stage 2: each rule with its fault planted in the test map, each fix, each
generator and their undo. Check map takes 0.3 s on the sample and 5.4 s on
the 3060 x 2922 map; a generator there takes about a second to work out and
3 s to put on the map, during which the window is busy
(`validation/linux-stage2-check-and-generate.json`).

Stage 1's checks, still passing: file formats against
the real EUREX sample, the document and undo, every paint operation, saving,
reopening and undoing a save byte for byte, and the window driven as a
person would use it, with the screen checked against a fresh render after
each stroke.

Timings on the 3060 x 2922 test map (`validation/linux-stage1-benchmark.json`):
open 2.9 s; a 9-wide province brush drag 0.06 s; a raise or smooth under
0.01 s; enclosure search for a 120-tile ring 0.006 s; filling it 0.1 s; a
province bucket 0.08 s; recolour 0.06 s; paste of 200 x 200 tiles on three
layers 0.3 s; undo and redo under 0.01 s; working out a save of three layers
2.3 s. Through the window, each brush move took 4-7 ms and a 100-tile pencil
ring with its 9,800-tile fill finished in 0.36 s.

Run on Windows (2026-12-01, stage 22: 307 tests, the SciPy errors and the
DLVA signed-height fixture, whose pinned HGT the installed mod no longer
has, apart; `validation/campaign-tools-stage22-windows-tests.txt`). The
window tests need the Studio's Qt on the path, as `run.py` sets it. Not yet
checked in a game.

```text
python -m unittest discover -s tests -v
python tests\benchmark.py "C:\path\to\mod"
```

Tests write only to temporary copies. Set `M2EX_SAMPLE_MOD` to a mod folder
to run the real-file checks against it.

## Layout

- `m2studio/formats/` - TGA images (`tga.py`), signed heights (`hgt.py`), text
  files (`text.py`) and the binary battle model database (`modeldb.py`)
- `m2studio/game/` - what the files mean: terrain and layer geometry,
  descr_regions, names and lookup, descr_strat, colour tables and climates,
  faction colours
- `m2studio/edit/` - the open map and its undo (`mapdoc.py`), tile shapes,
  connected areas (`connect.py`), painting (`paint.py`), saving (`save.py`),
  generators (`generate.py`), the Map menu (`mapops.py`), objects and
  scatter (`objects.py`), the real world (`realworld.py`), OpenStreetMap
  features (`osm.py`), new maps (`newmap.py`), importing from another mod
  (`modimport.py`)
- `m2studio/game/` also reads the mod's data files (`moddata.py`) and
  mercenaries, events and textures (`mercs.py`)
- `m2studio/check/` - Check map's rules (`rules.py`, `modrules.py`,
  `camprules.py`) and fixes (`fixes.py`)
- `m2studio/ui/` - the window; `systems.py` is the one-tab-per-system rail
- `tests/` - fixture, engine and window tests, benchmark

Dependencies: numpy, Pillow (HPND licence) and PySide6 (LGPL-3.0), all used as
installed; none are included here.
