# TWEX 0.6.1: TWEX and the M2EX agent in step

Asked by Ian: "Sync TWEX and the M2EX Agent that now also resides within it".

## The M2EX modding agent, 1.1.0

The agent TWEX ships (m2ex-agent, by KingSav3ge / Ian Cameron of T!DEMarch Studios) was written
against TWEX 0.4.0. Version 1.1.0 describes TWEX 0.6:

- **Its tool map** (`skills/m2ex-modding/SKILL.md`) names all 44 `twex_*` tools and every `twex`
  command, with what each takes, and the map editor's 35 `studio_*` tools: the map editor
  (`studio_*`, `twex map`), running builds (`twex_engine_build`), load tests (`twex_load_test`),
  building archives and reading `.strings.bin`, Rome's sprite sheets and menu layouts
  (`twex_ui_*`), the simulator's parts and `--without`, and the agent's own `twex_agents_*` tools.
- **Its recipes and prompts** use them: armies, resources, forts and diplomacy through the map
  editor's campaign tools; map pixels through `studio_*` in TWEX (no longer only on Ian's PC);
  builds and load tests run only on the user's machine and their yes.
- **`twex-coverage.md`** lists only what TWEX 0.6 still doesn't do; **`TWEX-FEEDBACK.md`** marks
  which of its findings 0.5 and 0.6 covered or partly covered.
- The lead, eight specialists, `/m2ex-agent:setup`, the README, NOTICE and the Console agent were
  updated to match; the self-test now also checks the `studio_*` tools it names and that TWEX is
  at least the version its tool map was written for.
- The standalone zip and the copy in TWEX are the same folder and the same version.

## A test that keeps them in step

`tests/test_agent_sync.py` fails when:
- the agent names an MCP tool (`twex_*` or `studio_*`) or a `twex` command TWEX doesn't have
  (`twex script compat` is allowed: the agent names it as a gap);
- the skill's tool map leaves out an MCP tool or command TWEX has, or the skill never names one of
  the map editor's tools;
- the tool counts it states, the TWEX version its tool map is for, or the agent's version in its
  manifests, README and TWEX's README and NOTICE disagree;
- the agent's own `tools/selftest.py` fails against this TWEX.

## Not changed

TWEX's commands and tools are as in 0.6.0. The TWEX gaps the agent reports are still open unless
TWEX-FEEDBACK.md says otherwise.
