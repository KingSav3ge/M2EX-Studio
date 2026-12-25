# TWIT Agent for Codex

This Windows x64 bundle adapts TWIT Agent 1.7.4 for local Codex. It includes
TWIT 1.3.9 source from the TWIT-EMT repository, a private Python runtime,
the modding skill and references, 33 custom agents, six workflow skills, and an edit-backup hook.

## Install

Keep the extracted folder in a permanent location. In PowerShell, run

```powershell
.\Install-TWITCodex.ps1
```

The default installs to your Codex user configuration. Restart Codex, review
the hook if prompted, and invoke `$twit-setup`. Ask Codex to use
`twit-modder` for a modding job. The lead can use the named specialists when
delegation is requested. The skills also work in the main session.

For a single project, run

```powershell
.\Install-TWITCodex.ps1 --scope project --project 'C:\Path\To\ModRepo'
```

Codex loads project configuration from trusted projects. Restart Codex in
that project after installation. Reinstall if you move this bundle because
the server and hook use its absolute path.

If the TWEX integration (TWIT's name up to 1.3.3) is installed in the same scope,
the installer removes it and puts this one in its place.

## Workflows

Use `$twit-modding` for the full reference, `$twit-check` for a read-only
check, `$twit-triage` for crash investigation, `$twit-new-mod` for a new mod,
`$twit-script` for Squirrel work, and `$twit-changelog` for Discord-ready
release bullets. For example, ask Codex to use
`twit-modder` to check a named mod against its base game folder. Provide the
base data and relevant logs when available.

The `twit` MCP server exposes TWIT tools. The included `twit.cmd` is a CLI
fallback. Map tools require NumPy and Pillow. Run `$twit-setup` to check the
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

TWIT operations generally support a preview and a saved history entry. Some
operations act immediately, as described in the skill. The Codex hook backs
up eligible mod files before supported patch edits and blocks four critical
files (`descr_strat.txt`, `battle_models.modeldb` and the two font DB files)
until the user explicitly approves a hand edit. Each session's hand edits
appear in `twit history` and can be taken back with `twit undo`. See the skill's
`references/local-install.md` for the approval record and hook limitations.
The hook does not intercept every shell command or tool.

Preview installation with `--dry-run`. Use `--without-hook` to omit the
hook. Run `.\Install-TWITCodex.ps1 --uninstall` with the same scope to remove
managed integration files. Modified managed files cause the installer to
stop. When the Codex app has rewritten `config.toml` without the installer's marker
comments, the installer finds its own settings by their values and puts the
markers back. Configuration backups remain under the Codex home in
`twit-codex-backups`.

## In the TWIT-EMT repository

This folder is the adapter's source. The bundle adds `TWIT/` (TWIT's source),
`runtime/` (Python 3.12 with NumPy and Pillow) and `SOURCE-SHA256.json`.
From the repository, `bin/` and the tests use `../src`, and `install.py` uses
the Python that runs it when there is no `runtime/`.

- `codex/agents/*.toml` and `codex/skills/twit-modding/` (except
  `references/local-install.md`) are generated from the Claude plugin in
  `src/twit/agents/twit-agent/plugins/twit-agent` by `python codex-agent/sync.py`.
  Change the Claude files, then run it. `tests/test_codex_sync.py` fails while
  they differ. The "Codex integration" section of that skill is
  `templates/codex-integration.md`.
- The `$twit-*` skills, the hook, the installer and `local-install.md` are
  kept by hand. Keep the hook in step with the Claude plugin's `hooks/guard.py`.
- `python codex-agent/build_bundle.py RUNTIME OUT.zip` builds the bundle from
  the committed source.

## Credits and source

TWIT and the TWIT Agent are by KingSav3ge / Ian Cameron of T!DEMarch Studios.
The source in `TWIT` retains the original license, notices and credits,
including M2EX Studio, Warrior_Queen's tools, M2EX Script Templates and
Rovdyr's A World in Total War agents. TWIT is distributed under
CC BY-NC-SA 4.0 with its stated source-availability requirement. The Python
runtime includes its license in `runtime/LICENSE.txt`. Third-party packages
retain their respective licenses. Source archive hashes are recorded in
`SOURCE-SHA256.json`.

This is an unofficial adaptation. Game launches and engine builds require
the corresponding local game or build environment.
