---
description: Start a new M2EX or REX mod with TWIT
argument-hint: <parent folder> <mod name> <m2ex|rex> [base data folder] [campaign to start from]
---
Use the twit-modder agent to start a new mod: $ARGUMENTS

Call `twit_new_mod` without save first and show the plan (folders, launcher, files copied from the campaign). Save only after the user agrees, then run `twit_check` on the new mod with the same base data, and tell the user how to start it (`twit play`).
