r"""Big Dig colours (2026-12-23, user: "only change the colors on the big dig stuff as we edit it"): the CAT yellow
baked into a model's vertex colours, exactly (255, 205, 17), becomes the Big Dig orange [0.93, 0.62, 0.10], the
orange of Oreo's tracked trommel. Nothing else changes: the black (the dark trim), the beacons' amber, the glass.
Safe to run again: a model already orange has no yellow left.

    python tools\recolour_bigdig.py a.mesh [b.mesh ...]
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import mesh_io  # noqa: E402

CAT_YELLOW = (255, 205, 17)
BIG_DIG_ORANGE = (237, 158, 26)      # [0.93, 0.62, 0.10]


def recolour(path):
    m = mesh_io.read_mesh(path)
    n = 0
    for k, b in enumerate(m["verts"]):
        V = np.frombuffer(bytes(b), dtype=np.uint8).reshape(-1, 28).copy()
        hit = (V[:, 24] == CAT_YELLOW[0]) & (V[:, 25] == CAT_YELLOW[1]) & (V[:, 26] == CAT_YELLOW[2])
        V[hit, 24:27] = BIG_DIG_ORANGE
        n += int(hit.sum())
        m["verts"][k] = V.tobytes()
    if n:
        mesh_io.write_mesh(path, m)
    return n


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print("%s: %d vertices yellow to orange" % (p, recolour(p)))
