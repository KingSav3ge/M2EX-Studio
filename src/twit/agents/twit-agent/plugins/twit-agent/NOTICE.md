# Credits and sources

**The TWIT Agent** (twit-agent) is a Claude Code plugin by
KingSav3ge / Ian Cameron of T!DEMarch Studios. It drives **TWIT** (Total War Interactive Tool: Engine &
Mod Building Tool), Ian's open-source toolkit, and its knowledge comes from these works:

| Work | Author | Licence | How it is used here |
|---|---|---|---|
| TWIT (Total War Interactive Tool: Engine & Mod Tool) | KingSav3ge / Ian Cameron of T!DEMarch Studios and contributors | CC BY-NC-SA 4.0 plus source availability | The agent's tools (MCP server and CLI); its nine specialist agent files are the starting point of this plugin's nine specialists |
| M2EX Studio | KingSav3ge / Ian Cameron of T!DEMarch Studios | Under TWIT's terms at its author's direction | Map, campaign and unit knowledge; the `studio_*` tools, part of TWIT since 0.5 (and of Ian's M2EX Studio plugin) |
| M2EX Script Templates and Squirrel scripting guide | T!DEMarch Studios / Ian Cameron | MIT | Scripting knowledge and conventions, summarised |
| M2TW Build Tool | Warrior_Queen (unlimited-fun-ship-it) | CC BY-NC-SA 4.0 plus source availability | Engine build knowledge, summarised |
| REX / M2EX testing hub | Warrior_Queen | CC BY-NC-SA 4.0 plus source availability | Testing method and evidence levels, summarised |
| REX Squirrel guide | Warrior_Queen, based on work by Eduardo Sousa and Komissar | CC BY-NC-SA 4.0 plus source availability; the underlying material stays its authors' | Scripting patterns, summarised |
| Squirrel API documentation (`api.d.nut`) | Warrior_Queen; generated from the engine | CC BY-NC-SA 4.0 plus source availability | API map, summarised; lookups go through TWIT |
| REX & M2EX menu, campaign and battle UI editor | Warrior_Queen | CC BY-NC-SA 4.0 plus source availability | UI file knowledge, summarised |
| Total War Script Converter | Warrior_Queen | CC BY-NC-SA 4.0 plus source availability | Conversion knowledge, summarised; conversions go through TWIT |
| A World in Total War: nine development agents | Rovdyr (Rovdyr740) | No licence file: method and facts only, rewritten | The specialists' method, rewritten in this project's words (as in TWIT) |
| M2EX engine source (KingSav3ge/m2tw, branch 2022; private) | The M2EX engine's authors | Private: facts only | How the engine reads the campaign and battle AI files, in campaign-and-battle-ai.md and the twit-ai-tuner, twit-cai-designer and twit-bai-designer, written in this project's words; no code copied |
| Our own AWiTW 0.9.2 fixes and the DLVA RoQ port work order | T!DEMarch Studios with Claude | This project's terms | Lessons, summarised |

Each reference file in `skills/twit-modding/references/` names its sources at its end and is
marked "adapted and summarised". No code or text was copied from the M2EX/REX engine source,
which is private, and this plugin ships no game data.

This plugin is a modified, adapted work of the CC BY-NC-SA 4.0 works above and is shared under
the same terms (see [LICENSE.md](LICENSE.md)): free of charge, with credit, with its complete
source (this folder is its source).
