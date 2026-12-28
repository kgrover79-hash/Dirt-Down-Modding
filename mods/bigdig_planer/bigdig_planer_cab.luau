-- Big Dig Cold Planer: the dashboard (cab script, only on the game whose eye is in this cab).
--   Four dials, left to right: travel speed (0 to 90 m/min), depth of cut (0 to 35 cm), conveyor belt speed (0 to
--   10 m/s), engine revs (0 to 2200 rpm); each needle sweeps from lower left (nothing) round to lower right (full).
--   Four indicators under them, lit or dark: milling (green), grade lock (blue), transport mode (amber), conveyor full
--   or running ahead of it (red).
local SWEEP = 120
local NEEDLES = { machine.part("dash_needle_1"), machine.part("dash_needle_2"), machine.part("dash_needle_3"), machine.part("dash_needle_4") }
local LIGHTS = { machine.part("dash_ind_1"), machine.part("dash_ind_2"), machine.part("dash_ind_3"), machine.part("dash_ind_4") }
local shown = { 0, 0, 0, 0 }

local function frac(x: number, full: number): number
    return math.clamp(x / full, 0, 1)
end

local gradeOn, dashBelt = machine.value("grade_on"), machine.value("dash_belt")
function cab(dt, fresh)
    local values = {
        frac(math.abs(machine.forward_speed()) * 60, 90),
        frac(-machine.joint("drum_lift"), 0.35),
        frac(dashBelt:get() % 20, 10),
        frac(machine.rpm(), 2200),
    }
    for i, p in NEEDLES do
        if fresh then
            shown[i] = values[i]
        else
            shown[i] += (values[i] - shown[i]) * math.min(1, dt * 6)
        end
        p:turn(SWEEP - 2 * SWEEP * shown[i])
    end
    local hands = machine.hands()
    local function lever(name: string): boolean
        if hands == nil then return false end
        local ok, v = pcall(hands.lever, hands, name)
        return ok and v >= 0.5
    end
    local lit = {
        machine.running() and dashBelt:get() > 35,
        gradeOn:get() > 0.5,                -- v61: the grade hold's, or G's
        lever("transport_mode"),
        dashBelt:get() % 40 > 15,
    }
    for i, p in LIGHTS do
        p:turn(if lit[i] then 180 else 0)
    end
end
