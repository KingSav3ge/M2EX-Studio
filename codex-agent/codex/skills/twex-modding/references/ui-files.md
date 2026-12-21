# UI files: menus, campaign and battle interface

## Facts both sources agree on

- **Campaign and battle HUD positions are fixed in the engine.** A mod changes *what* is drawn, not *where*. Layout is 1024 x 768, stretched to the screen. The HUD's top = 768 minus `STRAT_HUD_LEFT`'s height (587 stock), so a taller or shorter left sprite moves the HUD. The panels (`STRAT_HUD_LEFT/_MIDDLE/_RIGHT`) sit side by side at their sprite widths; buttons keep engine places.
- **Sprite sheets (`*.sd.xml`)** hold `<sprite name x y w h [alpha]>` inside `<page file="x.tga" w h>`; x/y/w/h are **atlas coordinates on the TGA page**, not screen positions.
  - Medieval II / M2EX: `ui/strategy.sd.xml`, `ui/shared.sd.xml`, `ui/battle.sd.xml`. Pages in `ui/<culture>/interface/` or `ui/`.
  - Rome / REX (the UI editor's targets): `strat3.sd.xml`, `shared2.sd.xml`, `radar.sd.xml`; pages in `data/ui/<culture>/interface/`, falling back to `roman`.
- **Menu screens (Rome/REX)** are `.lnt` layouts. Piece `x/y/width/height` **are** screen positions; `<texture>` blocks name TGAs in `data/menu/` or `data/menu/textures/`. Medieval II front end: not checked.

## With TWEX (0.5 and later)

- **Old binary sprite sheets:** Medieval II shipped `.sd` (version 6) and Rome `.rsd` (versions 2 to 5); the EX engines read the version-7 `.sd.xml`. `twex ui sprites FILE.sd` reads a binary sheet as it is, and `twex ui sd-to-xml FILE.sd` (`twex_ui_sd_to_xml`) writes the `.sd.xml` beside it, a dry run until `--save`. Works offline; the engine's own `ui_unpack` needs the game running.
- **Rome sprite sheets:** `twex ui sprites FILE` (`twex_ui_sprites`) lists each page and the sprites cut from it, and sprites off their page; `twex ui set-sprites FILE '[{"name":..,"x":..,"y":..,"w":..,"h":..}]'` (`twex_ui_edit_sprites`) moves or resizes them, a dry run until `--save`.
- **Rome menu layouts:** `twex ui layout FILE` (`twex_ui_layout`) lists pages and pieces; `twex ui set-layout FILE '[{"piece":..,"x":..,"y":..}]'` (`twex_ui_edit_layout`) moves or resizes pieces, a dry run until `--save`.
- Both rewrite only the numbers that change, back up the file and can be undone (`twex undo`). From Warrior_Queen's UI editor; not yet tried on Rome's real files in game.
- **Medieval II's interface** (pictures, text, the HUD): the Interface editors on the window's Map page (M2EX Studio's), driven by a person.

## Other UI levers (M2EX, per M2EX Studio)

- **Pictures** (cards, buildings, portraits, symbols, loading and menu pictures): replace at the **same path in the mod, same size, TGA, alpha as the original**.
- **Faction looks**: colours, `loading_logo`, `symbol`, `standard_index`, `logo_index` in `descr_sm_factions.txt`.
- `disable_ui <element>` in `campaign_script.txt` hides campaign elements.
- Classic/HD style: UI section of `descr_toggles_ex.txt`, needs `enable_file_toggles true` in `descr_caps_ex.txt`.
- **Controls** (AWiTW 0.9.2 lesson): a key set in `descr_shortcuts.txt` must sit **before the `mappings` section** (after it, the game didn't start). Options > Controls lists only the sets in `preferences\keys.dat`, which gets the first two; a third must be added there too.

## The UI editor (Warrior_Queen's experiment)

`rex-m2ex-menu-campaign-battle-ui-editor`: PyQt5 (`improved4/main.py`) or Tk (`total_war_ui_studio-v0.0018.py`), Pillow. Its author is **not sure its saves show in game**.
- `improved4`: assembles the campaign HUD from sd.xml sprites; its `hud_layout.json` is **never read by the game**. Edited crop rectangles save into the sd.xml (`.bak` first).
- v0.0018 ("RTW Sprite & HUD Studio"): sprite browser, atlas-box repacking, HUD mock-up (reference only), `.lnt` piece editing; `.bak` on save.
- Rome-first; M2EX support is nominal.

## Cautions

- Moving an sd.xml box changes which pixels are cut, not where the piece appears.
- The UI editor rewrites sd.xml via ElementTree (comments and layout may go); diff afterwards. TWEX's `twex_ui_edit_*` and M2EX Studio edit line by line.
- Edit mod copies only; test in game.

## Sources and credit

Adapted and summarised from the **UI editor** by Warrior_Queen (unlimited-fun-ship-it), CC BY-NC-SA 4.0 + source availability; **M2EX Studio** by Ian Cameron (KingSav3ge) (`edit/sprites.py`, `hudlayout.py`, `uiscreen.py`, GUIDE; HUD rules credited there to the RTW-M2TW Campaign Editor); AWiTW 0.9.2 patches. Unverified: compiled `.sd` files in Medieval II; `.spr` files are battle-model sprites, not UI.
