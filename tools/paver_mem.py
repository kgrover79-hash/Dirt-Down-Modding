# paver_mem.py <mod folder>... : after paver_rough.py. The game charges a render for every 64 bytes the engine ASKS for, and the
# engine asks in 16 KB pages (256 steps). A list that grows gives its page back and asks again, at worst once for every cell
# of a line (7400 steps seen in a real Luau VM; the limit is 2000). So nothing here grows a list while it paves.
import sys
from paver_finish import F

def render(d):
    f = F(d + '/concrete_paver_render.luau'); o = f.one
    # a queued cell has all its ten places from the start
    o('''local cell: any = { (ix + 0.5) * c, (iz + 0.5) * c, top }
                if widen or rear then cell[4], cell[5] = block, k end
''', '''local keep = widen or rear
                local cell: any = { (ix + 0.5) * c, (iz + 0.5) * c, top, if keep then block else nil, if keep then k else nil, 0, 0, if lost then true else nil, nil, nil }
''')
    a = f.t.index('                if lost then cell[8] = true end'); b = f.t.index('\n', a) + 1
    f.t = f.t[:a] + f.t[b:]
    # 65 places: one more than needed, so each block is asked for by itself (17 steps) and not in pages
    o('                block = {}\n', '                block = table.create(65)\n')
    assert f.t.count('seam = seam or {}') == 2
    f.t = f.t.replace('seam = seam or {}', 'seam = seam or table.create(16)')
    # the lists used and dropped within a call are kept and wiped instead
    o('was = {}, wasOld = {}, wasN = 0, work =', 'was = {}, wasOld = {}, wasN = 0, t = { table.create(20), table.create(20), table.create(20), table.create(20) }, say = 0, work =')
    o('local h, hit, at = {}, {}, {}\n', 'local h, hit, at = kit.t[1], kit.t[2], kit.t[3]       -- all 18 are written below\n')
    o('local p, a, b = {}, {}, {}\n', 'local p, a, b = kit.t[1], kit.t[2], kit.t[3]\n            table.clear(p) table.clear(a) table.clear(b)\n')
    o('local skipLow = {}\n', 'local skipLow = kit.t[4]\n        table.clear(skipLow)\n')
    o('if kit.wasN > 600 then', 'if kit.wasN > 480 then')
    # a cell taken off a queue is let go: kept in its slot it holds its memory (the script's limit is 4 MB)
    for q in ('frontQ[frontHead', 'rearQ[rearHead', 'again.q[again.head'):
        a = '            local q = ' + q + ' % RING + 1]\n'
        o(a, a + '            ' + q + ' % RING + 1] = false\n')
    # grooves
    o('local pts, n = {}, 0\n', 'local pts, n = table.create(200), 0\n')
    o('        local pts = {}\n        if alongZ then', '        local pts = table.create(40)\n        if alongZ then')
    o('''        local keep = {}
        for _, line in jointLines do''', '''        local kept = 0
        for i, line in jointLines do''')
    o('                table.insert(keep, line)\n', '                kept += 1\n                if kept < i then jointLines[kept] = line end\n')
    o('        jointLines = keep\n', '        for i = #jointLines, kept + 1, -1 do jointLines[i] = nil end\n')
    o('table.create(RING, false), table.create(RING, false), {}\n', 'table.create(RING, false), table.create(RING, false), table.create(256, false)\n')
    assert f.t.count('jointQ, jointHead, jointTail = {}, 1, 0') == 2
    f.t = f.t.replace('jointQ, jointHead, jointTail = {}, 1, 0', 'jointHead, jointTail = 1, 0')
    o('        local keep = {}\n        for _, pb in probes do', '        local keep = table.create(16)\n        for _, pb in probes do')
    # the five-second lines: one a frame
    a = f.t.index('            logWait = 5\n            if paving then'); b = f.t.index('\n    end\n', a)
    f.t = f.t[:a] + '''            logWait = 5
            kit.say = if paving then 3 else 0
        elseif kit.say > 0 and not small.busy then
            kit.say -= 1
            if kit.say == 2 then
                log(string.format("paving (host): speed %.2f m/s, %d cells laid, %.1f m3, %d dug, queues %d / %d / %d, concrete %s, gain %.2f, %d skipped, %d grooves",
                    speed, cellsLaid, laidM3, cellsDug, frontTail - frontHead + 1, rearTail - rearHead + 1, jointTail - jointHead + 1,
                    tostring(concreteId), gain, skipped, jointsCut))
            elseif kit.say == 1 then
                if again.n > 0 then log(string.format("poured again (host): %d cells, %d took, %d never took, %d waiting", again.n, again.took, again.lost, again.tail - again.head + 1)) end
            elseif mode == 1 then
                log(string.format("on grade (host): cross slope %.2f%%", kit.slope))
            elseif mode == 2 then
                log(string.format("widening (host): old slab %s, joint %.2f m off the middle, its slope %.2f%%, %d looks",
                    if kit.side > 0 then "left" elseif kit.side < 0 then "right" else "not found", kit.joint, kit.m * 100, #kit.looks))
            end
        end''' + f.t[b:]
    f.save()

if __name__ == '__main__':
    for d in sys.argv[1:]: render(d)
