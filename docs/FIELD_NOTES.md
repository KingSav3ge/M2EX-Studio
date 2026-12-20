# Field notes: twex 0.3.0 used on real files

2026-12-19. Everything ran on copies in a scratch folder; no reference clone was written to.
The base data was the engine repository's own data trees (`data_rtw`, `data_m2tw`), which are
overlays on the retail games: they have the campaigns, the faction file (Rome) and the building
file (Medieval II), but no `descr_regions.txt`, no unit file and no map images. So what follows
proves the campaign, faction, script and file rules on real data, and proves nothing about the
region, unit and building rules beyond the project's own test mods. Nothing was run in a game.

## What was done

| Job | Result |
|---|---|
| Check the engines' four campaigns (Rome, Barbarian Invasion, Alexander, Medieval II) and the REX example mod `hellenic_league` | No fatal or error findings. The first runs found six kinds of line the lint did not know (BI and Alexander headers, `fort` with a culture, siege equipment); the lint was taught them |
| REX mod `gaul_rising` from nothing, with the engine's imperial campaign | 4 files created; 21 factions and 96 settlements read; check clean on the files present |
| Edit it: Gaul's money and the start date | Exactly two lines differ from the original (`diff`), line endings kept |
| An edit naming a region that doesn't exist | Refused, nothing written, exit code 2 |
| Simulate it | Refused without map files, with the reason; ran with `--adjacency complete` (10 campaigns of 30 turns) |
| M2EX mod `northern_crown` from nothing, as a script plugin | 6 files created |
| Edit it: England's money, war with Scotland | Two lines differ; the relationship line touched was rewritten with tabs |
| Convert a text campaign script into the mod | Module and the converter's compatibility table saved; 1 monitor, 8 conditions mapped |
| Damage a copy of `hellenic_league` three ways, then triage | All three found: the missing list (fatal, fix offered), the unknown faction (fatal), the UTF-8 strings file (warning, fix offered) |
| `fix all --save`, then `undo` | Two fixed; the unknown faction left for a person; undo put the damaged files back byte for byte |
| `engine source` on the partial checkout | Correctly reported incomplete (no solutions, `src/`, `runtime/`) |
| `engine plan` for REX, Release, packaged, first time | 4 steps in order with reasons; marked as not runnable on this machine |

## What the work found in twex itself

1. **The UTF-16 fix never ran.** It looked for the `text` folder with a function that finds
   files. Fixed, with a test.
2. **Only the unit-names file had its encoding checked.** The damaged `expanded_bi.txt` went
   unseen. Every strings file under `data/text` is now looked at. The severity is a warning,
   because whether the EX engines insist on UTF-16 as the original games do is not confirmed.
3. **A clean check on a partial tree looked like a pass.** The report now lists
   `files_not_found` and says nothing depending on them was checked.
4. **Removing a campaign list leaves its factions unlisted.** The first fix adds the list
   empty; a second fix, added since, lists the factions that have a section and no list as
   nonplayable, and leaves one that no file defines for a person. Fixes used to be planned
   each from the file on disk, so two fixes of one file would have overwritten each other;
   they now run one after another on the result so far.

## What the work found about the engines

- **The Squirrel API file twex ships is well behind the engine.** Against the engine's
  generated Medieval II file: 150 classes and 2,994 members shipped, 190 and 3,757 in the
  engine; 764 members and 40 classes are missing from the shipped file, and 1 shipped member is
  no longer in the engine. `twex script api-diff shipped m2ex` shows them.
- **The two ports' API files differ.** Medieval II has 75 members Rome lacks (26 building
  capabilities, the `animations`, `campaignVoice` and `unitAudio` tables, 7 character types, 6
  special abilities); Rome has 7 that Medieval II lacks (five `weapon...` building capabilities,
  the `senate` message kind, `moveAndShoot`). `twex script api-diff m2ex rex` lists them, and
  `--api-file rex` makes `script api` and `script check` read the port's own file.
- **Event counts differ by port** in the vocabulary carried from the Build Tool (Rome 262,
  Medieval II 221, 139 in both); `twex script compare` lists what each lacks.

## Deus Lo Vult: Ascendance (the owner's M2EX mod)

`KingSav3ge/Deus-Lo-Vult` at 839c9d4 was cloned read-only as a reference; nothing in it was
changed. It is the first complete M2EX data set twex has met: 202 factions, 876 settlements,
978 regions, a 17,000-line unit file and a 6 MB model database. The map layers in the checkout
are Git LFS pointers, so the map itself was not read.

The first `twex check` of its installed-mod snapshot (`snapshots/20261215/live-mod`) reported
1,187 fatal findings on a mod that runs. All of them were faults in twex's readers:

| Reported | Cause in twex | Now |
|---|---|---|
| 513 settlements in regions "not in descr_regions.txt" | The reader did not know the `legion: <name>` line that follows a region's name here | Skipped; all 978 regions read |
| 674 units with soldier models "not in battle_models.modeldb" | The model-name pattern wanted the name alone on its line; real entries carry numbers after it | A length-checked reader of the file's strings |
| 44 "unknown relationship" lines | `client_of` and `protectorate_of` were not known | Read, editable, and taken as allied by the simulator |
| Factions after the rebels' section | A Rome rule applied to Medieval II | Rome only |

After the fixes, the same check takes under two seconds and reports four things, which look
real and are for the mod's owner to judge:

1. `export_descr_unit.txt` lines 6546 and 6581: two units share the dictionary
   `Norse_Swordsmen`, so they share a name and card.
2. `data/text/english/shortcut.txt` is UTF-8 where the other 23 strings files are UTF-16.
3. 102 regions in `descr_regions.txt` have no settlement in the campaign (Cuenca, Lipari,
   Edessa, Kassandreia, Melos, Andros, ...). Harmless if their colours are not on
   `map_regions.tga`; the map was not available to tell.
4. 162 building trees, where the original game stops at 128 (a note: M2EX is expected to allow it).

### Later the same day: the map, references, scripts

The older root `data/` tree was copied to a scratch folder and its `map_regions.tga` (4080 x
2040, 25 MB) fetched from Git LFS into the copy. New rules were written against it and against
the snapshot, and kept only where they raised no false alarm on the running mod:

- **Map rules.** The scan of the whole picture takes about a second. On the root tree: 26 of
  1,833 regions have no tile on the map (Lipari, Agde, `England_Province`, `France_Province`,
  `New_Province10`, ...), and 4 wasteland or study regions have no settlement tile. Everything
  else matches: every other colour on the map is a region, one settlement tile each.
- **Reference rules.** Traits, ancillaries and resources in `descr_strat.txt`, mercenary units
  and regions, win conditions, region creators, rebel types, religions, rebel units: no
  finding on the snapshot. Six regions share the settlement name `wasteland` (a warning).
- **Campaign script.** 69,755 lines: no unknown event, no unknown condition.
- **Simulator.** Ran on the root tree with real adjacency from the map (506 settlements).
- **Porting report to REX** (`twex port-report`, with the engine's two API files): the
  campaign script uses 1 event and 2 conditions Rome lacks (`PreFactionTurnStart`;
  `FactionBuildingExists`, `FactionReligion`; 35 uses), and `descr_strat.txt` has 328 lines
  written Medieval II's way (202 `ai_label`, 55 castles, 44 vassal relationships, 26
  `denari_kings_purse`). Its 93 `.nut` files use no API member that Rome's file lacks outright;
  150 lines use members the shipped file marks "Medieval II only" (`turmoil`, `piety`,
  `crusade`, ...), which Rome's generated file still lists; what they do on Rome was not tested.

The older root `data/` tree with campaign `Ascendance_Editing` reads too (27 factions there
start with no settlement and no character, which matches its "source only" description).

## Proposed to the engine team (nothing was changed or pushed)

- Name the engine commit inside the generated `api.d.nut`, so a tool can say which build an API
  file describes. Today the file carries none.
- Publish the two generated API files (they hold declarations, not engine code) where
  `squirrel-api-documentation` can pick them up per port, so tools need no source access.
- Say in the documentation whether strings files must be UTF-16 on the EX engines.

## Not possible here

- Cloning the engine repository: it was readable one file at a time only, so no `src/`, no
  solutions, no history. No engine change was made or tested.
- Building either engine: needs Windows with MSVC.
- Running either game: no game files.
