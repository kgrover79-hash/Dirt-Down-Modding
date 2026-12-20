"""Work out start_deg for an excavator's boom, stick and bucket so it spawns with the stick vertical and the bucket
resting on the ground. Usage: python tools/spawn_pose.py <item.toml> <item.mesh> [<tool.mesh in the coupler's frame>]
Prints boom/stick/bucket joint names and angles; changes nothing."""
import math, struct, sys, tomllib
sys.path.insert(0, __file__.rsplit('\\', 1)[0].rsplit('/', 1)[0])
from mesh_io import read_mesh


def qrot(q, v):
    x, y, z, w = q
    vx, vy, vz = v
    tx, ty, tz = 2 * (y * vz - z * vy), 2 * (z * vx - x * vz), 2 * (x * vy - y * vx)
    return (vx + w * tx + (y * tz - z * ty), vy + w * ty + (z * tx - x * tz), vz + w * tz + (x * ty - y * tx))


def qmul(a, b):
    ax, ay, az, aw = a; bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz)


def world_parts(m):
    W = {}
    def get(i):
        if i in W: return W[i]
        n, p, o, r = m['parts'][i]
        if p < 0: W[i] = (tuple(o), tuple(r))
        else:
            po, pr = get(p); oo = qrot(pr, o)
            W[i] = ((po[0] + oo[0], po[1] + oo[1], po[2] + oo[2]), qmul(pr, r))
        return W[i]
    for i in range(len(m['parts'])): get(i)
    return W


def verts_of(m, roots):
    W = world_parts(m)
    kids = {}
    for i, (n, p, o, r) in enumerate(m['parts']): kids.setdefault(p, []).append(i)
    sel, todo = set(), list(roots)
    while todo:
        i = todo.pop(); sel.add(i); todo += kids.get(i, [])
    out = []
    for (part, slot, a), v in zip(m['prims'], m['verts']):
        if part in sel:
            o, r = W[part]
            for k in range(0, len(v), 28):
                p = qrot(r, struct.unpack_from('<3f', v, k))
                out.append((p[1] + o[1], p[2] + o[2]))  # (y, z): the arm works in the y-z plane
    return out


def _under(m, i, root):
    while i >= 0:
        if i == root: return True
        i = m['parts'][i][1]
    return False


def verts_parts(m, sel):
    W = world_parts(m)
    out = []
    for (part, slot, a), v in zip(m['prims'], m['verts']):
        if part in sel:
            o, r = W[part]
            for k in range(0, len(v), 28):
                p = qrot(r, struct.unpack_from('<3f', v, k))
                out.append((p[1] + o[1], p[2] + o[2]))
    return out


def rot(pts, at, sgn, deg):
    # turn (y, z) points about an x-axis hinge at `at`; sgn = axis x sign; positive about +x takes +z to -y
    a = math.radians(deg) * sgn
    c, s = math.cos(a), math.sin(a)
    ay, az = at
    return [(ay + (y - ay) * c - (z - az) * s, az + (y - ay) * s + (z - az) * c) for y, z in pts]


def main():
    item = tomllib.load(open(sys.argv[1], 'rb'))
    m = read_mesh(sys.argv[2])
    joints = {j['child']: j for j in item['joint'] if j.get('kind') == 'hinge'}
    bodies = {b['name']: b for b in item['body']}
    boom = next(j for j in item['joint'] if j['parent'] == 'house' and j['child'] == 'boom')
    stick = next(j for j in item['joint'] if j['child'] == 'stick')
    tool = next(j for j in item['joint'] if j['parent'] == 'stick' and j['child'] in ('bucket', 'coupler'))
    ta = (tool['at'][1], tool['at'][2])
    if len(sys.argv) > 3 and sys.argv[3] != '-':   # a tool in the coupler's frame, origin on the hinge
        tm = read_mesh(sys.argv[3])
        pts = [(y + ta[0], z + ta[1]) for y, z in verts_of(tm, [i for i, p in enumerate(tm['parts']) if p[1] < 0])]
        # the game pins our S70 tools the other way round: half a turn about the seats' midpoint (S70 seats, coupler frame)
        my, mz = ta[0] + (-0.0711 + 0.5966) / 2, ta[1] + (0.4007 + 0.5184) / 2
        pts = [(2 * my - y, 2 * mz - z) for y, z in pts]
    else:
        names = [p[0] for p in m['parts']]
        pts = verts_of(m, [names.index(bodies[tool['child']]['part'])])
    tp = item['track_pair'][0]
    frame = next(b for b in item['body'] if b['name'] == item['joint'][0]['parent'])
    ground = frame.get('origin', [0, 0, 0])[1] + tp['axle_y'] - tp['radius']
    sp, bp = (stick['at'][1], stick['at'][2]), (boom['at'][1], boom['at'][2])
    sb, ss, st = boom['axis'][0], stick['axis'][0], tool['axis'][0]
    # the stick's own line in the drawn pose, stick pin to tool pin
    d0 = math.degrees(math.atan2(ta[0] - sp[0], ta[1] - sp[1]))

    def pose(phi, beta):
        # boom +phi raises when its axis is -x (sb = -1); the stick turns so its line points straight down
        boom_up = phi * (-sb)                       # the boom's pitch change, + up
        theta = (d0 + boom_up + 90) * (1 if ss > 0 else -1)
        q = rot(pts, ta, st, beta)
        q = rot(q, sp, ss, theta)
        q = rot(q, bp, sb, phi)
        return theta, q

    best = None
    phi0 = boom.get('start_deg', 0)
    for beta in range(int(tool['min_deg']), int(tool['max_deg']) + 1):
        _, q = pose(phi0, beta)
        lo = min(y for y, z in q)
        n = sum(1 for y, z in q if y < lo + 0.04)
        if best is None or n > best[0]: best = (n, beta)
    beta = best[1]
    import os
    if os.environ.get('BETA'): beta = int(os.environ['BETA']); best = (0, beta)
    lo_phi, hi_phi = boom['min_deg'], boom['max_deg']
    for _ in range(60):
        mid = (lo_phi + hi_phi) / 2
        th, q = pose(mid, beta)
        if min(y for y, z in q) - ground > 0.03: hi_phi = mid
        else: lo_phi = mid
    phi = (lo_phi + hi_phi) / 2
    th, q = pose(phi, beta)
    ys = [y for y, z in q]
    ok = stick['min_deg'] <= th <= stick['max_deg']
    print('ground y %.3f' % ground)
    if len(sys.argv) > 4:   # a side view: python spawn_pose.py item.toml item.mesh <tool.mesh or -> out.png
        from PIL import Image, ImageDraw
        names = [p[0] for p in m['parts']]
        def sub(n):
            return set(i for i in range(len(names)) if _under(m, i, names.index(bodies[n]['part'])))
        b_all, s_all = sub('boom'), sub('stick')
        t_all = sub(tool['child']) if tool['child'] in bodies and 'part' in bodies[tool['child']] else set()
        fixed = verts_parts(m, set(range(len(names))) - b_all)
        bo = rot(verts_parts(m, b_all - s_all), bp, sb, phi)
        sk = rot(rot(verts_parts(m, s_all - t_all), sp, ss, th), bp, sb, phi)
        img = Image.new('RGB', (900, 500), 'white'); d = ImageDraw.Draw(img)
        P = lambda y, z: (450 + z * 30, 400 - y * 30)
        d.line([P(ground, -15), P(ground, 15)], fill='brown')
        for col, pts_ in (('gray', fixed), ('blue', bo), ('green', sk), ('red', q)):
            for y, z in pts_[::3]: d.point(P(y, z), fill=col)
        img.save(sys.argv[4])
    print('%s start_deg = %.1f   (%s..%s)' % (boom['name'], phi, boom['min_deg'], boom['max_deg']))
    print('%s start_deg = %.1f   (%s..%s)%s' % (stick['name'], th, stick['min_deg'], stick['max_deg'], '' if ok else '  OUT OF RANGE'))
    print('%s start_deg = %d   (%s..%s), contact verts %d, tool low %.3f' % (tool['name'], beta, tool['min_deg'], tool['max_deg'], best[0], min(ys)))


main()
