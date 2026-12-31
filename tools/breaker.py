"""A hydraulic breaker for the Big Dig 352 and 395: python tools/breaker.py <mods folder with bigdig352 and bigdig395>   (in place, once)

Our own model, script and sound. An attachment on [hooks]: a housing the bracket pins and a chisel on a slider, which its step script
drives up and out while it is switched on (the game excavator's breaker control, a tap of Thumb). The game lets no cutting body into its hard materials (rock, concrete, asphalt,
quartz, ice), so there the host's copy of the carrier's render script breaks a patch at a time into rubble with the loader's ground edits.
An attachment can have no sound of its own, so each machine gets a loop voice that plays while the breaker works with one of these on
(the breaker tells it through the loader's store). Loose boulders are bodies, not ground: the kit's rock jaw splits those, a unit an attachment may not have, so each machine carries a
hidden one on its coupler with its mouth at the chisel's point, and the hidden belt a jaw must lay on, run only while a breaker works.
Run after roof_352.py and before dig_page.py.
Frame: the bracket's own, +x left, tool pointing +z, tipped 10 degrees as the S70 standard hangs; raised H to lie on the ground.
"""
import math, os, re, sys, tomllib, wave
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mesh_io

DT = np.dtype([("p", "<3f4"), ("n", "<3f4"), ("c", "u1", 4)])
A = math.radians(9.99721)
SIZES = {
    "bigdig352": dict(stem="bd352_breaker", id="bigdig352_breaker", name="50t hydraulic breaker", hx=0.30, ht=0.34, s1=2.15, nose=2.45, tip=3.30, r=0.09,
                      shell=3400, chisel=300, blows=6, relief=260000, stroke=0.09, radius=0.6, deep=0.15, bite=2.5, blunt=0.14),
    "bigdig395": dict(stem="bd395_breaker", id="bigdig395_breaker", name="90t hydraulic breaker", hx=0.37, ht=0.42, s1=2.62, nose=2.98, tip=3.95, r=0.105,
                      shell=6300, chisel=450, blows=5, relief=420000, stroke=0.11, radius=0.75, deep=0.20, bite=2.0, blunt=0.17),
}
PAINT, TRIM, STEEL, DARK = 0, 1, 3, 4


def rd(*p):
    return open(os.path.join(*p), encoding="utf-8", newline="").read().replace("\r\n", "\n")


def wr(t, *p):
    open(os.path.join(*p), "w", encoding="utf-8", newline="\n").write(t)


class Shape:
    """Flat-faced solids in (x, t, s): t along the coupler's pin line, s down the tool."""
    def __init__(self, H):
        self.H, self.v, self.i = H, {}, {}

    def at(self, p):
        x, t, s = p
        return np.array([x, t * math.cos(A) - s * math.sin(A) + self.H, t * math.sin(A) + s * math.cos(A)])

    def face(self, slot, pts, inside):
        q = [self.at(p) for p in pts]
        n = np.cross(q[1] - q[0], q[2] - q[0])
        n /= np.linalg.norm(n)
        if n @ (np.mean(q, 0) - self.at(inside)) < 0:
            q, n = q[::-1], -n
        v, ix = self.v.setdefault(slot, []), self.i.setdefault(slot, [])
        b = len(v)
        v += [(p, n) for p in q]
        for k in range(1, len(q) - 1):
            ix += [b, b + k, b + k + 1]

    def plate(self, slot, outline, x0, x1):
        """A convex outline in (t, s) pulled from x0 to x1."""
        c = ((x0 + x1) / 2, *np.mean(outline, 0))
        for x in (x0, x1):
            self.face(slot, [(x, *p) for p in outline], c)
        for p, q in zip(outline, outline[1:] + outline[:1]):
            self.face(slot, [(x0, *p), (x1, *p), (x1, *q), (x0, *q)], c)

    def box(self, slot, x0, x1, t0, t1, s0, s1, bev=0.0):
        self.plate(slot, [(t0 + bev, s0), (t1 - bev, s0), (t1, s0 + bev), (t1, s1 - bev), (t1 - bev, s1), (t0 + bev, s1), (t0, s1 - bev), (t0, s0 + bev)] if bev
                   else [(t0, s0), (t1, s0), (t1, s1), (t0, s1)], x0, x1)

    def turned(self, slot, rings, axis="s", at=(0, 0, 0), n=20):
        """Rings (place, radius) along s or x."""
        def p(u, r, k):
            a = 2 * math.pi * k / n
            c, d = r * math.cos(a), r * math.sin(a)
            return (at[0] + c, at[1] + d, at[2] + u) if axis == "s" else (at[0] + u, at[1] + c, at[2] + d)
        mid = lambda u: (at[0], at[1], at[2] + u) if axis == "s" else (at[0] + u, at[1], at[2])
        for (u0, r0), (u1, r1) in zip(rings, rings[1:]):
            for k in range(n):
                q = [p(u0, r0, k), p(u0, r0, k + 1), p(u1, r1, k + 1), p(u1, r1, k)]
                q = q[:3] if r1 < 1e-6 else q[1:] if r0 < 1e-6 else q
                if abs(u1 - u0) > 1e-9:
                    self.face(slot, q, mid((u0 + u1) / 2 - (r1 - r0) * 0.5 * (1 if u1 > u0 else -1)) if abs(r1 - r0) > abs(u1 - u0) else mid((u0 + u1) / 2))
        for (u, r), o in ((rings[0], rings[1]), (rings[-1], rings[-2])):
            if r > 1e-6:
                self.face(slot, [p(u, r, k) for k in range(n)], mid(o[0]))

    def prims(self, part, origin):
        for slot in self.v:
            a = np.zeros(len(self.v[slot]), DT)
            a["p"] = [p - origin for p, _ in self.v[slot]]
            a["n"] = [n for _, n in self.v[slot]]
            a["c"] = 255
            yield [part, slot, None], a.tobytes(), list(self.i[slot])


def build(folder, z):
    hx, ht, s1, nose, tip, r = (z[k] for k in ("hx", "ht", "s1", "nose", "tip", "r"))
    H = round(tip * math.sin(A) + 0.12, 3)
    f = lambda v: "%.5g" % (round(v, 5) + 0.0)
    vec = lambda v: "[" + ", ".join(f(c) for c in v) + "]"
    sh, ch = Shape(H), Shape(H)
    # ---- the housing
    for m in (-1, 1):
        x = m * 0.2441
        sh.plate(TRIM, [(-0.46, -0.07), (-0.40, -0.13), (-0.26, -0.13), (0.26, -0.13), (0.40, -0.13), (0.46, -0.07), (0.46, 0.22), (-0.46, 0.22)], x - 0.03, x + 0.03)
        for t in (-0.339, 0.339):                                    # the two pins the coupler holds, and their collars
            sh.turned(STEEL, [(-0.035, 0.085), (0.035, 0.085)], "x", (x + m * 0.05, t, 0.0))
    for t in (-0.339, 0.339):
        sh.turned(STEEL, [(-0.33, 0.05), (0.33, 0.05)], "x", (0, t, 0.0))
    sh.box(TRIM, -hx - 0.02, hx + 0.02, -0.50, 0.50, 0.21, 0.29)
    for x in (-0.14, 0.14):
        for t in (-0.44, 0.44):
            sh.turned(STEEL, [(0.0, 0.035), (0.045, 0.035)], "s", (x, t, 0.165), 6)
    pl = 0.05                                                        # the two side plates, cut in toward the nose
    for m in (-1, 1):
        a, b = sorted((m * hx, m * (hx - pl)))
        sh.plate(PAINT, [(-ht, 0.29), (ht, 0.29), (ht, s1 * 0.80), (ht * 0.72, s1), (-ht * 0.72, s1), (-ht, s1 * 0.80)], a, b)
        a, b = sorted((m * hx, m * (hx + 0.018)))                    # wear strips and a dark panel
        for t in (-ht + 0.05, ht - 0.05):
            sh.box(TRIM, a, b, t - 0.035, t + 0.035, 0.45, s1 * 0.76)
        a, b = sorted((m * hx, m * (hx + 0.008)))
        sh.box(DARK, a, b, -ht * 0.45, ht * 0.45, s1 * 0.30, s1 * 0.52, 0.03)
        for s in (0.42, s1 * 0.60, s1 * 0.74, s1 * 0.90):            # through bolts
            for t in (-ht * 0.55, ht * 0.55):
                sh.turned(STEEL, [(0.0, 0.034), (0.03, 0.034)] if m > 0 else [(-0.03, 0.034), (0.0, 0.034)], "x", (m * hx, t, s), 6)
        sh.turned(STEEL, [(0.0, 0.06), (0.035, 0.06)] if m > 0 else [(-0.035, 0.06), (0.0, 0.06)], "x", (m * hx, 0, s1 * 0.93), 16)   # the chisel's keeper pin
    i = hx - pl
    sh.box(TRIM, -i, i, -ht + 0.04, ht - 0.04, 0.29, s1 * 0.30)      # the back head
    sh.box(DARK, -i, i, -ht + 0.10, ht - 0.10, s1 * 0.30, s1 * 0.80)  # the cylinder between the plates
    for t in (-1, 1):                                                # its four tie rods
        for x in (-0.6, 0.6):
            sh.turned(STEEL, [(s1 * 0.30, 0.03), (s1 * 0.80, 0.03)], "s", (x * i, t * (ht - 0.075), 0), 10)
    sh.plate(TRIM, [(-ht + 0.06, s1 * 0.80), (ht - 0.06, s1 * 0.80), (ht * 0.66, s1 + 0.02), (-ht * 0.66, s1 + 0.02)], -i, i)
    sh.turned(TRIM, [(s1 - 0.02, i * 0.92), (nose - 0.10, i * 0.80), (nose, r * 1.55)])
    for x in (-0.12, 0.12):                                          # the two hose ports
        sh.turned(STEEL, [(-0.05, 0.05), (0.05, 0.05)], "x", (x, ht - 0.01, 0.42), 12)
    # ---- the chisel: a round shank to a four-sided point
    ch.turned(STEEL, [(nose - 0.30, r), (tip - 0.42, r), (tip - 0.05, r * 0.32), (tip, 0.0)])
    co = ch.at((0, 0, nose))
    parts = [["shell", -1, [0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]], ["chisel", 0, [float(c) for c in co], [0.0, 0.0, 0.0, 1.0]]]
    m = dict(parts=parts, prims=[], verts=[], idx=[])
    for k, (g, o) in enumerate(((sh, np.zeros(3)), (ch, co))):
        for p, v, ix in g.prims(k, o):
            m["prims"].append(p), m["verts"].append(v), m["idx"].append(ix)
    mesh_io.write_mesh(os.path.join(folder, z["stem"] + ".mesh"), m)

    # ---- the item
    def bx(hw, ht_, s0, s1_, x=0.0, t=0.0, more=""):
        return "  { box = %s, at = %s, rot_deg = [9.99721, 0.0, 0.0]%s }," % (vec((hw, ht_, (s1_ - s0) / 2)), vec(sh.at((x, t, (s0 + s1_) / 2))), more)
    g = ", grains = true"
    d = np.array([0, -math.sin(A), math.cos(A)])
    face = sh.at((0, 0, tip - 0.02))
    rows = f'''name = "{z['name']}"

# A hydraulic breaker of our own (tools/breaker.py): the game's own breaker control, a tap of Thumb, switches it on and off, and the chisel strikes about {z['blows']} times a second.
[scripts]
step = "{z['stem']}_step.luau"

[[body]]
name = "shell"
part = "shell"
mass = {z['shell']}
bears = {{ edge = 0.08 }}
tool_coat = true
shape = [
{bx(0.03, 0.40, -0.04, 0.22, -0.2441, 0, g)}
{bx(0.03, 0.40, -0.04, 0.22, 0.2441, 0, g)}
{bx(hx + 0.02, 0.46, 0.21, 0.29, 0, 0, g)}
{bx(hx, ht, 0.29, s1 * 0.80, 0, 0, g)}
{bx(hx, ht * 0.86, s1 * 0.80, s1, 0, 0, g)}
{bx(i * 0.80, i * 0.80, s1, nose, 0, 0, g)}
]

[[body]]
name = "chisel"
part = "chisel"
origin = {vec(co)}
mass = {z['chisel']}
# Blunt, and its lowest box wider than the drawn point: the ground gives way at its material's cut, 5 MPa in rock and concrete, over the
# area that meets it, and a drawn point's few square centimetres let the arm push it straight through a slab.
cut = {{ sharpness = 0.3, face = {{ width = {f(2 * r)}, height = {f(2 * r)}, thickness = 0.05, at = {vec(face)} }} }}
shape = [
{bx(r * 0.88, r * 0.88, nose - 0.30, tip - 0.30)}
{bx(z['blunt'], z['blunt'], tip - 0.30, tip)}
]

# right out at 0; a blow draws it back and throws it out
[[joint]]
name = "blow"
kind = "slider"
parent = "shell"
child = "chisel"
at = {vec(co)}
axis = {vec(d)}
min = {-z['stroke'] - 0.02:.3f}
max = 0.0
start = 0.0

[[ram]]
name = "blow_ram"
joint = "blow"
rate = 3.0
relief = {z['relief']}

[[control]]
name = "breaker"
label = "Breaker on / off"
kind = "axis"
ends = ["On / off", "On / off"]
like = "excavator.thumb"          # the control that starts and stops the game excavator's breaker: a tap of O or U

[hooks]
offset = [0.0, {-H}, 0.0]
bar = [0.0, 0.33385, 0.05885]
ear_x = 0.25
seat_radius = 0.08

[[recovery]]
body = "shell"
side = "rear"
at = {vec(sh.at((0, 0.50, 0.25)))}
through = [1.0, 0.0, 0.0]
face = {vec((0, math.cos(A), math.sin(A)))}
drawn = false
name = "hook"

[model]
file = "{z['stem']}.mesh"
coarse = "{z['stem']}.coarse"
axes = ["left", "up", "forward"]
color = [0.93, 0.62, 0.10]
trim = [0.20, 0.21, 0.23]
'''
    tomllib.loads(rows)
    wr(rows, folder, z["stem"] + ".toml")
    wr(STEP % dict(blows=z["blows"], stroke=z["stroke"], stem=z["id"]), folder, z["stem"] + "_step.luau")
    sound(os.path.join(folder, z["stem"] + ".wav"), z["blows"], 1.0 if z["blows"] == 6 else 0.82)
    man = rd(folder, "mod.toml").rstrip("\n")
    wr(man + '\n\n[[item]]\nid = "%s"\nfile = "%s.toml"\n' % (z["id"], z["stem"]), folder, "mod.toml")
    print("%s: %.2f m from the pins to the point, H %.3f, %d triangles" % (z["id"], tip, H, sum(len(i) for i in m["idx"]) // 3))


STEP = '''--!strict
-- Breaker (tools/breaker.py): while it is switched on the chisel is drawn back smoothly and thrown out, %(blows)d times a second.
local BLOW = 1 / %(blows)d      -- s a blow
local BACK = 0.6        -- the share of it spent drawing back
local STROKE = %(stroke)s     -- m
local ram = machine.ram("blow_ram")
local chisel = machine.body("chisel")
local on, held, seen = false, false, -1
local clock, since, blows = 0, 0, 0
local least, press, hit = 0, 0, "nothing"

local function place(t: number): number      -- where the chisel should stand at t of a blow
    if t < BACK then return -STROKE * (1 - math.cos(math.pi * t / BACK)) / 2 end
    return -STROKE * (1 + math.cos(math.pi * (t - BACK) / (1 - BACK))) / 2
end

-- Whether it is on, for the machine that carries it: both scripts run on the game of the player who works them, so the loader's store,
-- this player's own, passes it: 0 off, and a count that keeps going up while it is on, since this script stops when it is let go.
local told, tell, beat = -1, 0, 0
local function pass(dt: number)
    if store == nil or store.set == nil then return end
    tell -= dt
    local want = if on then 1 else 0
    if told == want and (tell > 0 or want == 0) then return end
    tell = 0.25
    beat = beat %% 1000 + 1
    pcall(store.set, "bigdig_breaker", "on", if on then beat else 0)
    told = want
end

function step(dt: number)
    local at = machine.joint("blow")
    local want = 0
    -- a tap either way of the control
    local lever = math.abs(machine.lever("breaker"))
    local pressed = lever > 0.5 and not held
    held = if held then lever > 0.3 else lever > 0.5
    -- let go and picked up again: this did not run in between, and it starts from off
    if world ~= nil and world.tick ~= nil then
        local ok, now = pcall(world.tick)
        if ok and type(now) == "number" then
            if seen >= 0 and now - seen > 30 then on = false end
            seen = now
        end
    end
    -- off by itself with the engine or the driver gone; the carrier keeps the same count for its sound
    if not machine.running() or not machine.occupied() then
        on = false
    elseif pressed then
        on = not on
        machine.toast(if on then "Breaker on" else "Breaker off")
    end
    pass(dt)
    if on then
        clock += dt / BLOW
        if clock >= 1 then clock -= 1 blows += 1 end
        want = place(clock)
        least, press = math.min(least, at), math.max(press, machine.cut_force())
        hit = chisel:touching() or hit
        since += dt
        if since > 5 then
            print(string.format("%(stem)s: %%d blows, chisel back %%.3f m, on %%s, %%.0f kN", blows, -least, hit, press / 1000))
            since, blows, least, press, hit = 0, 0, 0, 0, "nothing"
        end
    else
        clock = 0
    end
    ram:ask(math.clamp((want - at) / dt / ram:rate(), -1, 1), 1)
end
'''


def sound(path, blows, pitch):
    """A second of blows, made here: a dull thud, the steel's ring and a crack, wrapped round so the loop has no seam."""
    sr = 48000
    rng = np.random.default_rng(blows)
    out = np.zeros(sr)
    t = np.arange(int(0.45 * sr)) / sr
    for b in range(blows):
        k = 1 + rng.uniform(-0.02, 0.02)
        h = 0.9 * np.sin(2 * np.pi * (62 * pitch * t + 26 * (1 - np.exp(-t / 0.018)) * 0.12)) * np.exp(-t / 0.055)
        for q, a, dcy in ((410, .30, .07), (935, .26, .055), (1610, .20, .05), (2480, .15, .035), (3730, .08, .025)):
            h += a * np.sin(2 * np.pi * q * pitch * k * t + rng.uniform(0, 6)) * np.exp(-t / dcy)
        n = rng.normal(size=len(t))
        n = np.convolve(n, np.ones(5) / 5, "same")
        h += 0.9 * n * np.exp(-t / 0.012) + 0.10 * n * np.exp(-t / 0.10)
        h *= np.minimum(t / 0.0015, 1) * rng.uniform(0.92, 1.0) * np.minimum((t[-1] - t) / 0.02, 1)
        np.add.at(out, (np.arange(len(t)) + int(b * sr / blows)) % sr, h)
    out = np.tanh(1.3 * out / np.abs(out).max())
    out = (out / np.abs(out).max() * 0.8 * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(sr), w.writeframes(out.tobytes())


CAR_TOML = '''
# ---- The hydraulic breaker's sound (tools/breaker.py): 1 while a breaker it carries is on, set by its step script
[[value]]
name = "breaking"

[[loop_voice]]
name = "breaker"
file = "%s.wav"
gain = 0.9
ease_s = 0.05

# ---- Boulders (tools/breaker.py): the kit's rock jaw, hidden, its mouth just past the chisel's point. It splits a boulder there into
# real pieces and turns the small ones into gravel, which the belt lets fall by the point. The step script runs both, breaker on only.
[[belt]]
name = "rubble"
body = "coupler"
loop = "rubble"
speed = 1.5
area = 0.10
rider_lift = 0.0
hood = { front = 0.10, foot = -0.10 }
drop = 0.05

[[jaw]]
name = "splitter"
body = "coupler"
onto = "rubble"
at = [0.0, @AY@, @AZ@]
half = [0.60, 0.75]
reach = 0.25
lift = 1.0
chamber = 1.0
fit = [0.40, 0.55]
whole_m3 = 0.05
break_s = @BREAK@
break_lift = 1.0
break_throw = 0.05
rate_lps = 150
yield = 1.4
draw = { fixed_top = [@Y1@, @Z0@], fixed_foot = [@Y2@, @Z1@], swing_top = [@Y4@, @Z0@], swing_foot = [@Y3@, @Z1@] }
'''
GROUND = '''    local REACH = @REACH@       -- m from the pins to the chisel's point
    local RADIUS, DEEP = @RADIUS@, @DEEP@
    local BITE_S, SETTLE_S = @BITE@, 0.15      -- s of hammering on one spot before it breaks
    local STAY = 0.35       -- m the point may wander on it
    local DEEPEST, FACE = 1.2, 1.5      -- m: rubble left standing over a spot, and the most a bite takes off a face
    local HARD: { [string]: string } = { rock = "gravel", concrete = "gravel", asphalt = "gravel", quartz = "quartz_gravel", ice = "snow", walk = "gravel", space_rock = "quartz_gravel" }
    local able = terrain ~= nil and terrain.dig ~= nil and terrain.fill ~= nil and terrain.height ~= nil and terrain.material ~= nil
    local time = 0
    local gap, on, bites = 99, "nothing", 0      -- for the log: the point over the ground, what lies there, and the bites taken
    local spots: { any } = {}           -- where hard ground lies under rubble of ours: { x, z, its height, its name }
    local open: any = nil               -- a patch dug off, to be filled in a moment
    local noted: { [string]: boolean } = {}

    local function say(text: string)
        if noted[text] then return end
        noted[text] = true
        print("breaker: " .. text)
    end
    local function top(x: number, z: number): (number?, string?)
        local h = terrain.height(x, z)
        if h == nil then say("no ground height here") return nil, nil end
        local ok, name = pcall(terrain.material, x, h - 0.03, z)
        if not ok or name == nil then say("the ground's material cannot be read: " .. tostring(name)) return h, nil end
        return h, tostring(name)
    end
    local function rubble(name: string): number?
        if crusher_rocks ~= nil and crusher_rocks.material ~= nil then
            local ok, id = pcall(crusher_rocks.material, HARD[name])
            if ok and type(id) == "number" and id >= 0 then return id end
        end
        return nil
    end
    local function under(x: number, z: number): any
        for i, s in spots do
            if (s[1] - x) ^ 2 + (s[2] - z) ^ 2 < (0.5 * RADIUS) ^ 2 then return i end
        end
        return nil
    end

    local function fill(o: any)
        local h, name = top(o.x, o.z)
        if h == nil then return end
        local i = under(o.x, o.z)
        if i ~= nil then table.remove(spots, i) end
        if name ~= nil and HARD[name] ~= nil then
            if #spots >= 40 then table.remove(spots, 1) end
            table.insert(spots, { o.x, o.z, h, name })
        end
        local id = rubble(o.name)
        if id == nil then say("no rubble without crusher_rocks: the broken ground is taken away") return end
        local v = terrain.fill(o.x, o.z, RADIUS, o.cut, id)
        say(string.format("broke %s %.2f m deep, %.2f m3 out, %.2f m3 of %s back, on %s", o.name, o.cut, o.v, v, HARD[o.name], tostring(name)))
    end

    -- the hard ground the point stands on or in: its place, how far a bite goes, and what it is
    local function hard(): any
        -- Body:position() is the machine's zero carried along with the body, not the body's own origin, which stands breaker_y and _z from it
        local up, fwd = bRot:up(), bRot:forward()
        local tip = bRot:position() + up * tune.breaker_y + fwd * tune.breaker_z + (fwd * 0.98482 - up * 0.1736) * REACH
        local h, name = top(tip.x, tip.z)
        if h ~= nil then gap, on = tip.y - h, tostring(name) end
        if h == nil or name == nil or tip.y > h + 0.25 then return nil end
        say("the point is in " .. name)
        if HARD[name] ~= nil then
            return { x = tip.x, z = tip.z, cut = math.clamp(h - tip.y + DEEP, DEEP, FACE), name = name }
        end
        local i = under(tip.x, tip.z)
        if i == nil then return nil end                     -- soft ground: the chisel cuts that itself
        local s = spots[i]
        local over = h - s[3]
        if tip.y > s[3] + 0.25 or over > DEEPEST then return nil end
        return { x = tip.x, z = tip.z, cut = math.max(over, 0) + DEEP, name = s[4] or "rock" }
    end
    local look, sx, sz = 0, 0, 0

    -- a guest's own game: did the host's break the ground where this one saw a bite due?
    local missed = 0
    local function check(o: any)
        local h, name = top(o.x, o.z)
        if h == nil then return end
        if name ~= o.name or math.abs(h - o.h) > 0.03 then
            bites, missed = bites + 1, 0
            return
        end
        missed += 1
        if missed == 2 then
            print("breaker: the host's game leaves the ground as it is: no mod loader there, or its extended Luau is off")
            machine.toast("Breaker: the host's game is not breaking ground")
        end
    end

    -- mine: this game may change the ground
    local function ground(dt: number, go: boolean, mine: boolean)
        if not able then
            if go then say("no ground edits in this game") end
            return
        end
        if open ~= nil then
            open.at -= dt
            if open.at <= 0 then
                local o = open
                open = nil
                if o.h ~= nil then check(o) else fill(o) end
            end
            return
        end
        if not go then time, look = 0, 0 return end
        look += dt
        if look < 0.1 then return end
        local spent = look
        look = 0
        local o = hard()
        if o == nil then time = math.max(0, time - spent) return end
        if time <= 0 or (o.x - sx) ^ 2 + (o.z - sz) ^ 2 > STAY ^ 2 then time, sx, sz = 0, o.x, o.z end
        time += spent
        if time < BITE_S then return end
        time = 0
        if not mine then
            o.h, o.at = terrain.height(o.x, o.z), 2.5
            if o.h ~= nil then open = o end
            return
        end
        o.v = terrain.dig(o.x, o.z, RADIUS, o.cut)
        if o.v > 0 then
            bites += 1
            o.at = SETTLE_S
            open = o
        else
            say("the ground would not be dug: " .. o.name)
        end
    end
'''
CAR_STEP = '''

-- ======================================================================
-- The hydraulic breaker (tools/breaker.py): the breaker keeps its switch and passes it through the loader's store, since a pinned tool
-- cannot be found by its place in the loader's list of machines. While it is on: the sound's value, and the hidden jaw at the
-- chisel's point that splits boulders, with the belt it lays small ones on.
-- ======================================================================
do
    local bStep = step
    local bValue, bRot = machine.value("breaking"), machine.body("rotator")
    local bJaw, bBelt = machine.jaw("splitter"), machine.belt("rubble")
    local bOn, bAsk, bTail = false, 0, 0
    local bBeat, bStill = 0, 9
    local bSplit, bSmall, bSince = 0, 0, 0
@GROUND@
    if store ~= nil and store.set ~= nil then pcall(store.set, "bigdig_breaker", "on", 0) end      -- one left on by an earlier game
    function step(dt)
        bStep(dt)
        bAsk -= dt
        if not machine.running() or not machine.occupied() then
            bOn = false
        elseif bAsk <= 0 then
            -- its count goes up while it is on; one that stands still was let go
            bAsk = 0.1
            local was, v = bOn, 0
            if store ~= nil and store.get ~= nil then
                local ok, x = pcall(store.get, "bigdig_breaker", "on")
                v = ok and tonumber(x) or 0
            end
            bStill = if v ~= bBeat then 0 else bStill + 0.1
            bBeat = v
            bOn = v > 0 and bStill < 0.55
            if bOn and not was then print("breaker: on, splitter running") end
        end
        local host = loader ~= nil and loader.is_host ~= nil and loader.is_host()
        bValue:set(if not bOn then 0 elseif host then 1 else 2)
        ground(dt, bOn, host)
        -- the belt runs on for a moment so what the jaw holds still falls out
        bTail = if bOn then 2 else math.max(0, bTail - dt)
        bJaw:run(if bOn or bTail > 0 and bJaw:chewing() then 1 else 0)
        bBelt:run(if bTail > 0 then 1 else 0)
        if bJaw:broke() then bSplit += 1 end
        if bJaw:took() then bSmall += 1 end
        bSince = if bTail > 0 then bSince + dt else 0
        if bSince > 5 then
            print(string.format("breaker: %d boulders split, %d small ones to gravel, %d bites of hard ground, point %.2f m over %s", bSplit, bSmall, bites, gap, on))
            bSince, bSplit, bSmall, bites = 0, 0, 0, 0
        end
    end
end
'''
CAR_RENDER = '''

-- ======================================================================
-- The hydraulic breaker (tools/breaker.py) while the step script says one is on: its sound, on every game, and on the host's game the
-- breaking of hard ground for a guest who works it, since only the host's may change the ground. The game keeps every cutting body out of its hard materials (rock,
-- concrete, asphalt, quartz, ice), so where the chisel's point has hammered on one spot of it for BITE_S a patch is dug off, DEEP a time, and
-- put back as rubble, which a bucket can dig. Rubble under the point is struck through to the hard ground beneath, as deep as DEEPEST.
-- ======================================================================
do
    local bRender = render
    local bValue, bRot = machine.value("breaking"), machine.body("rotator")
    local bVoice = machine.voice("breaker")
@GROUND@
    function render(dt)
        bRender(dt)
        local v = bValue:get()
        bVoice:play(if v > 0.5 then 1 else 0)
        -- 2: worked by a guest, whose step script may not change the ground
        if loader ~= nil and loader.is_host ~= nil and loader.is_host() then ground(dt, v > 1.5, true) end
    end
end
'''


def hidden(folder, stem, z):
    """The jaw's numbers, and its belt: a loop of specks by the chisel that nobody sees, in the mesh and the rig file."""
    path = os.path.join(folder, stem + ".toml")
    t = rd(path)
    d = tomllib.loads(re.sub("@[A-Z0-9]+@", "0", t))
    o = next(b["origin"] for b in d["body"] if b["name"] == "rotator")
    on = lambda s: (o[1] - s * math.sin(A), o[2] + s * math.cos(A))       # a point s down the tool, as the machine is drawn
    y, a = on(z["tip"])
    ay, az = on(z["tip"] + 0.70)
    f = lambda v: "%.4f" % v
    for k, v in dict(AY=ay, AZ=az, BREAK=1.15 if z["blows"] == 6 else 0.9, Z0=a - 0.10, Z1=a + 0.15, Y1=y + 0.12, Y2=y + 0.04, Y3=y - 0.04, Y4=y - 0.12).items():
        assert "@%s@" % k in t, k
        t = t.replace("@%s@" % k, "%.2f" % v if k == "BREAK" else f(v))
    wr(t, path)
    hy, hz = on(z["tip"] - 0.45)
    r, run, n = 0.06, 0.5, 14
    tz = hz - run
    pts = [(tz, hy + r), (hz, hy + r)] + [(hz + r * math.sin(q), hy + r * math.cos(q)) for q in np.linspace(0, math.pi, 9)[1:-1]]
    pts += [(hz, hy - r), (tz, hy - r)] + [(tz - r * math.sin(q), hy - r * math.cos(q)) for q in np.linspace(0, math.pi, 9)[1:-1]]
    length = sum(math.dist(p, q) for p, q in zip(pts, pts[1:] + pts[:1]))
    rig = os.path.join(folder, d["model"]["rig"])
    g = rd(rig)
    assert "[loop." not in g
    g = g.rstrip("\n") + "\n\n# The breaker's hidden belt (tools/breaker.py)\n[loop.rubble]\nparts = [\"coupler\"]\npoints = [%s]\nlength = %.6f\nsegments = %d\nthickness = 0.0200\nwidth = 0.3000\n" % (
        ", ".join("[%.5f, %.5f, 0]" % p for p in pts), length, n)
    g += "".join('\n[[rubble_segment]]\nnode = "rubble_%03d"\nindex = %d\n' % (k, k) for k in range(n))
    g += "".join('\n[[rubble_support]]\nz = %.5f\ny = %.5f\nr = %.5f\nkind = "%s"\npart = 0\n' % (c, hy, r, k) for c, k in ((tz, "plain"), (hz, "drive")))
    g += "".join('\n[[rubble_pulley]]\nnode = "rubble_%s"\nradius_m = %.4f\n' % (k, r) for k in ("tail", "head"))
    tomllib.loads(g)
    wr(g, rig)
    path = os.path.join(folder, stem + ".mesh")
    m = mesh_io.read_mesh(path)
    names = [p[0] for p in m["parts"]]
    q = names.index("coupler")
    co, k = np.zeros(3), q                                            # the coupler's place, for the specks' own
    while k >= 0:
        assert abs(m["parts"][k][3][3]) > 0.99999
        co, k = co + m["parts"][k][2], m["parts"][k][1]
    e = 0.0005
    v = np.zeros(3, DT)
    v["p"], v["n"], v["c"] = [(0, 0, 0), (e, 0, 0), (0, 0, e)], (0, 1, 0), 255
    for name, zz in [("rubble_%03d" % k, hz - run / 2) for k in range(n)] + [("rubble_tail", tz), ("rubble_head", hz)]:
        m["parts"].append([name, q, [float(c) for c in np.array([0, hy, zz]) - co], [0.0, 0.0, 0.0, 1.0]])
        m["prims"].append([len(m["parts"]) - 1, DARK, None]), m["verts"].append(v.tobytes()), m["idx"].append([0, 2, 1])
    mesh_io.write_mesh(path, m)
    print("%s: splitter at %.2f %.2f, belt %.3f m, %d parts" % (stem, ay, az, length, len(m["parts"])))


def main(root):
    for mod, z in SIZES.items():
        folder = os.path.join(root, mod)
        assert z["id"] not in rd(folder, "mod.toml"), "it has the breaker already"
        build(folder, z)
        done = set()
        for stem in (("bigdig352",) if mod == "bigdig352" else ("bigdig395", "bigdig395_mass")):
            t = rd(folder, stem + ".toml")
            o = next(b["origin"] for b in tomllib.loads(t)["body"] if b["name"] == "rotator")
            rows = "# the rotator's origin in the machine, for the breaker's point (tools/breaker.py)\nbreaker_y = { value = %.4f, min = %.4f, max = %.4f }\nbreaker_z = { value = %.4f, min = %.4f, max = %.4f }\n" % (o[1], o[1], o[1], o[2], o[2], o[2])
            t = t.replace("\n[tune]\n", "\n[tune]\n" + rows, 1) if "\n[tune]\n" in t else t.rstrip("\n") + "\n\n[tune]\n" + rows
            t = t.rstrip("\n") + "\n" + CAR_TOML % z["stem"]
            wr(t, folder, stem + ".toml")
            hidden(folder, stem, z)
            sc = tomllib.loads(rd(folder, stem + ".toml"))["scripts"]
            ground = GROUND
            for k, v in (("REACH", z["tip"]), ("RADIUS", z["radius"]), ("DEEP", z["deep"]), ("BITE", z["bite"])):
                ground = ground.replace("@%s@" % k, str(v))
            for kind, code in (("step", CAR_STEP.replace("@GROUND@", ground)), ("render", CAR_RENDER.replace("@GROUND@", ground))):
                if sc[kind] not in done:
                    done.add(sc[kind])
                    wr(rd(folder, sc[kind]).rstrip("\n") + code, folder, sc[kind])


main(sys.argv[1])
