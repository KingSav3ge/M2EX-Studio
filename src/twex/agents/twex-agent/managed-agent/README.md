# The same agent on the Claude Platform (Console)

`agents/twex-modding-agent.md` is an updated definition of your Console agent "M2EX Studio
Modding Agent" (`agent_01EiixyfePgTXGiK3fexfR5P`, version 6), in the file format `ant apply`
reads: the YAML at the top is the agent's settings, the text below it is the system prompt.

What changed from version 6:
- The system prompt keeps its mission, credits, reference repositories and rules, and adds the
  modding knowledge, safety rules, job steps and reporting of the Claude Code agent, adapted to a
  cloud container (TWEX's command line instead of its MCP tools; no game, no Studio, no Windows).
- A new skill, `twex-modding`, is added from this zip (`../plugins/twex-agent/skills/twex-modding`).
- Unchanged: model `claude-fable-5-2` at medium effort, the advisor, the GitHub MCP server, your
  custom skill `skill_01CtrgvWGBcG4QTK5cLWzCNc` and the xlsx, pptx, pdf and docx skills, and the
  tool settings (web search and web fetch off).

Nothing here has been applied to your Console, and the file has not been through `ant`; only its
YAML was checked.

## Applying it

You need the `ant` CLI 2.18.0 or later, signed in with `ant auth login` (your Claude Console
account). From the folder that holds this README:

```
ant apply --dry-run -v agents/twex-modding-agent.md
```

Read the plan it prints. Then run the same command without `--dry-run`, and answer yes.

`ant apply` creates a new agent the first time, because it has no record (`claude-lock.json`)
tying this file to your existing agent; it also uploads the `twex-modding` skill. If you would
rather update the existing agent in place, open it in the Console, paste the text below the
second `---` line as its system prompt, and add the `twex-modding` folder as a custom skill.

## Giving it TWEX

A Console agent works in a cloud container, so it needs a copy of TWEX there: attach the TWEX zip
to the session, or give it TWEX's repository through GitHub once it is on GitHub. Its prompt tells
it to `pip install` TWEX and run TWEX's tests before relying on it.
