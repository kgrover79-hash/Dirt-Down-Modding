--!strict
-- Breaker (tools/breaker.py): while it is switched on the chisel is drawn back smoothly and thrown out, 5 times a second.
local BLOW = 1 / 5      -- s a blow
local BACK = 0.6        -- the share of it spent drawing back
local STROKE = 0.11     -- m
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
    beat = beat % 1000 + 1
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
            print(string.format("bigdig395_breaker: %d blows, chisel back %.3f m, on %s, %.0f kN", blows, -least, hit, press / 1000))
            since, blows, least, press, hit = 0, 0, 0, 0, "nothing"
        end
    else
        clock = 0
    end
    ram:ask(math.clamp((want - at) / dt / ram:rate(), -1, 1), 1)
end
