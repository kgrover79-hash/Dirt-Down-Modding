r"""The game's grade screen on the Big Dig 395 (the user's 2026-12-14 ask), laid on the yellow cab's third
screen, cab_scr3 (it showed the swing angle and the tracks): the page needs an anchor part that draws
(cab_scr3) and a needle part hanging from the same part (cab_fittings), whose pivot is on the page and
whose axis is its normal. The needle is cab_grade_needle, drawing nothing; its axis points away from the
driver, as the screens' own needles' do. cab_scr3's own graphics (SWING, its dial) are painted the
screen's background so only the game's page shows; its moving children are left out in the item file.

The page keeps the dozer's layout: its rev dial's needle at (0.105, -0.072) of a (0.146, 0.096) half
page, scaled to this screen.

    python tools\grade_screen395.py in.mesh out.mesh
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import repaint as rp                                                            # noqa: E402
from yaw_part import mat_quat                                                   # noqa: E402

BG = (10, 18, 30)                      # the screen's background colour
DOZER_NEEDLE = (0.105 / 0.146, -0.072 / 0.096)
PAGE_LIFT = 0.002                      # the page this far in front of the screen's face
FROM_Z = 0.0035                        # as the dozer: the page this far in front of the needle's pivot


def edit(src, dst):
    parts, ranges, verts, idx = rp.load(src)
    names = [p["name"] for p in parts]
    s = names.index("cab_scr3")
    cf = parts[s]["parent"]
    assert names[cf] == "cab_fittings", names[cf]
    assert "cab_grade_needle" not in names
    R, O = rp.placements(parts)
    T, C, RG = [], [], []
    for k, (pi, mat, i0, ic, v0) in enumerate(ranges):
        if pi == s and ic:
            t = idx[i0:i0 + ic].astype(np.int64).reshape(-1, 3) + v0
            T.append(verts["p"][t].astype(np.float64) @ R[s].T + O[s])
            C.append(verts["c"][t[:, 0], :3].astype(int))
            RG += [(k, j) for j in range(len(t))]
    T, C = np.concatenate(T), np.concatenate(C)
    nn = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    area = np.linalg.norm(nn, axis=1) / 2
    nn /= np.maximum(np.linalg.norm(nn, axis=1, keepdims=True), 1e-12)
    # the face: the biggest background triangle facing the driver (up and back, -z)
    order = np.argsort(-area)
    f = next(i for i in order if (C[i] == BG).all() and nn[i][2] < 0)
    n = nn[f]                                                   # toward the driver
    c0 = T[f].mean(0)
    u = np.array([-1.0, 0, 0]) - n * (-n[0]); u /= np.linalg.norm(u)   # the page's right: the machine's right
    v = np.cross(n, u)                                          # up the page
    assert v[1] > 0
    off = (T - c0) @ n                                          # each vertex's height off the face
    on_face = (np.abs(off) < 0.004).all(1)
    bgface = on_face & (C == BG).all(1) & (np.abs(nn @ n) > 0.99)
    P = T[bgface].reshape(-1, 3)
    a, b = (P - c0) @ u, (P - c0) @ v
    mid = c0 + (a.min() + a.max()) / 2 * u + (b.min() + b.max()) / 2 * v
    half = np.array([(a.max() - a.min()) / 2, (b.max() - b.min()) / 2]) * 0.97
    # the dozer's page is 0.146 x 0.096 (landscape); this face is portrait: the page keeps its shape,
    # as wide as the face, in its middle
    half[1] = min(half[1], half[0] * 0.096 / 0.146)
    page = mid + PAGE_LIFT * n
    needle = page + DOZER_NEEDLE[0] * half[0] * u + DOZER_NEEDLE[1] * half[1] * v - FROM_Z * n
    from_needle = [-DOZER_NEEDLE[0] * half[0], -DOZER_NEEDLE[1] * half[1], FROM_Z]

    # cab_scr3's own graphics (anything not background lying on the face, inside its outline) painted out
    inside = on_face.copy()
    for k in range(3):
        aa, bb = (T[:, k] - c0) @ u, (T[:, k] - c0) @ v
        inside &= (aa > a.min() - 1e-4) & (aa < a.max() + 1e-4) & (bb > b.min() - 1e-4) & (bb < b.max() + 1e-4)
    paint = inside & ~(C == BG).all(1)
    for i in np.nonzero(paint)[0]:
        k, j = RG[i]
        pi, mat, i0, ic, v0 = ranges[k]
        vv = idx[i0 + 3 * j:i0 + 3 * j + 3].astype(np.int64) + v0
        verts["c"][vv, :3] = BG

    # the needle and its axis, square to the world (any turn is fine). The game wants the screen's anchor
    # to hang straight from a body's part (v24 was refused with cab_scr3, under cab_fittings, under house), so
    # the anchor is cab_fittings and the needle hangs from the same part as it, the house
    cf = parts[cf]["parent"]
    assert names[cf] == "house", names[cf]
    rot = R[cf].T
    parts.append(dict(raw=rp.PART.pack(b"cab_grade_needle", cf, *(R[cf].T @ (needle - O[cf])), *mat_quat(rot)),
                      name="cab_grade_needle", parent=cf, pivot=R[cf].T @ (needle - O[cf]), rot=rot))
    ni = len(parts) - 1
    parts.append(dict(raw=rp.PART.pack(b"cab_grade_needle_axis", ni, *(-n * 0.1), 0.0, 0.0, 0.0, 1.0),
                      name="cab_grade_needle_axis", parent=ni, pivot=-n * 0.1, rot=np.eye(3)))
    rp.save(dst, parts, ranges, verts, idx)
    return dict(half=half, from_needle=from_needle, painted=int(paint.sum()), normal=n, middle=mid)


if __name__ == "__main__":
    print(edit(sys.argv[1], sys.argv[2]))
