# Engine builds: M2EX and REX

Both engines come from one private repository (the hub and Ian's patch notes name it
`Pannoniae/m2tw`, branch `2022`). **Privacy rule:** the engine source is private. Never copy
source, diffs of it, or patch hunks into a mod, a report, these notes or any repo. Quote file
names and commands only.

TWEX's engine tools plan and check, and since 0.5 `engine build --run` runs a build. Builds need
Windows + MSVC, and a run happens only on the user's machine with their yes. TWEX's build and
load test have not yet run against the real source or game.

| Step | With TWEX |
|---|---|
| Can this PC build? | `twex engine doctor` / `twex_engine_doctor` |
| Is the checkout complete? | `twex engine source DIR` / `twex_engine_source` |
| Commands in order | `twex engine plan DIR --game m2ex\|rex\|all --config C [--package] [--first-time]` / `twex_engine_plan` |
| Run the build | `twex engine build DIR [--method build.py\|msbuild] [--first-time] [--log FILE] --run` / `twex_engine_build` with `run` (a plan without it) |
| Does it load? | `twex test-load GAME --case menu,campaign,battle [--mod mods/MOD] [--runner wine] --run` / `twex_load_test` with `run` |
| Which build is installed? | `twex engine status GAME` / `twex_engine_status` |
| Install a built package | `twex engine install PACKAGE GAME [--save]` / `twex_engine_install` |
| Per-engine facts | `twex games` / `twex_games` |

## Prerequisites (Windows 10/11 x64)
- Visual Studio 2026, *Desktop development with C++*: toolset `v145`, Windows 11 SDK
  `10.0.26100.0`, ATL/MFC. The Preview MSVC toolset is optional: without it the build falls
  back to stable `v145` with a warning. English language pack (vcpkg needs it).
- Git (`git config --global core.autocrlf false` **before** cloning; `core.longpaths true`).
- NuGet: `nuget.exe`, or `msbuild <sln> /t:Restore /p:RestorePackagesConfig=true`.
  Not `dotnet restore` (the tree uses `packages.config`). **Caveat:** TWEX's first-time steps
  (in `engine plan` and `engine build --first-time`) still list `dotnet restore`; replace it with
  one of these.
- Python 3 and 7-Zip at `C:\Program Files\7-Zip\7z.exe`: only for `build.py` packaging.
- Space: ~25-45 GB for source + outputs (45-60 GB free advised), VS 15-23 GB, vcpkg cache ~6 GB.
  On Linux the Build Tool drives a Windows 11 VirtualBox VM (80-100 GiB free disk).
- Read access to the private repo (`gh auth login` or Git Credential Manager).

## Source and dependencies
1. Clone to a short path (e.g. `C:\dev\m2tw`), `git checkout 2022`. Not a shared folder or `\\wsl$`.
2. `bootstrap_vcpkg.bat`, then `vcpkg\vcpkg.exe install --triplet x64-windows-static-md` and
   `vcpkg\vcpkg.exe integrate install`.
3. NuGet restore from the repo root so `packages\` sits next to `romans.sln`.
4. Build `NvTriStrip` first (`msbuild <sln> /t:NvTriStrip /p:Configuration=C /p:Platform=x64`),
   then the solution with `/m`. TWEX's `--method msbuild` does this (NvTriStrip, BaseClasses, then
   the solution, with `/p:VcpkgInstalledDir=<repo>\vcpkg_installed\`). **Caveat:** neither TWEX
   method runs vcpkg install/integrate; add them on a first build.

| | M2EX | REX |
|---|---|---|
| Solution | `medieval2.sln` | `romans.sln` |
| Exe | `bin\medieval2\<Config>\M2EX.exe` | `bin\romans\<Config>\REX.exe` |
| Data root | `data_m2tw/` | `data_rtw/` (plus shared `data_shared/`) |
| Package | `M2EX.7z` | `REX.7z` |
| Steam app id | 4700 | 4760 |
| `build.py` key | `m2` | `rtw` |

x64 only. `medieval2.sln` also builds the modder `tools/`.

## Configurations
Fast (compile check, no PDB), Debug (stepping), **Release** (optimised, W4 warnings; default
for testing), Bench (profiling), **Retail** (shipping, LTCG, asserts logged not shown). Iterate
in Fast/Release; Retail relinks the whole program each time. Clang/sanitizer configs need
ClangCL and are not supported by the Build Tool.
- Packaging: `py build.py all --build` (Retail, always packs); `py build.py m2 --release --build --pack`;
  `--debug` likewise. `build.py` cannot select Fast/Bench; copy their exe yourself.
  (TWEX also offers `--steam`; that flag is not in the Build Tool docs: unverified.)
- Build Tool runs (`build-rex-m2ex.cmd [Config] [all|romans|medieval2]`, default Debug) give
  `<GAME>-<Config>.7z` or `.zip` plus SHA-256 sums.

## Installing a build into a game folder
- A package holds the exe, `.xdb` (Retail), runtime DLLs, `steam_appid.txt`, `tools/`, data.
- A plain MSBuild build does **not** copy `runtime\*` next to the exe (only builds inside
  Visual Studio do): copy it, or the exe will not start.
- Build Tool Windows manager: unpacks the newest `REX-*.7z`/`M2EX-*.7z` into a managed copy
  (`%LOCALAPPDATA%\M2TW-Build-Manager\installs\<game>`), checks exe + `steam_appid.txt`, logs
  `installs.json`. Steam libraries are refused by default.
- TWEX `engine install`: give an unpacked package folder; dry-run plan first; program files only
  unless `data` is set; refuses the wrong game's folder; replaced files go to history (`twex undo`).
- **Which build is installed:** the exe carries `development x64 <commit>` (also in
  `system.log.txt`). `twex engine status` or the hub's `rex_testhub check --game-dir` read it and
  match the build matrix. Record that hash with every test.

## Launching a mod
| | M2EX | REX |
|---|---|---|
| Mod folder | `<game>\mods\<mod>\` | path given to `-mod:` (TWEX assumes `<game>\<mod>`; Build Tool tests used `mods/R2`) |
| Start | `M2EX.exe @mods\<mod>\<mod>.cfg` or `--features.mod=mods/<mod>` | `REX.exe -mod:<mod>` |
| Straight to campaign | `--misc.bypass_to_strategy=<campaign>` | `-strat:<campaign>` (needs `-mod:`; use `-mod:data` unmodded) |
| Windowed (tests) | `--video.windowed` | `-ne -nm -screen_res:1024,768` |
| Script switches | dotted (`--script.extra_dir`) | single dash (`-script_extra_dir:`) |

Run from the game folder. `twex play MOD [--base-data GAME]` prints the command (`--start` runs
it); there is no MCP tool for it. `twex_load_test` starts the game unattended for a load check. Mod folder names must have no spaces.

## Common build failures
| Symptom | Fix |
|---|---|
| `MSB8020`, v145 missing | install VS 2026 C++ workload |
| `C1083 boost/...`, `fmt/...` | vcpkg install/integrate; pass `/p:VcpkgInstalledDir=<repo>\vcpkg_installed\` (parent dir, trailing `\`) |
| `C1083 lua.hpp` | trailing backslash missing on `VcpkgInstalledDir` |
| `C1083 unity_*.cpp` after a pull | delete `obj\romans`, `obj\medieval2`, rebuild |
| `d3dx9.h` not found | NuGet restore from repo root |
| `strmbasd.lib` | build `BaseClasses` once |
| `LNK1181 NvTriStrip64d.lib` | build NvTriStrip first |
| path too long / `MSB3491` | short root, enable LongPathsEnabled |
| first fresh build stops early | run it again (vcpkg bootstrap) |
| builds but won't start | copy `runtime\*`; Debug M2EX needs MFC redistributable |
| Shaders clean deleted `.cso` | `git checkout -- src/core/graphics/shaders` |

## Applying engine patches (e.g. Ian's eight, 2026-12-17)
Status: **not compiled, not tested, not pushed.** Base: branch `2022` at `6a1da7930d54`
(older than the builds in the hub matrix, so newer heads may not apply cleanly).
1. In a private local clone: `git checkout -b <topic> 6a1da7930d54`, then `git am <file>.patch`.
2. Overlaps: `suc`, `surnames`, `debt` all touch the `descr_caps_ex` parser; `abdicate`,
   `annex`, `civilwar` share faction/scripting files. Apply one at a time and resolve by hand.
   (`git am --3way` may help: general git advice, not from the sources.)
3. Build every affected port (all but `realm` touch both), Release first.
4. Regenerate script docs from the port's data folder:
   `M2EX.exe --generate-script-docs <repo>/docs/scripting/generated`,
   `REX.exe -generate-script-docs:<repo>/docs/scripting/generated`; confirm with
   `--check-script-docs` / `-check-script-docs:`.
5. Switches (`outside_family_succession`, `keep_descr_strat_surnames`, `ai_disband_when_broke`)
   default off; test on and off. Follow the README's validation plan in both games, and after
   each test save, reload and end a turn.
6. Push nothing without the maintainer's word.

## Sources and credit
Adapted and summarised from: M2TW Build Tool (BUILD-GUIDE, README, TLDR, windows/README,
engine-modding tutorials) and REX/M2EX Feature Testing Hub, both by unlimited-fun-ship-it
(Warrior_Queen), CC BY-NC-SA 4.0 + source availability; TWEX source (Ian's/our own work);
Ian's engine patch README (Ian's/our own work).
