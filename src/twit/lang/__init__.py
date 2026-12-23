"""Languages: a mod's text in English and in the other languages it ships.

How the engines load a strings file (from their source, KingSav3ge/m2tw at
51f3291; facts only): key by key, in layers, each layer replacing the keys it
has: the game's data/text/english/X, the game's data/text/<language>/X, then
for each mod in the chain (outer mod first) its data/text/X and its
data/text/<language>/X (a mod with neither but a compiled X.strings.bin uses
that). So a key a translation leaves out shows in English, not as an error.

In a file, ``{KEY}`` starts an entry and its text runs to the next ``{``; line
breaks and tabs in the text are dropped, and a ``¬`` or ``#`` ends it. A key
with no text is dropped, so the layer below shows instead.

Written for this project.
"""
