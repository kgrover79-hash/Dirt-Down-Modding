"""Every box of each hook-on tool against the S70 one it was made from, both hung on the 395 with the bucket hinge at 0."""
import sys, math, tomllib
new, a395, a90 = sys.argv[1:4]
L = lambda p: tomllib.load(open(p, 'rb'))
S1, S2 = (0, -0.0711, 0.4007), (0, 0.5966, 0.5184)
def half(two):   # half turn about the line in y-z at two/2 degrees
    u = (math.cos(math.radians(two / 2)), math.sin(math.radians(two / 2)))
    return lambda p: (lambda k: (-p[0], k * u[0] - p[1], k * u[1] - p[2]))(2 * (p[1] * u[0] + p[2] * u[1]))
ang = lambda a, b: math.degrees(math.atan2(b[2] - a[2], b[1] - a[1]))
def corners(b):
    r = math.radians(b.get('rot_deg', [0])[0]); c, s = math.cos(r), math.sin(r)
    return sorted((b['at'][0] + i * b['box'][0], b['at'][1] + j * b['box'][1] * c - k * b['box'][2] * s, b['at'][2] + j * b['box'][1] * s + k * b['box'][2] * c) for i in (-1, 1) for j in (-1, 1) for k in (-1, 1))
car = L(new + '/bigdig395.toml'); J = {j['name']: j for j in car['joint']}
pin = J['bucket_joint']['at']; ax = J['swivel_joint']['axis']
Hc = half(2 * math.degrees(math.atan2(ax[2], ax[1])))
bar = [a - b for a, b in zip(car['bracket']['bar'], pin)]
print('bracket shaft on the coupler pin, off by', round(math.dist(Hc(bar), S1), 6))
for b in [x for x in car['body'] if x['name'] == 'coupler'][0]['shape']:
    q = [Hc([u - v for u, v in zip(c, pin)]) for c in corners(b)]; print('  cheek plate y %.2f..%.2f z %.2f..%.2f' % (min(p[1] for p in q), max(p[1] for p in q), min(p[2] for p in q), max(p[2] for p in q)))
for n, o in (('bd395_gp_bucket', a395), ('bd395_mass_bucket', a395), ('t90_rock_bucket', a90), ('t90_sorting_bucket', a90), ('t90_rock_claw', a90)):
    N, O = L(f'{new}/{n}.toml'), L(f'{o}/{n}.toml')
    p1, p2 = O['s_pins']['pins'] if n != 't90_rock_bucket' else [[0.0, -0.2968, -0.4632], [0.0, -0.9734, -0.4613]];  # the drawn pins, see bracket_395.py
    Ho = half(ang(p1, p2) + ang(S1, S2))
    old = lambda p: tuple(a + b for a, b in zip(Ho([a - b for a, b in zip(p, p1)]), S1))
    h = N['hooks']; sh = [a - b for a, b in zip(bar, h['bar'])]
    nw = lambda p: Hc([a + b + c for a, b, c in zip(p, h['offset'], sh)])
    w = 0
    for A, B in zip(O['body'], N['body']):
        assert len(A['shape']) == len(B['shape'])
        for x, y in zip(A['shape'], B['shape']):
            P, Q = sorted(map(old, corners(x))), sorted(map(nw, corners(y)))
            w = max(w, max(min(math.dist(p, q) for q in Q) for p in P))
        for key in ('origin', 'center_of_mass'):
            if key in A: w = max(w, math.dist(old(A[key]), nw(B[key])))
    for A, B in zip(O.get('joint', []), N.get('joint', [])):
        w = max(w, math.dist(old(A['at']), nw(B['at'])), math.dist(Ho(A['axis']), Hc(B['axis'])))
    for A, B in zip(O['recovery'] if 'recovery' in O else [], N.get('recovery', [])): w = max(w, math.dist(old(A['at']), nw(B['at'])))
    # the model: a point of it each way
    def mp(d, p):
        rx, _, rz = d['model'].get('rot_deg', [0, 0, 0]); r = math.radians(rx); of = d['model'].get('offset', [0, 0, 0])
        q = (p[0], p[1] * math.cos(r) - p[2] * math.sin(r), p[1] * math.sin(r) + p[2] * math.cos(r))
        if rz: q = (-q[0], -q[1], q[2])
        return [a + b for a, b in zip(q, of)]
    wm = max(math.dist(old(mp(O, p)), nw(mp(N, p))) for p in ((1, 0, 0), (0, 1, 0), (0, 0, 1), (.3, -.7, 1.1)))
    all_ = [(c, b.get('mouth')) for b in N['body'][0]['shape'] for c in corners(b)]
    zf = max(c[2] for c, _ in all_); lip = min((c for c, _ in all_ if c[2] > zf - .05), key=lambda c: c[1])
    face = N['body'][0].get('cut', {}).get('face', {}).get('at')
    print('%-19s boxes, hinges, pins off %.6f m; model off %.6f m; lowest %.3f; lip y %.2f z %.2f, cut face %s %s' % (n, w, wm, min(c[1] for b in N['body'] for s in b['shape'] for c in corners(s)), lip[1], lip[2], face, {k: N['bucket'][k] for k in ('floor_y', 'lip_z', 'back_z')} if 'bucket' in N else ''))
