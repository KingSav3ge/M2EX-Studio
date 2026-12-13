# M2EX Studio version history

## Stages

| Stage | What it added |
|---|---|
| 1 | Map files, provinces, the campaign file, painting, undo and saving |
| 2 | Check map with its fixes, and the Generate menu |
| 3 | The Map menu (delete province, resize, bundle), campaign objects and scattering, the Campaign tab, the real-world tools |
| 4 | Whole-mod checks, importing units and factions from another mod, the Characters tab, mercenary, event and texture checks, OpenStreetMap features, rotated real-world boxes, New map and campaign |
| 5 | Binary battle models (battle_models.modeldb), unit card checks |
| 6 | Reading the game's packs and compiled text, so vanilla files aren't reported missing |
| 7 | Editors for units, buildings, traits and ancillaries |
| 8 | Creating units, buildings, ancillaries and traits |
| 9 | Descriptions and pictures of whatever is selected in the editors |
| 10 | The Interface window: pictures, sprites, faction looks, text |
| 11 | The campaign HUD's layout |
| 12 | M2EX wasteland regions, and fixes from the first run on Windows |
| 13 | The faction editor; running the mod and reading its log |
| 14 | More unit and data checks, land detection from pictures, height scaling, generated rivers, map repairs |
| 15 | Faction editor finished, live log, checks for sounds, scripts and movies, climates by latitude |
| 16 | Signed heights (map_heights.hgt) |
| 17 | One tab per system |
| 18 | The Selection panel and selection export |
| 19 | The plugin system, the Forge plugin and its inbox |
| 20 | The Forge inbox reads the hosted Forge's own downloads |
| 21 | The Studio as a tool server for Claude and Codex (20 tools) |
| 22 | Campaign tools for the assistants (35 tools in all); then Codex setup, maps up to 4,095 tiles a side, ports placed on coast land |

The [handoff log](../HANDOFF.md) has the detail behind each change.

## Test records

Figures are as recorded at each stage. The raw logs are in `validation/`.

Stage 18 on Linux (Python 3.12, NumPy 2.3, Pillow 13, Qt 6.12 offscreen):
**232 tests pass, 7 external-fixture tests are skipped**. Selection tests cover
map/list/keyboard clicks, marker ownership, layer identities, signed heights,
view/undo refresh and explicit JSON copy/export. See
[the verification record](../validation/selection-stage18.md). This update has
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
