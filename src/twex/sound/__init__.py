"""Sounds and music: the sound packs, the sound events, voices.

M2EX and REX read samples from three packs under data/sounds (Music, SFX,
Voice: .idx/.dat), from a mod's own packs, and as loose files; and the list of
sound events either from data/sounds/events.dat (a compiled pack) or, when no
non-empty one is found, from descr_sounds.txt and the files it includes.
This package reads both, checks what a mod names against what is there, and
lists, unpacks and builds the sample packs.

Every format and rule here was read from the engine source (KingSav3ge/m2tw
at 51f3291, for facts; no engine code is carried). Written for this project.
"""
