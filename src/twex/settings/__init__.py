"""The game's settings: the .cfg files M2EX and REX read at start
(medieval2.preference.cfg, a mod's own .cfg, settings given on the command
line), checked against every setting the engine registers, changed safely,
with ready-made logging set-ups for chasing a problem.

Facts from the engine source (KingSav3ge/m2tw at 51f3291: the settings
registry and its .cfg reader, the logging options); TWEX ships the names,
kinds and defaults it read, never the engine's own text. Written for this
project.
"""
