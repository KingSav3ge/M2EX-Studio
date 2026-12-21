"""Total War Extended: Engine & Mod Building Tool (twex).

A new, single tool for Medieval II: Total War on M2EX and Rome: Total War on REX: a headless core
library, a CLI, an MCP server and a window. It was built from the contributing works in CREDITS
and ALSO_BUILDS_ON, reworked and extended into one design.
"""

__version__ = "1.2.9"

PROJECT = "Total War Extended: Engine & Mod Building Tool"

SUMMARY = ("TWEX is a new tool of its own for modding Medieval II on M2EX and Rome on REX. It was built from the contributing works credited here: their code, formats and methods, reworked and extended into one design.")

#: Shown by "twex about", the MCP server and the window's About tab.
CREDITS = [
    {
        "work": "M2EX Studio",
        "by": "KingSav3ge / Ian Cameron of T!DEMarch Studios",
        "url": "https://github.com/KingSav3ge/TWEX-EMBT/tree/8282263",
    },
    {
        "work": "M2TW Build Tool",
        "by": "Warrior_Queen",
        "url": "https://github.com/unlimited-fun-ship-it/m2tw-build-tool",
    },
]

ALSO_BUILDS_ON = [
    {"work": "M2EX Script Templates", "by": "KingSav3ge / Ian Cameron",
     "url": "https://github.com/KingSav3ge/M2EX-Script-Templates"},
    {"work": "M2EX engine patches (descr_caps_ex.txt keys read only by a patched build)",
     "by": "KingSav3ge / Ian Cameron", "url": "https://github.com/KingSav3ge"},
    {"work": "The TWEX Agent (twex-agent), shipped in src/twex/agents",
     "by": "KingSav3ge / Ian Cameron of T!DEMarch Studios", "url": "https://github.com/KingSav3ge"},
    {"work": "Total War Script Converter, REX Squirrel guide, REX/M2EX UI editor, REX/M2EX testing hub",
     "by": "Warrior_Queen", "url": "https://github.com/unlimited-fun-ship-it"},
    {"work": "REX and M2EX (facts read from the engine's parsers and generated script API)",
     "by": "Pannoniae and the REX/M2EX team",
     "url": "https://github.com/Pannoniae/rex"},
]


def about() -> dict:
    return {"project": PROJECT, "version": __version__, "summary": SUMMARY, "credits": CREDITS,
            "also_builds_on": ALSO_BUILDS_ON,
            "note": "Unofficial fan tool. Not affiliated with Creative Assembly, SEGA or Feral."}
