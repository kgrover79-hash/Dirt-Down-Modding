"""Concrete Paver: two guide arms on the front beam, folded along it until Widen is on, each with a chain that dangles on the line
for a 2 m overlap (where the overlap pin stands). usage: paver_arm.py <mod folder>..."""
import math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paver_finish import F
from mesh_io import read_mesh, write_mesh
from mesh_shapes import Shapes

X, PZ, TIP_Z = 1.65, 2.76, 5.30        # the pivot (left; right mirrored) and where the chain hangs with the arm out
Y = {1: 0.86, -1: 0.70}                # the left arm folds over the right one
FOOT = -1.24                           # the weight's foot: just over a slab at the pan's height (-1.30)
L = TIP_Z - PZ
W = (255, 255, 255, 255); DK = (38, 38, 41, 255); ST = (150, 153, 158, 255)
PAINT, STEEL, DARK = 0, 3, 4

def box(s, h, at, col=W): s.box(h, at, 0, col)

def cyl_y(s, x, z, r, y0, y1, col, seg=14):
    ring = [(math.cos(2 * math.pi * i / seg), math.sin(2 * math.pi * i / seg)) for i in range(seg)]
    for i in range(seg):
        (a, b), (c, d) = ring[i], ring[(i + 1) % seg]
        s.quad((x + r * a, y0, z + r * b), (x + r * c, y0, z + r * d), (x + r * c, y1, z + r * d), (x + r * a, y1, z + r * b),
               ((a + c) / 2, 0, (b + d) / 2), col)
        for y, n in ((y0, -1), (y1, 1)):
            s.quad((x, y, z), (x + r * a, y, z + r * b), (x + r * (a + c) / 2, y, z + r * (b + d) / 2), (x + r * c, y, z + r * d), (0, n, 0), col)

def mesh(d):
    p = d + '/concrete_paver.mesh'; m = read_mesh(p); P = m['parts']
    names = [q[0] for q in P]; assert 'guide_arm_l' not in names
    def add(part, shapes):
        for slot, area, s in shapes:
            m['prims'].append([part, slot, area]); m['verts'].append(bytes(s.verts)); m['idx'].append(s.idx)
    hull = Shapes(); pins = Shapes()
    for sg in (1, -1):
        y = Y[sg]
        box(hull, (0.11, (y + 0.10 - 0.36) / 2, 0.03), (sg * X, (y + 0.10 + 0.36) / 2, 2.53))         # the plate on the beam
        for dy in (-0.075, 0.075): box(hull, (0.07, 0.014, 0.13), (sg * X, y + dy, 2.68))             # the two ears
        cyl_y(pins, sg * X, PZ, 0.022, y - 0.11, y + 0.12, ST)
    add(names.index('frame'), [(PAINT, None, hull), (STEEL, None, pins)])
    for sg, n in ((1, 'l'), (-1, 'r')):
        # drawn folded: from the pivot toward the machine's middle, along -x on the left side
        a, dk = Shapes(), Shapes()
        cyl_y(a, 0, 0, 0.05, -0.055, 0.055, W)
        box(a, (L / 2 - 0.02, 0.030, 0.022), (-sg * (L / 2 + 0.02), 0, 0))
        for k in range(4): box(dk, (0.06, 0.031, 0.023), (-sg * (0.5 + 0.5 * k), 0, 0), DK)          # dark bands
        box(dk, (0.018, 0.045, 0.03), (-sg * L, 0, 0), DK)                                            # the end cap, the chain's eye
        i = len(P); P.append(['guide_arm_' + n, -1, [sg * X, Y[sg], PZ], [0., 0., 0., 1.]])
        add(i, [(PAINT, None, a), (DARK, None, dk)])
        c, wt = Shapes(), Shapes()
        length = Y[sg] - 0.045 - FOOT; w = 0.16
        pitch = 0.085; count = round((length - w) / pitch); pitch = (length - w) / count
        for k in range(count):
            y1 = -k * pitch + 0.008; y0 = -(k + 1) * pitch - 0.008; t = 0.0075; r = 0.026
            for e in (1, -1):
                if k % 2: box(c, (t, (y1 - y0) / 2, t), (e * r, (y0 + y1) / 2, 0), ST)
                else: box(c, (t, (y1 - y0) / 2, t), (0, (y0 + y1) / 2, e * r), ST)
            for y in (y0 + t, y1 - t):
                box(c, (r, t, t) if k % 2 else (t, t, r), (0, y, 0), ST)
        cyl_y(wt, 0, 0, 0.055, -length, -length + w, W)
        j = len(P); P.append(['guide_chain_' + n, i, [-sg * L, -0.045, 0.], [0., 0., 0., 1.]])
        P.append(['guide_chain_%s_tip' % n, j, [0., -length, 0.], [0., 0., 0., 1.]])
        add(j, [(STEEL, None, c), (PAINT, 'smv', wt)])
    write_mesh(p, m)
    h = 0xcbf29ce484222325
    for b in open(p, 'rb').read(): h = ((h ^ b) * 0x100000001b3) & 0xFFFFFFFFFFFFFFFF
    f = F(d + '/concrete_paver.walk.toml'); k = f.t.index('mesh_hash = "') + 13
    f.t = f.t[:k] + '%016x' % h + f.t[k + 16:]; f.save()

def toml(d):
    f = F(d + '/concrete_paver.toml'); t = ''
    for sg, n in ((1, 'l'), (-1, 'r')):
        t += '''# The %s guide arm: folded along the front beam at 0, straight ahead at 90; the step script swings it out while Widen is on.
[[body]]
name = "guide_arm_%s"
part = "guide_arm_%s"
origin = [%.3f, %.3f, %.3f]
mass = 40
inertia = [12.0, 12.0, 2.0]
shape = [{ box = [0.03, 0.03, 0.03], at = [%.3f, %.3f, %.3f], ground = false }]

[[joint]]
name = "guide_%s"
kind = "hinge"
parent = "hull"
child = "guide_arm_%s"
at = [%.3f, %.3f, %.3f]
axis = [0.0, %.1f, 0.0]
min_deg = -2
max_deg = 92

[[ram]]
name = "guide_ram_%s"
joint = "guide_%s"
pump = "pump"
rate_deg = 45

''' % ('left' if sg > 0 else 'right', n, n, sg * X, Y[sg], PZ, sg * X, Y[sg], PZ, n, n, sg * X, Y[sg], PZ, sg, n, n)
    f.one('[[track_pair]]\n', t + '[[track_pair]]\n')
    k = ''.join('''[[key_fob]]
part = "guide_chain_%s"      # the chain on the guide arm, swung by the machine's motion
length = 0.5
damping = 0.35
max_deg = 40

''' % n for n in 'lr')
    f.one('[[engine_voice]]\n', k + '[[engine_voice]]\n')
    f.save()

def step(d):
    f = F(d + '/concrete_paver_step.luau'); o = f.one
    o('    kit.pins(dt, paveOn)\n', '    kit.pins(dt, paveOn)\n    kit.guides(dt, transport)\n')
    o('function kit.pins(dt: number, paveOn: boolean)\n', '''-- (the two guide arms with their chains: kit.guides, after dial)
function kit.pins(dt: number, paveOn: boolean)
''')
    o('toWorld(s * 1.65, panY(), 4.5)', 'toWorld(s * 1.65, panY(), 5.3)')     # the pin and its reading, at the chain
    o('kit.lapAt(s, 3.85 + 0.25 * kit.lapRow)', 'kit.lapAt(s, 4.65 + 0.25 * kit.lapRow)')
    o('function step(dt)\n', '''-- The guide arms: both swing out when Widen goes on; once the old slab is found only the one over its edge stays out. A slab
-- lost for less than 4 s changes nothing. The chain hangs where the pan's overlap is 2 m.
kit.arms = { { s = 1, joint = "guide_l", ram = machine.ram("guide_ram_l") }, { s = -1, joint = "guide_r", ram = machine.ram("guide_ram_r") } }
function kit.guides(dt: number, transport: boolean)
    if kit.side ~= 0 then
        kit.armSide, kit.armLost = kit.side, 0
    else
        kit.armLost += dt
        if kit.armLost > 4 or not kit.widen then kit.armSide = 0 end
    end
    local out = kit.widen and not transport
    for _, a in kit.arms do
        dial(a.ram, a.joint, if out and kit.armSide ~= -a.s then 90 else 0)
    end
end

function step(dt)
''')
    o('bare = 0, none = false }\n', 'bare = 0, none = false,\n    arms = {}, armSide = 0, armLost = 0 }\n')
    f.save()

if __name__ == '__main__':
    for d in sys.argv[1:]: mesh(d); toml(d); step(d)
