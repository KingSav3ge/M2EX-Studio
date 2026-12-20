# TWEX 0.8.2: the two 0.8.1s in one

Two TWEX 0.8.1s were made on 2026-12-20, both on 0.8.0: one while tuning A World in Total War
(AWiTW) and one while checking Deus Lo Vult: Ascendance (DLVA). This version holds both
([CHANGES-0.8.1.md](CHANGES-0.8.1.md) lists what each added).

## The simulator's two readings of the campaign AI

Both versions made the simulator read each faction's campaign AI label, in different ways, under the
same part name. Now:

- `cai` (on by default; the AWiTW version): each turn the label decides, in the simulated situation,
  whom to invade, when to make peace, whom to court and how many units to keep home.
- `cai_scale` (off by default; the DLVA version): the label is surveyed once and the simulator's own
  war, peace, alliance and betrayal odds are scaled by it, with a preference by religion.

They model the same thing, so `cai_scale` runs only with `cai` off; with both switched on, its line in the
result's `parts` says why it stayed off. To get the DLVA version's simulation:
`twex sim baseline MOD --without cai --with cai_scale` (also `sim run`, `batch`, `diff`).

- New: `--with PARTS` switches on parts that are off by default. In the window, the Simulate tab
  lists both parts.

## Kept from both

- `twex sim baseline` and `sim baseline-compare` (AWiTW version), with their MCP tools and window box.
- Counters set by historic events in `descr_events.txt`, and named whole in a script's string (both;
  the two fixes for historic events were the same and are now one).
- `twex ai bai-set` replaces a single value when it writes per-difficulty values (DLVA version).
- Attribute typo advice, building levels written with commas, campaign AI globals read with `atof`,
  the stalemate_peace knob for AI presets (AWiTW version).

## The TWEX Agent 1.3.2

The tool map names both parts and `--with`. Nothing else changed.

## Which results change

- Simulations made with the DLVA version (part `cai` = the scaled reading) come out the same in 0.8.2
  with `--without cai --with cai_scale`; with the defaults they change, because the default reading is
  now the other one.
- Simulations made with the AWiTW version come out the same with the defaults.
- Checked run for run: two seeded 30-turn campaigns of an AWiTW test copy gave byte-identical rankings
  and event counts in the DLVA version and in 0.8.2 with those switches, and in the AWiTW version and
  in 0.8.2 with the defaults.

## Tested

607 tests pass, 20 skipped, on Linux with PySide6 6.12.1 (window tests included). New:
`tests/test_sim_cai_parts.py` (both parts, the gate between them, baselines are repeatable) and two tests
in `tests/test_sim_cai.py` (`--with`). Not run on Windows or against the game.
