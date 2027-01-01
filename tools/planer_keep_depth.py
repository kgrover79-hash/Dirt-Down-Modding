"""The cold planer keeps its cut when the driver gets out and back in:  python tools/planer_keep_depth.py <bigdig_planer_step.luau>   (in place, once)

Run it on the finished fuel pack, after merge_pack.py (Oreo's field care touches the same lines), and on the plain planer.

With the seat empty or the engine off the controls all read 0, so the cut switch read off and the drum came up; and when another player's game took the machine
over, its script began afresh at the default depth. Now the drum stays where it stands, with the legs, while the seat is empty and until
the cut goes on again (N), at the same depth. The machine has no state slot left for a depth, so a fresh script reads it off the drum, whose
place is saved and sent. Driving off, or transport mode, brings the drum up.
"""
import re, sys
p = sys.argv[1]
t = open(p, encoding="utf-8", newline="").read()
S = r"[ \t]*"


def put(pattern, new, before=False):
    global t
    found = list(re.finditer(pattern, t, re.M))
    assert len(found) == 1, (pattern, len(found))
    m = found[0]
    t = t[:m.start()] + new + m[0] + t[m.end():] if before else t[:m.end()] + new + t[m.start() + len(m[0]):]


assert "level.parked" not in t
# decided before the grade code drops what it held
put(r"^" + S + r"grade\.follow\(dt," + S + r"on and not transport\)", """    -- the seat left with the drum down: it stays there (tools/planer_keep_depth.py)
    local seated = machine.occupied()
    level.off = if on then 0 else (level.off or 1) + dt
    if on or transport or seated and math.abs(machine.forward_speed()) > 0.3 then
        level.parked = false
    elseif not level.parked and lift < (if level.target == nil then -0.02 else -0.005) and (level.seen == nil or not (seated and machine.running()) and not level.raising) then
        level.parked, level.told = true, false
        if level.target == nil or grade.err ~= nil then level.target = -lift end
        level.keep = level.target
        log(string.format("drum left down: %.3f m, goes on at %.3f m", -lift, level.target))
    end
    level.seen = true
    if on then level.raising = false elseif seated and machine.running() and level.off >= 0.3 and not level.parked then level.raising = true end   -- up by hand
    if level.parked and seated and not level.told and machine.running() then
        level.told = true
        machine.toast(string.format("Drum still at %.2f m: N cuts on, drive off lifts it", -lift))
    end
""", before=True)
# the depth setting is a local of the feed: hand it in and out through level
put(r"^" + S + r"local adj" + S + "=" + S + r"machine\.lever\(\"drum_height\"\)", """    if level.keep ~= nil then cutDepth = math.clamp(level.keep, 0, DEPTH_MAX) level.keep = nil end
""", before=True)
put(r"^" + S + r"if not cutMode then\r?\n" + S + r"feedState" + S + "=" + S + r'"up"', """    level.target = cutDepth
    if level.parked then
        feedState = "left down"
        drumRam:ask(0)
        return
    end
""", before=True)
put(r"^" + S + r"elseif not cutMode then\r?\n" + S + r"level\.pitch,", """    elseif level.parked then
        level.state = "left as it stood"
""", before=True)
put(r'"Cut off, drum up \(N cuts\)"', 'if level.parked then "Drum left down in the cut (N cuts on)" else ', before=True)
open(p, "w", encoding="utf-8", newline="").write(t)
print(p, "keeps its depth")
