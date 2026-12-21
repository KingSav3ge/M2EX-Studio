# TWEX Agent for Codex

This Windows x64 bundle adapts TWEX Agent 1.7.0 for local Codex. It includes
TWEX 1.2.9 source from the TWEX-EMBT repository, a private Python runtime,
the modding skill and references, 32 custom agents, five workflow skills, and an edit-backup hook.

## Install

Keep the extracted folder in a permanent location. In PowerShell, run

```powershell
.\Install-TWEXCodex.ps1
```

The default installs to your Codex user configuration. Restart Codex, review
the hook if prompted, and invoke `$twex-setup`. Ask Codex to use
`twex-modder` for a modding job. The lead can use the named specialists when
delegation is requested. The skills also work in the main session.

For a single project, run

```powershell
.\Install-TWEXCodex.ps1 --scope project --project 'C:\Path\To\ModRepo'
```

Codex loads project configuration from trusted projects. Restart Codex in
that project after installation. Reinstall if you move this bundle because
the server and hook use its absolute path.

## Workflows

Use `$twex-modding` for the full reference, `$twex-check` for a read-only
check, `$twex-triage` for crash investigation, `$twex-new-mod` for a new mod,
`$twex-script` for Squirrel work, and `$twex-changelog` for Discord-ready
release bullets. For example, ask Codex to use
`twex-modder` to check a named mod against its base game folder. Provide the
base data and relevant logs when available.

The `twex` MCP server exposes TWEX tools. The included `twex.cmd` is a CLI
fallback. Map tools require NumPy and Pillow. Run `$twex-setup` to check the
available tools. NumPy and Pillow are included in the private runtime.
If they are missing, re-extract the bundle into a permanent folder and run
the installer again. An optional repair using a separate Python 3.12
installation with pip is

```powershell
py -3.12 -m pip install --target .\runtime\Lib\site-packages 'numpy>=1.24' 'Pillow>=9.5'
```

This repair requires internet access unless the packages are already
available locally. Restart Codex after changing the runtime.

Run the offline adapter checks with

```powershell
& .\runtime\python.exe -B .\tests\test_codex_integration.py
```

## Edits and undo

TWEX operations generally support a preview and a saved history entry. Some
operations act immediately, as described in the skill. The Codex hook backs
up eligible mod files before supported patch edits and blocks four critical
files (`descr_strat.txt`, `battle_models.modeldb` and the two font DB files)
until the user explicitly approves a hand edit. Each session's hand edits
appear in `twex history` and can be taken back with `twex undo`. See the skill's
`references/local-install.md` for the approval record and hook limitations.
The hook does not intercept every shell command or tool.

Preview installation with `--dry-run`. Use `--without-hook` to omit the
hook. Run `.\Install-TWEXCodex.ps1 --uninstall` with the same scope to remove
managed integration files. Modified managed files cause the installer to
stop. When the Codex app has rewritten `config.toml` without the installer's marker
comments, the installer finds its own settings by their values and puts the
markers back. Configuration backups remain under the Codex home in
`twex-codex-backups`.

## In the TWEX-EMBT repository

This folder is the adapter's source. The bundle adds `TWEX/` (TWEX's source),
`runtime/` (Python 3.12 with NumPy and Pillow) and `SOURCE-SHA256.json`.
From the repository, `bin/` and the tests use `../src`, and `install.py` uses
the Python that runs it when there is no `runtime/`.

- `codex/agents/*.toml` and `codex/skills/twex-modding/` (except
  `references/local-install.md`) are generated from the Claude plugin in
  `src/twex/agents/twex-agent/plugins/twex-agent` by `python codex-agent/sync.py`.
  Change the Claude files, then run it. `tests/test_codex_sync.py` fails while
  they differ. The "Codex integration" section of that skill is
  `templates/codex-integration.md`.
- The `$twex-*` skills, the hook, the installer and `local-install.md` are
  kept by hand. Keep the hook in step with the Claude plugin's `hooks/guard.py`.
- `python codex-agent/build_bundle.py RUNTIME OUT.zip` builds the bundle from
  the committed source.

## Credits and source

TWEX and the TWEX Agent are by KingSav3ge / Ian Cameron of T!DEMarch Studios.
The source in `TWEX` retains the original license, notices and credits,
including M2EX Studio, Warrior_Queen's tools, M2EX Script Templates and
Rovdyr's A World in Total War agents. TWEX is distributed under
CC BY-NC-SA 4.0 with its stated source-availability requirement. The Python
runtime includes its license in `runtime/LICENSE.txt`. Third-party packages
retain their respective licenses. Source archive hashes are recorded in
`SOURCE-SHA256.json`.

This is an unofficial adaptation. Game launches and engine builds require
the corresponding local game or build environment.
