"""The flip 395: each tool's pins on the coupler's seats both ways round, against the normal S70 fit, and what the arm's boxes meet.
    python tools/check_flip_395.py <hook-on folder> <bigdig395 folder> <90t folder> [bigdig395_mass]"""
import sys, math, tomllib, numpy as np
M, A395, A90 = sys.argv[1:4]; STEM = sys.argv[4] if len(sys.argv) > 4 else "bigdig395"; L = lambda p: tomllib.load(open(p + '.toml', 'rb'))
S1, S2 = np.array((0, -.0711, .4007)), np.array((0, .5966, .5184))
rx = lambda a: np.array([[1, 0, 0], [0, math.cos(a), -math.sin(a)], [0, math.sin(a), math.cos(a)]])
def ax(u, a): u = np.array(u, float); u /= np.linalg.norm(u); K = np.array([[0, -u[2], u[1]], [u[2], 0, -u[0]], [-u[1], u[0], 0]]); return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K
IS352 = A90 == '-'      # the 352: <new folder> <bigdig352 folder> -
car = L(M + ('/bigdig352' if IS352 else '/' + STEM)); J = {j['name']: j for j in car['joint']}; pin = np.array(J['bucket_joint']['at'], float); mid = np.array(J['flip_joint']['at'], float)
bar = np.array(car['bracket']['bar']); org = np.array([b for b in car['body'] if b['name'] == 'rotator'][0]['origin'])
def corners(b): R = rx(math.radians(b.get('rot_deg', [0])[0])); return np.array([R @ (np.array(b['box']) * s) + b['at'] for s in np.array(np.meshgrid((-1, 1), (-1, 1), (-1, 1))).T.reshape(-1, 3)])
def obb(b, R, o): return R @ rx(math.radians(b.get('rot_deg', [0])[0])), R @ np.array(b['at'], float) + o, np.array(b['box'], float)
def gap(A, B):     # over 0: how deep they stand in one another
    Ra, ca, ha = A; Rb, cb, hb = B; best = 9
    for n in list(Ra.T) + list(Rb.T) + [np.cross(p, q) for p in Ra.T for q in Rb.T]:
        l = np.linalg.norm(n)
        if l < 1e-6: continue
        n = n / l; g = np.abs(n @ Ra) @ ha + np.abs(n @ Rb) @ hb - abs(n @ (cb - ca))
        if g <= 0: return 0
        best = min(best, g)
    return best
arm = [obb(s, np.eye(3), 0) for b in car['body'] if b['name'] == 'stick' for s in b['shape']]
PINS = {'t90_rock_bucket': [[0, -.2968, -.4632], [0, -.9734, -.4613]]}
for n, o in [('bd352_%s_bucket' % q, A395) for q in ('hd', 'sd', 'gd1750', 'gd2050')] if IS352 else (('bd395_gp_bucket', A395), ('bd395_mass_bucket', A395), ('t90_rock_bucket', A90), ('t90_sorting_bucket', A90), ('t90_rock_claw', A90)):
    N, O = L(f'{M}/{n}'), L(f'{o}/{n}'); p1, p2 = (np.array(q, float) for q in PINS.get(n, O['s_pins']['pins'])); h = N['hooks']
    base = org + np.array(h['offset']) + (bar - org) - np.array(h['bar'])
    pose = lambda flip, k: (lambda F, K: (K @ F, K @ (F @ (base - mid) + mid - pin) + pin))(ax(J['flip_joint']['axis'], math.radians(flip)), rx(math.radians(k)))
    # the S70 fit: pins on the seats, no roll
    t = math.atan2(*(S2 - S1)[[2, 1]]) + math.atan2(*(p2 - p1)[[2, 1]]); u = np.array([0, math.cos(t / 2), math.sin(t / 2)]); Ho = 2 * np.outer(u, u) - np.eye(3)
    R, w = pose(180, 0); ob = [s for b in O['body'] for s in b['shape']]; nb = [s for b in N['body'] for s in b['shape']]; worst = 0
    for a, b in zip(ob, nb):
        P = (corners(a) - p1) @ Ho.T + S1 + pin; Q = corners(b) @ R.T + w; worst = max(worst, max(min(np.linalg.norm(p - q) for q in Q) for p in P))
    # the old pins carried into the new frame through the 180 pose, then looked at when flipped
    loc = [R.T @ (Ho @ (p - p1) + S1 + pin - w) for p in (p1, p2)]; R0, w0 = pose(0, 0); at = [R0 @ q + w0 - pin for q in loc]
    print('%-19s normal fit off %.4f m; flipped, pins off the swapped seats %.4f and %.4f m' % (n, worst, np.linalg.norm(at[0] - S2), np.linalg.norm(at[1] - S1)))
    def hit(flip, k): R, w = pose(flip, k); return max(gap(a, obb(s, R, w)) for a in arm for s in nb if 'box' in s)
    for name, f in (('normal', 180), ('flipped', 0)): print('    %-8s arm met at bucket angles: %s' % (name, ', '.join('%d (%.2f)' % (k, v) for k in sorted([*range(-40, 121, 10), 85]) if (v := hit(f, k)) > 0) or 'none'))
    print('    turning  arm met at bucket angles: %s' % (', '.join('%d (%.2f)' % (k, v) for k in (-40, -20, 0, 20, 40, 50, 60, 70, 80, 100, 120) if (v := max(hit(f, k) for f in range(0, 181, 15))) > 0) or 'none'))
