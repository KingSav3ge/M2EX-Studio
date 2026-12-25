# Contributing

Thanks for helping. This project serves two groups, and changes should keep both in mind:
the M2EX/REX engine teams, and modders, including people making their first mod.

## Setting up

```
python -m pip install -e .
python -m unittest discover -s tests -t .
python -m pyflakes src/twit tests | grep -v vendor
```

The core needs only Python 3.10+. Keep it that way: optional extras (NumPy, a GUI toolkit) must
stay optional, so the CLI and MCP server run anywhere.

## Rules

1. **Never damage a mod.** Reading code must not write. Writing code must show what it will
   change, back up each file it replaces, and be undoable. Tests work on temporary copies.
2. **Keep M2EX and REX apart where they differ.** Put the difference in `games.py` or in a
   format reader, name it in a comment, and test both games.
3. **Core first.** A feature goes in the library, gets a function in `actions.py` that takes
   and returns plain data, and the CLI, MCP server and window call that function. No logic
   that exists only in a window or only in a command. Anything that writes returns a save plan
   and takes a save flag.
4. **JSON out.** Commands return plain data with stable names. Text output is a view of it.
5. **Say what isn't known.** A reader that can't understand a line reports it with its line
   number. The simulator lists its assumptions in every result.
6. **Tests with every change**, and small commits with a message that says what changed and why.
7. **Credit.** A ported file names its origin and author at the top and is added to
   `NOTICE.md`, and says it was modified. Contributions are accepted under the project's
   licence ([LICENSE.md](LICENSE.md)). Port only from sources listed in `NOTICE.md` whose terms
   allow it; the REX documentation repository has no licence, so take facts from it, not text.
8. **Carried files stay unchanged.** `src/twit/vendor` holds other people's files as they
   published them, with their licences. Wrap them; don't edit them. To update one, copy the
   new version over and change the commit in `SOURCES.txt`.
9. **No engine source and no game files in the repository.** The engine source is private. The engine text
   already here is listed in [NOTICE.md](NOTICE.md); don't add more. Tests build their own small mods. Don't commit vanilla
   data or other people's mods.

## Where to start

[docs/PLAN.md](docs/PLAN.md) lists the work in order, and [docs/FEATURE_MAP.md](docs/FEATURE_MAP.md)
shows where each feature comes from.
