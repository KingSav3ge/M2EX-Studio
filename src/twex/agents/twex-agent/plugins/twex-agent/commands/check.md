---
description: Check an M2EX or REX mod with TWEX against its base data
argument-hint: <mod folder> [base data folder] [m2ex|rex]
---
Use the twex-validator agent to check the mod at: $ARGUMENTS

If no base data folder was given, find the game or parent mod the mod builds on and say which one you used; if you cannot, say the check is partial and which files it could not follow. Report fatal and error findings first, with file and line, which ones `twex_fix` can fix, and whether the mod is ready to launch. Change nothing.
