"""Read and write the game's packed .mesh (DIGM v2/v4), the layout tools/mod_build.py writes.

read_mesh(path) -> dict(parts=[[name, parent, origin, rot]], prims=[[part, slot, area]], verts=[bytes per prim],
                        idx=[list per prim, local to the prim's vertices])
write_mesh(path, mesh) packs it back the same way mod_build.py does.
"""
import struct


def read_mesh(path):
    data = open(path, "rb").read()
    magic, version, nparts, nprims, nverts, nidx = struct.unpack_from("<4sIIIII", data, 0)
    assert magic == b"DIGM" and version in (2, 4), (magic, version)
    off = 24
    parts = []
    for _ in range(nparts):
        name = data[off:off + 32].split(b"\0")[0].decode("utf-8")
        parent, ox, oy, oz, rx, ry, rz, rw = struct.unpack_from("<i3f4f", data, off + 32)
        parts.append([name, parent, [ox, oy, oz], [rx, ry, rz, rw]])
        off += 32 + 32
    raw = []
    for _ in range(nprims):
        raw.append(struct.unpack_from("<5I", data, off))
        off += 20
    vbase = off
    ibase = off + nverts * 28
    end = ibase + nidx * 4
    areas = [None] * nprims
    if version == 4:
        (n,) = struct.unpack_from("<I", data, end)
        names = [data[end + 4 + 32 * i:end + 4 + 32 * (i + 1)].split(b"\0")[0].decode("utf-8") for i in range(n)]
        a0 = end + 4 + 32 * n
        for i in range(nprims):
            (k,) = struct.unpack_from("<I", data, a0 + 4 * i)
            areas[i] = None if k == 0xFFFFFFFF else names[k]
    prims, verts, idx = [], [], []
    for i, (part, slot, istart, icount, vb) in enumerate(raw):
        ind = list(struct.unpack_from("<%dI" % icount, data, ibase + istart * 4))
        nv = max(ind) + 1 if ind else 0
        prims.append([part, slot, areas[i]])
        verts.append(data[vbase + vb * 28:vbase + (vb + nv) * 28])
        idx.append(ind)
    return dict(parts=parts, prims=prims, verts=verts, idx=idx)


def area_names(path):
    """The paint areas a .mesh lists, used by a shape or not: what the game holds [model.paint] against."""
    data = open(path, "rb").read()
    _, version, nparts, nprims, nverts, nidx = struct.unpack_from("<4sIIIII", data, 0)
    end = 24 + nparts * 64 + nprims * 20 + nverts * 28 + nidx * 4
    n = struct.unpack_from("<I", data, end)[0] if version == 4 else 0
    return {data[end + 4 + 32 * i:end + 36 + 32 * i].split(b"\0")[0].decode("utf-8") for i in range(n)}


def write_mesh(path, mesh):
    parts, prims = mesh["parts"], mesh["prims"]
    areas = [p[2] for p in prims]
    named = sorted({a for a in areas if a})
    version = 4 if named else 2
    vbytes, ibytes, rows = bytearray(), bytearray(), []
    for (part, slot, _), v, ind in zip(prims, mesh["verts"], mesh["idx"]):
        rows.append((part, slot, len(ibytes) // 4, len(ind), len(vbytes) // 28))
        vbytes += v
        ibytes += struct.pack("<%dI" % len(ind), *ind)
    out = bytearray(struct.pack("<4sIIIII", b"DIGM", version, len(parts), len(prims), len(vbytes) // 28, len(ibytes) // 4))
    for name, parent, o, r in parts:
        out += name.encode("utf-8").ljust(32, b"\0")
        out += struct.pack("<i3f4f", parent, *o, *r)
    for row in rows:
        out += struct.pack("<5I", *row)
    out += vbytes + ibytes
    if named:
        out += struct.pack("<I", len(named))
        for a in named:
            out += a.encode("utf-8").ljust(32, b"\0")
        out += struct.pack("<%dI" % len(prims), *[named.index(a) if a else 0xFFFFFFFF for a in areas])
    open(path, "wb").write(out)
    return len(out)


def tree(mesh):
    """Each part's name, parent name, origin, rotation, and its triangle count."""
    tris = [0] * len(mesh["parts"])
    for (part, _, _), ind in zip(mesh["prims"], mesh["idx"]):
        tris[part] += len(ind) // 3
    return [(p[0], mesh["parts"][p[1]][0] if p[1] >= 0 else None, p[2], p[3], tris[i]) for i, p in enumerate(mesh["parts"])]
