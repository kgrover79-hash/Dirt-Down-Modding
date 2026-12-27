"""Concrete Paver: cruise control (X; steering mode moves to Z) and overlap pins for widening a slab.
Runs after paver_grade.py. usage: paver_cruise.py <mod folder>..."""
import sys
class F:
    def __init__(s, p):
        s.p = p; s.t = open(p, encoding='utf-8', newline='').read(); s.crlf = '\r\n' in s.t; s.t = s.t.replace('\r\n', '\n')
    def one(s, a, b):
        assert s.t.count(a) == 1, (s.p, s.t.count(a), a[:100]); s.t = s.t.replace(a, b)
    def save(s): open(s.p, 'w', encoding='utf-8', newline='').write(s.t.replace('\n', '\r\n') if s.crlf else s.t)

def toml(d):
    f = F(d + '/concrete_paver.toml'); o = f.one
    o('kind = "press"\nkey = "X"\n', 'kind = "press"\nkey = "Z"\n')
    o('[[control]]\nname = "grooves"\n', '''[[control]]
name = "cruise"
label = "Cruise on / off (the range's speed)"
kind = "press"
key = "X"

[[control]]
name = "grooves"
''')
    o('[[filter]]\nname = "travel"\nthrottle = "throttle.value"\n', '''[[value]]
name = "drive_ask"     # the throttle as the step script passes it on: the stick's, or full ahead on cruise

[[filter]]
name = "travel"
throttle = "drive_ask.value"
''')
    f.save()

def step(d):
    f = F(d + '/concrete_paver_step.luau'); o = f.one
    o('look = 0, logged = 0 }\n', '''look = 0, logged = 0,
    drive = machine.value("drive_ask"), cruise = false, lost = 0, lapLook = 0, lapRow = 0, laps = {}, lapLogged = 0 }
''')
    o('-- Auto grade: with the grade lock on, the mould ram brings', '''-- Cruise: full ahead in the range picked (X), the driver steers. It lets go for the brake, reverse, the emergency stop,
-- an empty seat, a stopped engine, range 3 with Pave on, and a widening pour that has lost the old slab.
function kit.travel(dt: number, paveOn: boolean, estop: boolean)
    local throttle = machine.lever("throttle")
    local share = machine.lever("range")
    local range = if share < 0.05 then 1 elseif share < 0.5 then 2 else 3
    kit.lost = if paveOn and kit.widen and kit.side == 0 then kit.lost + dt else 0
    local stop: string? = nil
    if estop then stop = "emergency stop"
    elseif not machine.running() then stop = "engine stopped"
    elseif not machine.occupied() then stop = "seat empty"
    elseif machine.lever("brake") > 0.1 then stop = "brake"
    elseif throttle < -0.1 then stop = "reverse"
    elseif paveOn and range == 3 then stop = "range 3 is too fast to pave"
    elseif kit.lost > 0.6 then stop = "no old slab under the pan" end
    local pressed = machine.occupied() and machine.pressed("cruise")
    if kit.cruise and (pressed or stop ~= nil) then
        kit.cruise = false
        local text = if stop ~= nil then "Cruise off: " .. stop else "Cruise off"
        if machine.occupied() then machine.toast(text) end
        log(text)
    elseif pressed then
        if stop ~= nil then
            machine.toast("No cruise: " .. stop)
        else
            kit.cruise = true
            machine.toast(string.format("Cruise on, range %d (X, brake or reverse to stop)", range))
            log(string.format("cruise on, range %d", range))
        end
    end
    kit.drive:set(if kit.cruise then 1 else math.clamp(throttle, -1, 1))
end

-- How far the old slab reaches in under the pan from one end of it (side 1 left, -1 right) on a line lz ahead, in
-- metres; under 0 it lies that far outside the pan; nil: none within 3 m of it.
function kit.lapAt(side: number, lz: number): number?
    local function old(o: number): boolean
        return (kit.slabAt(side * (3.65 - o), lz))
    end
    local a, b                       -- a on the old slab, b off it
    if old(0.1) then
        a, b = 0.1, 0.6
        while old(b) do
            if b > 7 then return 7.3 end
            a, b = b, b + 0.5
        end
    else
        a, b = -0.4, 0.1
        while not old(a) do
            if a < -2.8 then return nil end
            a, b = a - 0.5, a
        end
    end
    for _ = 1, 5 do
        local m = (a + b) / 2
        if old(m) then a = m else b = m end
    end
    return (a + b) / 2
end

-- Widening: a pin on the ground ahead of the pan where the old slab's edge should run, 2 m in from the pan's end, with
-- the overlap there now. Pins on both sides until the old slab is found. Drawn on this player's screen only.
function kit.pins(dt: number, paveOn: boolean)
    if loader == nil or loader.marker == nil or not hasTerrain then return end
    if not kit.widen or not machine.occupied() then
        if kit.pinned then
            kit.pinned = false
            for _, s in { 1, -1 } do pcall(loader.marker, "paver_edge_" .. s, nil) end
        end
        kit.laps = {}
        return
    end
    kit.pinned = true
    kit.lapLook -= dt
    if kit.lapLook <= 0 then
        kit.lapLook = 0.1
        kit.lapRow = kit.lapRow % 4 + 1
        for _, s in { 1, -1 } do
            local rows = kit.laps[s] or {}
            kit.laps[s] = rows
            -- false: looked and none there
            rows[kit.lapRow] = if kit.side == -s then false else (kit.lapAt(s, 3.85 + 0.25 * kit.lapRow) or false)
        end
    end
    local lap = {}
    for _, s in { 1, -1 } do
        local n, sum = 0, 0
        for _, v in kit.laps[s] or {} do
            if v then n += 1 sum += v end
        end
        if n >= 2 then lap[s] = sum / n end
    end
    local side = kit.side
    if side == 0 and (lap[1] == nil) ~= (lap[-1] == nil) then side = if lap[1] ~= nil then 1 else -1 end
    for _, s in { 1, -1 } do
        local id = "paver_edge_" .. s
        if side == -s then
            pcall(loader.marker, id, nil)
        else
            local x, y, z = toWorld(s * 1.65, panY(), 4.5)
            local text = "Old slab's edge here"
            if side == s then
                local v = lap[s]
                if v == nil then
                    text = "No old slab ahead"
                else
                    local d = 2 - v                  -- toward the old slab when over 0
                    local turn = if (d > 0) == (s > 0) then "left" else "right"
                    local way = if math.abs(d) <= 0.3 then "OK" else string.format("steer %s %.1f m", turn, math.abs(d))
                    text = if v < 0 then string.format("Old slab %.1f m outside, %s", -v, way)
                        else string.format("Overlap %.1f m, %s", v, way)
                    if paveOn and kit.side ~= 0 and machine.forward_speed() > 0.01 and (v < 1 or v > 3) then
                        warnEvery("lap", 10, text)
                    end
                    kit.lapLogged -= dt
                    if kit.lapLogged <= 0 then
                        kit.lapLogged = 5
                        log(string.format("overlap ahead %.2f m, old slab %s", v, s > 0 and "left" or "right"))
                    end
                end
            end
            pcall(loader.marker, id, x, terrain.height(x, z) or y, z, text, 0.5)
        end
    end
end

-- Auto grade: with the grade lock on, the mould ram brings''')
    o('''    local rise = kit.follow(dt, transport)
''', '''    local rise = kit.follow(dt, transport)
    kit.travel(dt, paveOn, estop)
    kit.pins(dt, paveOn)
''')
    f.save()

if __name__ == '__main__':
    for d in sys.argv[1:]: toml(d); step(d)
