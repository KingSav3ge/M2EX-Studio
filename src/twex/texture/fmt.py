"""The .texture header and the DDS and TGA headers inside, read and written.

.texture header (little-endian, 48 bytes):
    i32 version        1
    i32 size           48: where the picture starts
    i32 type           0 2D, 1 shadow map, 2 volume, 3 cube map, 4 2D array
    char[16] extension "dds" or "tga", NUL-terminated (the rest of the field is
                       padding; the original tools wrote leftover bytes there)
    i32 flags          0x10 no alpha, 0x20 on/off alpha, 0x40 blended alpha,
                       0x200 "the mipmap count is valid"
    i32 mipmaps        0 in the shipped files
    i32 reserved[3]

What the engine does with the picture (its texture loader): a block-compressed
picture whose size isn't a multiple of 4 is uploaded uncompressed (eight times
the video memory) with a warning; a picture with no mipmaps gets a full chain
made at load time; at high texture-detail settings it drops top mip levels of
2048-and-up pictures.

Written for this project.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import struct
from typing import List, Optional

HEADER = struct.Struct("<iii16sii3i")
HEADER_SIZE = 48
PAD = b"\xD0\xEF\x12\x00\x98\x62\x12\x03\x4C\xE8\x12\x00"     # what the game's own files carry after "dds\0"
RESERVED = (0x7C3A5665, 3, 0x200)
TYPES = {0: "2D", 1: "shadow map", 2: "volume", 3: "cube map", 4: "2D array"}
NO_ALPHA, BINARY_ALPHA, BLENDED_ALPHA, MIPS_VALID = 0x10, 0x20, 0x40, 0x200

DXGI = {71: "BC1", 72: "BC1 sRGB", 74: "BC2", 75: "BC2 sRGB", 77: "BC3", 78: "BC3 sRGB", 80: "BC4", 83: "BC5",
        95: "BC6H", 98: "BC7", 99: "BC7 sRGB", 28: "RGBA8", 29: "RGBA8 sRGB", 87: "BGRA8", 91: "BGRA8 sRGB"}
BLOCK = {"DXT1", "DXT2", "DXT3", "DXT4", "DXT5", "ATI1", "ATI2", "BC4U", "BC5U"} | {v for v in DXGI.values()
                                                                                   if v.startswith("BC")}


class TextureError(Exception):
    pass


@dataclass
class Picture:
    kind: str                       # dds / tga / unknown
    width: int = 0
    height: int = 0
    mipmaps: int = 0
    format: str = ""
    alpha: Optional[bool] = None
    cube: bool = False

    @property
    def block(self) -> bool:
        return self.format.split()[0] in BLOCK if self.format else False

    def as_dict(self) -> dict:
        return {"kind": self.kind, "width": self.width, "height": self.height, "mipmaps": self.mipmaps,
                "format": self.format, "alpha": self.alpha, "cube_map": self.cube}


@dataclass
class TextureFile:
    version: int
    size: int
    type: int
    extension: str
    flags: int
    mipmaps: int
    picture: Picture
    problems: List[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {"header": {"version": self.version, "offset": self.size, "type": TYPES.get(self.type, self.type),
                           "extension": self.extension, "flags": hex(self.flags),
                           "alpha_flag": ("none" if self.flags & NO_ALPHA else "blended" if self.flags & BLENDED_ALPHA
                                          else "on/off" if self.flags & BINARY_ALPHA else "not set"),
                           "mipmaps_field": self.mipmaps},
                "picture": self.picture.as_dict(), "problems": self.problems}


def picture(data: bytes) -> Picture:
    if data[:4] == b"DDS " and len(data) >= 128:
        size, flags, h, w, _pitch, _depth, mips = struct.unpack_from("<7I", data, 4)
        pf_flags, fourcc = struct.unpack_from("<I4s", data, 80)
        rgb_bits = struct.unpack_from("<I", data, 88)[0]
        caps2 = struct.unpack_from("<I", data, 112)[0]
        fmt, alpha = "", None
        if pf_flags & 0x4:                     # four-character code
            cc = fourcc.decode("latin-1")
            if cc == "DX10" and len(data) >= 148:
                dx = struct.unpack_from("<I", data, 128)[0]
                fmt = DXGI.get(dx, f"DXGI {dx}")
                alpha = None
            else:
                fmt = cc.strip("\0")
                alpha = cc != "DXT1"
        else:
            fmt = f"uncompressed {rgb_bits}-bit"
            alpha = bool(pf_flags & 0x1)
        return Picture("dds", w, h, max(1, mips) if flags & 0x20000 else 1, fmt, alpha, bool(caps2 & 0x200))
    if len(data) >= 18 and data[2] in (1, 2, 3, 9, 10, 11) and data[1] in (0, 1):
        w, h = struct.unpack_from("<HH", data, 12)
        bits = data[16]
        return Picture("tga", w, h, 1, f"TGA {bits}-bit", bits == 32 or (data[17] & 0x0F) > 0)
    return Picture("unknown")


def read(data: bytes) -> TextureFile:
    if len(data) < HEADER_SIZE:
        raise TextureError("too short to be a .texture")
    ver, size, typ, ext, flags, mips, *_res = HEADER.unpack_from(data, 0)
    e = ext.split(b"\0")[0].decode("latin-1", "replace")
    probs = []
    if data[:4] == b"DDS ":
        raise TextureError("this is a .dds file, not a .texture (convert it with twex texture to-texture)")
    if ver != 1:
        probs.append(f"header version {ver}, not 1")
    if size < HEADER_SIZE or size >= len(data):
        raise TextureError(f"the header says the picture starts at {size}, which can't be right")
    if size != HEADER_SIZE:
        probs.append(f"the picture starts at {size}, not 48 (the engine follows the header, so this may still load)")
    pic = picture(data[size:])
    if e.lower() not in ("dds", "tga"):
        probs.append(f"the extension field says '{e}'; the engine decodes only dds and tga")
    elif pic.kind == "unknown":
        probs.append("the bytes after the header aren't a DDS or TGA picture: the engine stops on loading it")
    elif pic.kind != e.lower():
        probs.append(f"the header says {e} but the picture is a {pic.kind}: the engine decodes it as {e} and fails")
    probs += picture_problems(pic)
    return TextureFile(ver, size, typ, e, flags, mips, pic, probs)


def picture_problems(pic: Picture) -> List[str]:
    out = []
    if pic.kind == "unknown":
        return out
    if pic.block and (pic.width % 4 or pic.height % 4):
        out.append(f"{pic.width}x{pic.height} is block-compressed but not a multiple of 4: the engine uploads it "
                   "uncompressed, eight times the video memory")
    if pic.width & (pic.width - 1) or pic.height & (pic.height - 1):
        out.append(f"{pic.width}x{pic.height} isn't a power of two: older cards and the mip chain handle it badly")
    if pic.kind == "dds" and pic.mipmaps <= 1 and max(pic.width, pic.height) > 64:
        out.append("no mipmaps: the engine builds them while loading (slower loading, and far-off units shimmer "
                   "until it has)")
    if max(pic.width, pic.height) > 4096:
        out.append(f"{pic.width}x{pic.height} is larger than 4096: very heavy on video memory")
    return out


def wrap(dds: bytes, ext: str = "dds") -> bytes:
    """A .texture from a .dds (or .tga) picture."""
    pic = picture(dds)
    if pic.kind == "unknown":
        raise TextureError("not a DDS or TGA picture")
    ext = pic.kind
    alpha = NO_ALPHA if pic.alpha is False else BLENDED_ALPHA
    field16 = (ext.encode() + b"\0" + PAD)[:16].ljust(16, b"\0")
    return HEADER.pack(1, HEADER_SIZE, 0, field16, MIPS_VALID | alpha, 0, *RESERVED) + dds


def unwrap(data: bytes) -> bytes:
    """The picture inside a .texture."""
    t = read(data)
    return data[t.size:]
