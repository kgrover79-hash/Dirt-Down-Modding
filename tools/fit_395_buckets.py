r"""The 395's own buckets (GP and Mass), in bigdig395 and bigdig395_fuel: the fix the 352's buckets have had since
2026-12-22 (build_bigdig352.fit_plates). Their floor plates lay 5-10 cm under the curved floor drawn, and the game
hides the drawn load behind the plates, so a load showed through the bucket's bottom (user, 2026-12-23). The floor
plates are laid on the drawn floor, the load box is read again off the shell with the higher heap (BUCKET_HEAP), and
each bucket's name gives its width and what it carries, the load box and its heap, in m3 and yd3.

    python tools\fit_395_buckets.py
"""
import math
import os
import re
import sys
import tomllib

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bucket_frame        # noqa: E402
import build_bigdig352 as b352  # noqa: E402
import mesh_io             # noqa: E402

REPO = os.path.join(os.path.dirname(HERE), "repo", "mods")
BUCKETS = (("bd395_gp_bucket", "395 GP bucket"), ("bd395_mass_bucket", "395 Mass bucket"))
YD3 = 0.764555


def drawn_prims(path, rot):
    """The model's triangles in the bucket body's frame (the model is turned by [model] rot_deg about x)."""
    qm = (math.sin(math.radians(rot) / 2), 0.0, 0.0, math.cos(math.radians(rot) / 2))
    m = mesh_io.read_mesh(path)
    out = []
    for b, ix in zip(m["verts"], m["idx"]):
        V = np.frombuffer(bytes(b), dtype=np.float32).reshape(-1, 7)[:, :3].astype(float)
        out.append((np.array([b352.qrot(qm, tuple(v)) for v in V]), ix))
    return out


def fit(mod, stem, base_name):
    path = os.path.join(REPO, mod, stem)
    raw = open(path + ".toml", "rb").read().decode("utf-8")
    nl = "\r\n" if "\r\n" in raw else "\n"
    text = raw.replace("\r\n", "\n")
    d = tomllib.loads(text)
    shapes = d["body"][0]["shape"]
    new = b352.fit_plates(shapes, drawn_prims(path + ".mesh", d["model"].get("rot_deg", [0.0])[0]))
    assert sum(1 for s in new if s.get("grains")) <= 28, stem
    table = bucket_frame.bucket_table(new, heap=b352.BUCKET_HEAP)[0]
    b = tomllib.loads(table)["bucket"]
    run = b["lip_z"] - b["back_z"]
    m3 = 2 * b["load_half_width"] * run * (b["wall_height"] + b["heap"])
    width_mm = round(d["body"][0]["cut"]["face"]["width"] * 1000 / 10) * 10
    name = "%s %d mm %.1f m3 / %.1f yd3" % (base_name, width_mm, m3, m3 / YD3)
    # the shapes, the [bucket] table and the name, the rest of the file as it was
    i = text.index("shape = [\n")
    j = text.index("\n]\n", i)
    text = text[:i] + "shape = [\n" + "\n".join(b352.shape_text(s) for s in new) + text[j:]
    i = text.index("\n[bucket]")
    j = text.index("\n[s_pins]")
    text = text[:i] + table.rstrip("\n") + "\n" + text[j:]
    text = re.sub(r'^name = "[^"]*"', 'name = "%s"' % name, text, count=1)
    open(path + ".toml", "wb").write(text.replace("\n", nl).encode("utf-8"))
    print("  %s/%s: %s (floor %.3f, lip %.3f, heap %.2f)" % (mod, stem, name, b["floor_y"], b["lip_z"], b["heap"]))


if __name__ == "__main__":
    for mod in ("bigdig395", "bigdig395_fuel"):
        for stem, base in BUCKETS:
            fit(mod, stem, base)
