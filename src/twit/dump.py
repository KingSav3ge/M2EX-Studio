"""Reading the minidump (.dmp) the game writes beside its crash report.

The format is Microsoft's published minidump layout: a header ("MDMP"), a
directory of streams, and in them the exception (code, address, thread), the
loaded modules (name, base address, size, version, time stamp) and the system.
TWIT reads those three and says which module the crash happened in and at
which offset, the first thing an engine developer needs (the offset finds the
line with the build's .pdb). The game writes reports/report-*.dmp with the
report-*.txt TWIT already reads; the .dmp matters when the text report is
missing or cut short.

Written for this project from the published format.
"""
from __future__ import annotations

from pathlib import Path
import struct
from typing import Dict, List

STREAM_MODULES, STREAM_EXCEPTION, STREAM_SYSINFO, STREAM_MISC, STREAM_THREADS = 4, 6, 7, 15, 3
CODES = {0xC0000005: "access violation (read or write of memory it had no right to)",
         0xC00000FD: "stack overflow (usually endless recursion)", 0xC0000094: "integer division by zero",
         0xC000008E: "floating-point division by zero", 0xC0000090: "floating-point invalid operation",
         0xC0000091: "floating-point overflow", 0x80000003: "breakpoint (an assert stopped the game)",
         0xC0000409: "stack buffer overrun (security check)", 0xC0000374: "heap corruption",
         0xC0000017: "out of memory", 0xE06D7363: "C++ exception thrown and not caught",
         0xC000001D: "illegal instruction (a build for a newer CPU?)", 0x40000015: "abort() called",
         0xC0000135: "a DLL it needs is missing", 0xC0000142: "a DLL failed to start"}
ARCH = {0: "x86", 9: "x64", 12: "arm64", 5: "arm"}


class DumpError(Exception):
    pass


def _utf16_at(b: bytes, rva: int) -> str:
    if rva + 4 > len(b):
        return ""
    n = struct.unpack_from("<I", b, rva)[0]
    return b[rva + 4:rva + 4 + n].decode("utf-16-le", "replace")


def read(path) -> dict:
    p = Path(path)
    b = p.read_bytes()
    if b[:4] != b"MDMP":
        raise DumpError(f"{p.name} isn't a minidump (no MDMP at the start)")
    _sig, _ver, nstreams, dir_rva, _chk, stamp, flags = struct.unpack_from("<IIIIIIQ", b, 0)
    streams: Dict[int, tuple] = {}
    for i in range(nstreams):
        at = dir_rva + 12 * i
        if at + 12 > len(b):
            break
        typ, size, rva = struct.unpack_from("<III", b, at)
        streams.setdefault(typ, (size, rva))
    out: dict = {"file": str(p), "bytes": len(b), "streams": len(streams)}
    mods: List[dict] = []
    if STREAM_MODULES in streams:
        _s, rva = streams[STREAM_MODULES]
        n = struct.unpack_from("<I", b, rva)[0]
        for i in range(min(n, 2000)):
            at = rva + 4 + 108 * i
            if at + 108 > len(b):
                break
            base, size, _chk, tstamp, name_rva = struct.unpack_from("<QIIII", b, at)
            vs = struct.unpack_from("<13I", b, at + 24)        # VS_FIXEDFILEINFO
            ver = ""
            if vs[0] == 0xFEEF04BD:
                ms, ls = vs[2], vs[3]
                ver = f"{ms >> 16}.{ms & 0xFFFF}.{ls >> 16}.{ls & 0xFFFF}"
            name = _utf16_at(b, name_rva)
            mods.append({"name": name.replace("\\", "/").rsplit("/", 1)[-1], "path": name, "base": base, "size": size,
                         "version": ver, "timestamp": tstamp})
    out["modules"] = [{"name": m["name"], "base": hex(m["base"]), "size": m["size"], "version": m["version"]}
                      for m in mods]
    if STREAM_SYSINFO in streams:
        _s, rva = streams[STREAM_SYSINFO]
        arch, _lvl, _rev, ncpu, _ptype, major, minor, build = struct.unpack_from("<HHHBBIII", b, rva)
        out["system"] = {"cpu": ARCH.get(arch, str(arch)), "cpus": ncpu, "windows": f"{major}.{minor} build {build}"}
    if STREAM_EXCEPTION in streams:
        _s, rva = streams[STREAM_EXCEPTION]
        thread = struct.unpack_from("<I", b, rva)[0]
        code, eflags, _rec, addr, nparams = struct.unpack_from("<IIQQI", b, rva + 8)
        params = struct.unpack_from("<4Q", b, rva + 8 + 32)
        ex = {"code": f"0x{code:08X}", "meaning": CODES.get(code, "see the Windows NTSTATUS list"),
              "address": hex(addr), "thread": thread}
        if code == 0xC0000005 and nparams >= 2:
            ex["access"] = {0: "reading", 1: "writing", 8: "running code at"}.get(params[0], str(params[0]))
            ex["at_address"] = hex(params[1])
            if params[1] < 0x10000:
                ex["hint"] = "the address is near zero: something used a missing (null) object"
        mod = next((m for m in mods if m["base"] <= addr < m["base"] + m["size"]), None)
        if mod:
            ex["module"] = mod["name"]
            ex["offset"] = hex(addr - mod["base"])
            ex["module_version"] = mod["version"]
        else:
            ex["module"] = None
            ex["hint"] = ex.get("hint") or "the address is in no loaded module: a jump through a broken pointer"
        out["exception"] = ex
    out["summary"] = summary(out)
    return out


def summary(d: dict) -> List[str]:
    ex = d.get("exception")
    if not ex:
        return ["The dump has no exception record (it was written on request, not by a crash)."]
    lines = [f"The game stopped with {ex['code']}: {ex['meaning']}."]
    if ex.get("module"):
        where = f"in {ex['module']} at offset {ex['offset']}"
        if ex["module"].lower().startswith(("m2ex", "rex", "medieval2", "kingdoms")):
            lines.append(f"It happened {where}: inside the engine. Give the offset and the build to the engine's "
                         "developers (or open the dump in Visual Studio or WinDbg with that build's .pdb).")
        else:
            lines.append(f"It happened {where}, not in the engine's exe: a driver, an overlay or another program's "
                         "DLL is the first suspect.")
    if ex.get("access"):
        lines.append(f"It was {ex['access']} memory at {ex['at_address']}.")
    if ex.get("hint"):
        lines.append(ex["hint"][0].upper() + ex["hint"][1:] + ".")
    return lines


def write_test_dump(path, code: int = 0xC0000005, module: str = "C:\\Games\\M2EX.exe", base: int = 0x140000000,
                    size: int = 0x2000000, addr: int = 0x140123456) -> None:
    """A minimal minidump with a module list and an exception (for tests)."""
    name = module.encode("utf-16-le")
    hdr_size = 32
    dir_size = 12 * 2
    mods_rva = hdr_size + dir_size
    mod_rec = struct.pack("<QIII", base, size, 0, 0) + struct.pack("<I", 0)
    mod_rec += struct.pack("<13I", 0xFEEF04BD, 0x10000, (1 << 16) | 1, (2 << 16) | 3, *([0] * 9))
    mod_rec += bytes(108 - len(mod_rec))
    mods = struct.pack("<I", 1) + mod_rec
    name_rva = mods_rva + len(mods)
    mods = mods[:4 + 20] + struct.pack("<I", name_rva) + mods[4 + 24:]
    name_blob = struct.pack("<I", len(name)) + name
    ex_rva = name_rva + len(name_blob)
    ex = struct.pack("<II", 1, 0) + struct.pack("<IIQQI", code, 0, 0, addr, 2) + bytes(4) + struct.pack("<4Q", 0, 0x10,
                                                                                                         0, 0)
    ex += bytes(168 - len(ex))
    head = b"MDMP" + struct.pack("<IIIIIQ", 0xA793, 2, hdr_size, 0, 0, 0)
    directory = struct.pack("<III", STREAM_MODULES, len(mods), mods_rva) + struct.pack("<III", STREAM_EXCEPTION,
                                                                                     len(ex), ex_rva)
    Path(path).write_bytes(head + directory + mods + name_blob + ex)
