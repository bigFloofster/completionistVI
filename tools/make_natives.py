"""Makes ps5/mod/natives.txt.
usage: make_natives.py <VISE natives.1.0.2.1.json> <ML6 natives_ppsa38500_01002001.json> <VISE scripts/lib folder> <decrypted eboot.bin of 01.003.001>
Only needed when the scripts call new functions. The names and hashes are VISE's (MIT), the addresses in 01.002.001 are ML6's (MIT)."""
import bisect, json, re, struct, sys
from pathlib import Path

def find_natives(path): # hash: address
    """A script function that is called wrongly writes its own hash into its first argument: mov rcx, hash; mov [rax], rcx.
    The table for unwinding the stack says where the function around that begins."""
    d = Path(path).read_bytes()
    elf = d.index(b"\x7fELF")
    first, = struct.unpack_from("<Q", d, elf + 32)
    n, = struct.unpack_from("<H", d, elf + 56)
    parts = [struct.unpack_from("<IIQQQQ", d, elf + first + 56 * i) for i in range(n)] # kind, flags, place in the file, address, _, size
    places = {i: elf + p[2] for i, p in enumerate(parts)}
    if elf: # a SELF: its own table says where each part is
        table = [struct.unpack_from("<4Q", d, 32 + 32 * i) for i in range(struct.unpack_from("<H", d, 24)[0])]
        places = {kind >> 20 & 0xFFF: at for kind, at, _, _ in table if kind & 0x800}
    i = next(i for i, p in enumerate(parts) if p[0] == 1 and p[1] & 1)
    code, code_at = d[places[i]:places[i] + parts[i][5]], parts[i][3]
    unwind = next(p[3] for p in parts if p[0] == 0x6474E550)
    i, at = next((i, places[i] + unwind - p[3]) for i, p in enumerate(parts) if p[0] in (1, 0x61000010) and i in places and p[3] <= unwind < p[3] + p[5])
    assert d[at:at + 4] == b"\x01\x1b\x03\x3b", "the unwind table has another format"
    n, = struct.unpack_from("<I", d, at + 8)
    starts = sorted(unwind + a for a, _ in struct.iter_unpack("<ii", d[at + 12:at + 12 + 8 * n]))
    found = {}
    for m in re.finditer(rb"\x48\xb9(.{8})(?:\x48\x8b\x00)?\x48\x89\x08", code, re.S):
        start = starts[bisect.bisect_right(starts, code_at + m.start()) - 1]
        found.setdefault(f"{int.from_bytes(m[1], 'little'):#018x}", set()).add(start)
    return {h: f"{min(s):#010x}" for h, s in found.items() if len(s) == 1}

root = Path(__file__).resolve().parent.parent
names = {n["name"]: n["hash"].lower() for n in json.load(open(sys.argv[1], encoding="utf8"))["natives"]}
versions = [{n["hash"].lower(): n["rva"] for n in json.load(open(sys.argv[2], encoding="utf8"))["natives"]}, find_natives(sys.argv[4])]
text = "".join(p.read_text("utf8") for p in [root / "scripts/completionist.luau", *(root / "scripts/lib").glob("*.luau"), *Path(sys.argv[3]).glob("*.luau")]
               if p.name.startswith(("completionist", "ui_kit", "game_ui", "list_menu", "prompt_h")))
used = {n for n in re.findall(r'"([A-Z_0-9]+::[A-Z_0-9]+)"', text) if n in names}
used |= {n for n in names if n.startswith(("COLLECTABLE::", "STATS::STAT_ID_GET_"))}
lines = [" ".join([n, names[n], *(v[names[n]] for v in versions)]) for n in sorted(used) if all(names[n] in v for v in versions)]
(root / "ps5/mod/natives.txt").write_text("# name, hash, address in 01.002.001 and in 01.003.001 (made by tools/make_natives.py)\n" + "\n".join(lines) + "\n")
print(len(lines), "of", len(used))
