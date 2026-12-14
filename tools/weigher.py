r"""A bucket weigher for the Big Dig step scripts, as a loader's payload scale weighs: the boom ram's
push (machine.joint_load x its relief) less what the empty arm needs at the pose it stands in (each
arm body's mass at its centre of mass, about the boom pin), over the bucket's reach, is the load.
The bucket's load in the game is loose dirt resting on its boxes, so it weighs on the arm like this
but has no figure of its own a script could read.

The reading is shown to the driver with machine.toast (one line, step script only) once it settles:
the bucket clear of the ground (machine.cut_force small), the boom near still and its ram not at
relief. A new figure shows when it moves by 0.25 t or more, at most one every 1.5 s. Toasts are also
written to the game log.

    import weigher; step = weigher.inject(step, item_toml_dict)
"""
import re

LUAU = r'''
-- Bucket weigher (tools/weigher.py): the boom ram's push less the empty arm's need at this pose, over
-- the bucket's reach, as a loader's payload scale weighs. Shown as a toast once it settles.
local WEIGH_JOINT, WEIGH_RELIEF = "@JOINT@", @RELIEF@
local WEIGH_PIN, WEIGH_ARM, WEIGH_BUCKET = "@PIN@", { @ARM@ }, "@BUCKET@"
local WEIGH_G = 9.81
local w_pin: any, w_arm: any, w_bk: any = nil, nil, nil
local w_kg, w_still, w_shown, w_since = 0.0, 0.0, -1000.0, 10.0
local function weigh(dt: number)
    if w_pin == nil then
        local ok = pcall(function()
            w_pin = machine.body(WEIGH_PIN)
            w_bk = machine.body(WEIGH_BUCKET)
            w_arm = {}
            for _, n in WEIGH_ARM do table.insert(w_arm, machine.body(n)) end
        end)
        if not ok then print("Big Dig weigher: a body is missing") w_pin = false end
    end
    if not w_pin then return end
    w_since += dt
    local pin = w_pin:position()
    local axis = w_pin:right()
    local down = vector.create(0, -1, 0)
    local function moment(p: vector): number return vector.dot(axis, vector.cross(p - pin, down)) end
    local reach = moment(w_bk:com())
    local side = if reach < 0 then -1 else 1
    reach *= side
    local empty = 0
    for _, b in w_arm do empty += b:mass() * WEIGH_G * moment(b:com()) * side end
    local share = machine.joint_load(WEIGH_JOINT)
    local still = math.abs(machine.joint_speed(WEIGH_JOINT)) < 12
    local clear = machine.cut_force() < 3000
    if not (machine.running() and still and clear and share > 0.005 and share < 0.97 and reach > 0.5) then
        w_still = 0
        return
    end
    local kg = (share * WEIGH_RELIEF - empty) / (WEIGH_G * reach)
    w_kg += (kg - w_kg) * (1 - math.exp(-dt / 0.4))
    w_still += dt
    if w_still > 0.8 and w_since > 1.5 and math.abs(w_kg - w_shown) >= 250 then
        local t = math.max(0, w_kg / 1000)
        machine.toast(if t < 0.3 then "Bucket empty" else string.format("Bucket load %.1f t", t))
        w_shown = if t < 0.3 then 0 else w_kg
        w_since = 0
    end
end
'''


def inject(step, item):
    """`step`: the step script's text; `item`: the item file as a dict. Adds the weigher and calls it at
    the top of step(dt)."""
    rams = {r["name"]: r for r in item["ram"]}
    boom = rams["boom_ram"]
    relief = boom.get("relief") or boom["force"] * boom["lever"]
    joints = {j["name"]: j for j in item["joint"]}
    pin = joints[boom["joint"]]["child"]
    names = {b["name"] for b in item["body"]}
    # everything the boom carries: the boom and the bodies hung below it
    children = {}
    for j in item["joint"]:
        children.setdefault(j["parent"], []).append(j["child"])
    arm, todo = [], [pin]
    while todo:
        b = todo.pop()
        arm.append(b)
        todo += children.get(b, [])
    bucket = [b for b in arm if "bucket" in b]
    assert len(bucket) == 1 and all(a in names for a in arm), (arm, bucket)
    code = LUAU
    for k, v in (("@JOINT@", boom["joint"]), ("@RELIEF@", "%.1f" % relief), ("@PIN@", pin),
                 ("@ARM@", ", ".join('"%s"' % a for a in arm)), ("@BUCKET@", bucket[0])):
        code = code.replace(k, v)
    m = re.search(r"(?m)^function step\(dt(: number)?\)\n", step)
    assert m and step.count("function step(") == 1, "step(dt) not found once"
    return step[:m.start()] + code.lstrip("\n") + "\n" + step[m.start():m.end()] + "    weigh(dt)\n" + step[m.end():]
