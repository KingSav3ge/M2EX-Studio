"""Textures: the .texture files battle models, sprites and terrain use.

A .texture is a 48-byte header in front of an ordinary .dds (or, rarely, .tga)
file. TWEX reads the header and the picture's own header, converts .dds to
.texture and back (the job IWTE and the engine's own dds_to_texture script
do), and checks the textures a mod's battle models name.

Facts from the engine source (KingSav3ge/m2tw at 51f3291: the texture file
header and loader, util/rex_to_m2ex/dds_to_texture.py); written for this
project.
"""
