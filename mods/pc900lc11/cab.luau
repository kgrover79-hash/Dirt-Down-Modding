-- PC900LC-11 cab. The grade tablet and its two end indicators are drawn by
-- the game's screen and light_bar components, even with no loader plug-in.
local left = machine.part("cab_joy_l")
local right = machine.part("cab_joy_r")
local footL = machine.part("cab_pedal_l")
local footR = machine.part("cab_pedal_r")
local needle = machine.part("cab_needle_rev")
local lamps = {}
for i = 0, 19 do
    lamps[i] = machine.part("cab_led" .. i)
end

local history = {}
local function follow(key, value, dt, fresh, response)
    local prev = history[key]
    if fresh or prev == nil then prev = value end
    local x = prev + (value - prev) * (1 - math.exp(-dt * response))
    history[key] = x
    return x
end

function cab(dt, fresh)
    if dt <= 0 and not fresh then return end
    dt = math.max(dt, 0)
    local hands = machine.hands()
    local a, b = machine.track_speed()
    local function command(key, fallback)
        local raw = (hands and hands:lever(key)) or fallback or 0
        local magnitude = math.clamp((math.abs(raw) - 0.065) / 0.935, 0, 1)
        return follow(key, math.sign(raw) * magnitude, dt, fresh, 17)
    end
    left:turn(17 * command("reach"), 0, -17 * command("slew"))
    right:turn(-17 * command("lift"), 0, -17 * command("tilt"))
    footL:turn(14 * command("track_l", (a or 0) / 3), 0, 0)
    footR:turn(14 * command("track_r", (b or 0) / 3), 0, 0)

    local rpm = machine.rpm()
    local powered = rpm > 300
    -- Signed belt speeds cancel during a pivot. The track display indicates
    -- longitudinal belt speed and can differ from ground speed during slip.
    local kph = math.abs((a or 0) + (b or 0)) * 1.8
    local rev = follow("rev", rpm, dt, fresh or not powered, 9)
    local speed = follow("speed", kph, dt, fresh or not powered, 11)
    needle:turn(270 * math.clamp(rev / 2100, 0, 1))
    local rpmBars = math.floor(0.5 + math.clamp(rev / 200, 0, 10))
    local travelBars = math.floor(0.5 + math.clamp(speed / 1.1, 0, 10))
    for i = 0, 19 do
        local level = if i < 10 then rpmBars else travelBars
        lamps[i]:turn(if powered and i % 10 < level then 0 else 180, 0, 0)
    end
end
