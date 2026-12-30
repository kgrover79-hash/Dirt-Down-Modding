"""Boxes of a hook-on tool, pinned on the test 395, that stand inside the arm's own boxes, by bucket angle."""
import sys, math, tomllib, numpy as np
M = sys.argv[1]; L = lambda n: tomllib.load(open(f'{M}/{n}.toml', 'rb'))
car = L('bigdig395'); J = {j['name']: j for j in car['joint']}; pin = np.array(J['bucket_joint']['at'], float); u = np.array(J['swivel_joint']['axis']); H = 2 * np.outer(u, u) - np.eye(3)
def rx(a): c, s = math.cos(a), math.sin(a); return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
def obb(b, R, o): return R @ rx(math.radians(b.get('rot_deg', [0])[0])), R @ np.array(b['at'], float) + o, np.array(b['box'], float)
def depth(A, B):
    Ra, ca, ha = A; Rb, cb, hb = B; best = 9
    ax = list(Ra.T) + list(Rb.T) + [np.cross(p, q) for p in Ra.T for q in Rb.T]
    for n in ax:
        l = np.linalg.norm(n)
        if l < 1e-6: continue
        n = n / l; g = sum(abs(n @ Ra[:, i]) * ha[i] + abs(n @ Rb[:, i]) * hb[i] for i in range(3)) - abs(n @ (cb - ca))
        if g <= 0: return 0
        best = min(best, g)
    return best
arm = [(b['name'], obb(s, np.eye(3), 0)) for b in car['body'] if b['name'] in ('stick', 'swivel') for s in b['shape']]
bar = np.array(car['bracket']['bar'])
for f in ('bd395_gp_bucket', 'bd395_mass_bucket', 't90_rock_bucket', 't90_sorting_bucket', 't90_rock_claw'):
    t = L(f); base = np.array(t['hooks']['offset']) + bar - pin - np.array(t['hooks']['bar']); out = []
    cheeks = [s for b in car['body'] if b['name'] == 'coupler' for s in b['shape']]
    for k in range(-40, 121, 10):
        K = rx(math.radians(k)); w = {}      # curling in: the coupler turns about +x after the half turn
        for b in t['body']:
            for s in b['shape']:
                if 'box' not in s: continue
                T = obb(s, K @ H, K @ H @ base + pin)
                for n, a in arm: w[n] = max(w.get(n, 0), depth(a, T))
                for c in cheeks: w['cheek'] = max(w.get('cheek', 0), depth(obb(c, K @ H, pin - K @ H @ pin), T))
        out.append('%d: stick %.2f swivel %.2f cheek %.2f' % (k, w['stick'], w['swivel'], w['cheek']))
    print(f); print('   ' + '\n   '.join(out))
