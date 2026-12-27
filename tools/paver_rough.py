"""Concrete Paver: the host's script keeps well under the game's 2000 steps a frame on long pours and rough ground (queues of a
fixed size, a too deep spot tried once a pass, the heavy jobs on frames of their own); a spot that shows no concrete is dug until its
top layer is through before it is poured again; low ground is told as such. Runs after paver_arm.py.
usage: paver_rough.py <mod folder>..."""
import re, sys
from paver_finish import F

LOOK = '''    local function secondLook()
        local visits = (if small.busy then 4 else 10) + math.min(8, (again.tail - again.head) // 50)
        for _ = 1, math.min(40, again.tail - again.head + 1) do
            local q = again.q[again.head % RING + 1]
            again.head += 1
            local more = clock < q[6]       -- not due yet: to the back, so it does not hold up the ones behind it
            local h = if more then nil else terrain.height(q[1], q[2])
            if h ~= nil then visits -= 1 end
            if h ~= nil and q[9] then
                -- dug: if the same layer is still on top, deeper, down to 0.9 m under the slab's top; else poured again
                local name = materialAt(q[1], h - 0.03, q[2])
                if q[10] ~= nil and name == q[10] and q[3] - h < 0.88 then
                    terrain.dig(q[1], q[2], 0.12, math.min(0.35, 0.9 - (q[3] - h)))
                    q[6], more = clock + 12, true
                else
                    if q[10] ~= nil then
                        under(q, h, if name == q[10] then "dug, same layer" else "dug through " .. q[10])
                    end
                    q[9], q[10] = nil, nil
                    local need = q[3] - h
                    if need > 0.005 and need < 1.15 then terrain.fill(q[1], q[2], 0.12, need, concreteId) end
                    q[6], more = clock + 45, true
                end
            elseif h ~= nil then
                local name = materialAt(q[1], h - 0.02, q[2])
                if name ~= "concrete" and materialAt(q[1], h - 0.05, q[2]) == "concrete" then name = "concrete" end
                if name == "concrete" then
                    if q[7] > 0 and q[7] < 8 and q[3] - h > 0.015 then
                        q[7] += 1
                        q[6], q[9], more = clock, true, true
                    elseif q[7] > 0 and q[7] < 8 and h - q[3] > 0.03 then
                        q[7] = 8
                        terrain.dig(q[1], q[2], 0.12, h - q[3])
                    elseif q[7] > 0 then
                        again.took += 1
                        under(q, h, "took")
                    end
                elseif q[7] < 2 then
                    under(q, h, "not concrete")
                    if q[7] == 0 then again.n += 1 end
                    q[7] += 1
                    local cut = h - q[3] + 0.15
                    if cut > 0.01 then terrain.dig(q[1], q[2], 0.12, math.min(1, cut)) end
                    q[6], q[9], q[10], more = clock + 12, true, name, true
                elseif q[7] < 8 and q[3] - h > 0.02 then
                    q[7] += 1
                    q[6], q[9], more = clock, true, true
                else
                    under(q, h, "given up")
                    again.lost += 1
                    q[4][q[5]] = pass
                end
            end
            if more then
                again.tail += 1
                again.q[again.tail % RING + 1] = q
            end
            if visits <= 0 then return end
        end
    end
'''

def render(d):
    f = F(d + '/concrete_paver_render.luau'); o = f.one
    # rings: a list that only grows is enlarged in one go, and that alone can spend a frame's steps
    o('    local frontQ, rearQ, jointQ = {}, {}, {}\n', '''    local RING = 1024
    local frontQ, rearQ, jointQ = table.create(RING, false), table.create(RING, false), {}
    local pass, passAt = 1, 0           -- a too deep or given up cell holds its pass's number, and is tried again on a later one
''')
    o('local again = { q = {}, head = 1, tail = 0, n = 0, lost = 0,', 'local again = { q = table.create(RING, false), head = 1, tail = 0, n = 0, took = 0, lost = 0,')
    o('                local lost = rear and (block[k] == false or (before ~= nil and before[k] == false))\n', '')
    # in sample: what the tables hold for the cell, an older pass's number read as nothing
    o('            local before = old[bk]\n', '''            local before = old[bk]
            local has: any = block[k]
            if has == nil and before ~= nil then has = before[k] end
            local lost = false
            if rear and has ~= nil and has ~= true and has < pass then has, lost = nil, true end
''')
    o('if (widen or finish) and rear and not block[k] then', 'if (widen or finish) and rear and not has then')
    o('if mark == 1 and not block[k] and not (before ~= nil and before[k]) then', 'if mark == 1 and not has and (if rear then rearTail - rearHead else frontTail - frontHead) < RING - 4 then')
    o('rearQ[rearTail] = cell', 'rearQ[rearTail % RING + 1] = cell')
    o('frontQ[frontTail] = cell', 'frontQ[frontTail % RING + 1] = cell')
    o('            local q = frontQ[frontHead]\n            frontQ[frontHead] = nil\n', '            local q = frontQ[frontHead % RING + 1]\n')
    o('            local q = rearQ[rearHead]\n            rearQ[rearHead] = nil\n', '            local q = rearQ[rearHead % RING + 1]\n')
    o('        if frontHead > frontTail then frontQ, frontHead, frontTail = {}, 1, 0 end\n', '')
    o('        if rearHead > rearTail then rearQ, rearHead, rearTail = {}, 1, 0 end\n', '')
    o('frontQ, frontHead, frontTail = {}, 1, 0\n', 'frontHead, frontTail = 1, 0\n')
    o('rearQ, rearHead, rearTail = {}, 1, 0\n', 'rearHead, rearTail = 1, 0\n')
    o('again.q, again.head, again.tail = {}, 1, 0\n            end\n        end\n        wasPaveOn', 'again.head, again.tail = 1, 0\n            end\n        end\n        wasPaveOn')
    if f.t.count('q[4][q[5]] = false\n                elseif need > 0.005') != 1: raise SystemExit('skip anchor')
    f.t = f.t.replace('q[4][q[5]] = false\n                elseif need > 0.005', 'q[4][q[5]] = pass\n                elseif need > 0.005')
    o('                if need <= 1.0 then\n', '                if need <= 1.0 and again.tail - again.head < RING - 4 then\n')
    o('again.q[again.tail] = q\n                end\n            end\n            budget', 'again.q[again.tail % RING + 1] = q\n                end\n            end\n            budget')
    a = f.t.index('    local function secondLook()\n'); b = f.t.index('\n    end\n', a) + 9
    f.t = f.t[:a] + LOOK + f.t[b:]
    # the pan bouncing about its highest paving height does not flick the pouring on and off
    o('local paving = (paveOn or kit.fin) and machine.running() and speed > 0.01 and lift < 0.25\n', '''local paving = (paveOn or kit.fin) and machine.running() and speed > 0.01 and lift < (if wasPaving then 0.25 else 0.22)
        -- a bounce is not a stop: it goes on for a third of a second, unless the pan is really up
        if paving then small.on = clock
        elseif wasPaving and clock - small.on < 20 and lift < 0.32 then paving = (paveOn or kit.fin) and machine.running() end
''')
    o('        if paving and not wasPaving then\n', '''        if paving and not wasPaving then
            if clock - passAt > 120 then pass, passAt = pass + 1, clock end
''')
    # the heavy jobs take turns: a line's cells, the 104 track shoes, the gauges
    o('                    if rearTurn then sample(', '                    small.busy = true\n                    if rearTurn then sample(')
    o('                    kit.look(kit.seed)\n', '                    small.busy = true\n                    kit.look(kit.seed)\n')
    o('                    kit.look(PROBE_Z)\n', '                    small.busy = true\n                    kit.look(PROBE_Z)\n')
    o('                sample(kit.gap, false)\n', '                small.busy = true\n                sample(kit.gap, false)\n')
    o('                    sample(kit.prime, false)\n', '                    small.busy = true\n                    sample(kit.prime, false)\n')
    o('        measure()\n', '        if not small.busy then measure() end\n')
    o('    local okGround, why = pcall(groundWork, dt)', '    small.busy = false\n    local okGround, why = pcall(groundWork, dt)')
    o('    if pace > 0.001 and (pace > 1 or small.n % 2 == 0) then\n', '''    local turned = pace > 0.001 and (pace > 1 or small.n % 2 == 0 or small.held > 0)
    if turned and small.busy and small.held < 2 then
        turned = false
        small.held += 1
    end
    if turned then
        small.held = 0
''')
    o('    if small.n % 3 ~= 0 then return end\n', '''    small.wait += 1
    if small.wait < 3 or ((turned or small.busy) and small.wait < 6) then return end
    small.wait = 0
''')
    f.t, n = re.subn(r'local small = \{ n = 0, dt = 0 \}', 'local small = { n = 0, dt = 0, held = 0, wait = 0, busy = false, on = 0 }', f.t); assert n == 1
    o('"poured again (host): %d cells, %d never took", again.n, again.lost)', '"poured again (host): %d cells, %d took, %d never took, %d waiting", again.n, again.took, again.lost, again.tail - again.head + 1)')
    f.save()

def step(d):
    f = F(d + '/concrete_paver_step.luau'); o = f.one
    a = f.t.index('            -- on loose ground the host'); b = f.t.index('        end\n    end\nend\n', a)
    f.t = f.t[:a] + '''            local x, y, z = toWorld(if kit.widen then -kit.side * 2 else 0, panY(), LAY_Z - 1.2)
            local h = terrain.height(x, z)
            local name = if h ~= nil then materialAt(x, h - 0.05, z) else nil
            if h ~= nil and y - h > 0.95 then
                -- a creek or a hole: the host's game pours a metre deep at most
                kit.none, kit.why = true, "ground too low"
                warnEvery("low", 8, string.format("Ground %.1f m too low here: fill it first", y - h))
            elseif h ~= nil and name ~= nil and math.abs(y - h) < 0.2 and kit.bare < 8 then
                -- up to the pan's height and still no concrete on top: poured, and it did not take
                warnEvery("loose", 10, "Concrete isn't taking on this " .. name)
            else
                kit.none, kit.why = true, "no concrete going down"
                warnEvery("bare", 10, "No concrete going down: stop and order a new paver")
            end
''' + f.t[b:]
    o('elseif kit.none then stop = "no concrete going down"', 'elseif kit.none then stop = kit.why')
    o('    arms = {}, armSide = 0,', '    why = "no concrete going down", arms = {}, armSide = 0,')
    f.save()

if __name__ == '__main__':
    for d in sys.argv[1:]: render(d); step(d)
