"""A copy of the cold planer that sells what its conveyor pours:  python tools/planer_sell.py <folder>   (in place, once)

Adds the item "... - Sell" beside the cold planer, with a step script of its own; the planer itself is left alone and the
model, rig and sounds are shared. Run it last: after merge_pack.py, planer_keep_depth.py and planer_hammer_line.py.

What pours off the head is taken in an unseen box right under it (crusher_rocks.grains) and paid at the game's price
(world.add_money). What the script itself cut (held) is paid without being poured. Money moves on the host's game only.
"""
import os, re, sys, tomllib
d = sys.argv[1]
rd = lambda n: open(os.path.join(d, n), encoding="utf-8", newline="").read()


def wr(n, t):
    open(os.path.join(d, n), "w", encoding="utf-8", newline="").write(t)


def one(pattern, new, t):
    t, n = re.subn(pattern, lambda m: new, t, flags=re.M)
    assert n == 1, (pattern, n)
    return t


assert not os.path.exists(os.path.join(d, "bigdig_cold_planer_sell.toml"))
SELL = '''-- the sell point under the conveyor's head (tools/planer_sell.py)
local seller = { total = 0 }
do
    local PRICE: { [string]: number } = {
        sand = 30, gravel = 40, clay = 10, asphalt = 10, rock = 50, roadmix = 40, concrete = 10, duff = 10,
        topsoil = 10, moraine = 10, dirt = 10, quartz = 550, quartz_gravel = 550, rusty_ore = 200, blue_ore_2 = 600,
        rusty_ore_2 = 200, space_gravel = 550, blue_ore = 200, blue_ore_3 = 200, ice = 0, snow = 0,
    }
    local HX, Y0, Y1, Z0, Z1 = 1.2, -2.6, -0.30, -0.8, 1.8      -- the box, from the head pulley: half width, down, along
    local TAKE, CALLS = 200, 3              -- grains a tick at most; a call hands back one material
    local sid: number? = nil
    local sidWait, ran, pay, unpaid, told, run, runCash, quiet, payWait, runFor = 0, 0, 0, 0, false, 0, 0, 0, 0, 0
    local function add(name: string, m3: number)
        pay += m3 * (PRICE[name] or 10) * tune.sell_price
        unpaid += m3
    end
    function seller.step(dt: number, host: boolean, pouring: boolean)
        ran = if pouring then 5 else math.max(0, ran - dt)
        local able = host and world ~= nil and world.add_money ~= nil
        if not able then
            if pouring then warnOnce("sellhost", "Selling works only on the host's game: it pours out") end
            return
        end
        if held > 0 then                    -- cut by the script: nothing to pour, paid as it is
            for n, m in lots do add(n, m) end
            pouredM3 += held
            held, lots = 0, {}
        end
        if crusher_rocks == nil or crusher_rocks.grains == nil then
            if pouring then warnOnce("sellmod", "Selling needs the crusher_rocks mod: it pours out") end
        elseif sid == nil then
            sidWait -= dt
            if sidWait <= 0 then
                sidWait = 1
                local p = hull:position()
                local okn, n = pcall(crusher_rocks.name, p.x, p.y, p.z, 0)
                local ok, s = pcall(crusher_rocks.open, "bigdig_sell_planer_" .. tostring(if okn and n then n else 0))
                if ok and s then
                    sid = s
                    note("sell point: crusher_rocks slot", s)
                end
            end
        elseif ran > 0 then
            local x, y, z = conveyorPoint(CONV_L, 0)
            local bx, _, bz = conveyorPoint(CONV_L - 1, 0)
            local fx, fz = x - bx, z - bz
            local l = math.sqrt(fx * fx + fz * fz)
            if l > 0.05 then
                fx, fz = fx / l, fz / l
                for _ = 1, CALLS do
                    local ok, name, _, m3 = pcall(crusher_rocks.grains, sid, x, y - datum, z, 0, 1, 0, fx, 0, fz,
                        -HX, Y0, Z0, HX, Y1, Z1, Y1, -HX, Z0, HX, Z1, Y1, TAKE)
                    if not ok then warnOnce("sellcall", "Sell point: " .. string.sub(tostring(name), 1, 45)) break end
                    if not name or (m3 or 0) <= 0 then break end
                    pouredM3 += m3
                    add(name, m3)
                end
            end
        end
        payWait -= dt
        if unpaid > 0 then quiet = 0 else quiet += dt end
        if unpaid > 0 and payWait <= 0 then
            payWait = 1
            world.add_money(pay)
            seller.total += pay
            run += unpaid
            runCash += pay
            pay, unpaid = 0, 0
        end
        runFor = if run > 0 then runFor + dt else 0
        if run >= 0.05 and (quiet > 3 or runFor > 20) then
            if machine.occupied() then
                machine.toast(string.format("Sold %.1f m3 for $%.0f, $%.0f in all", run, runCash, seller.total))
            end
            note(string.format("sold %.2f m3 for $%.0f, $%.0f in all", run, runCash, seller.total))
            run, runCash, runFor = 0, 0, 0
        end
    end
end
'''
W = r"[ \t]*"
t = rd("bigdig_planer_step.luau")
t = one(r"^" + W + r"if not hasBelt then heap\(dt\)" + W + r"end\b[^\r\n]*$", "", t)
t = one(r"^" + W + r"showWait" + W + r"-=" + W + r"dt\b", "    seller.step(dt, host, beltShare > 0)\n    showWait -= dt", t)
t = one(r'else' + W + r'"heap"', 'else string.format("SELLING, $%.0f so far", seller.total)', t)
i = [m.start() for m in re.finditer(r"^(?:local )?function step\(dt", t, re.M)][0]
t = t[:i] + SELL + t[i:]
assert len(t.encode()) < 65000, len(t.encode())
wr("bigdig_planer_sell_step.luau", t)

t = rd("bigdig_cold_planer.toml")
name = tomllib.loads(t)["name"]
new = name.replace("Cold Planer", "Cold Planer - Sell")
assert new != name
t = one(r'^name = "' + re.escape(name) + r'"', 'name = "%s"' % new, t)
t = one(r'^step = "bigdig_planer_step\.luau"', 'step = "bigdig_planer_sell_step.luau"', t)
t = one(r"^\[tune\][^\n]*\n", "[tune]\nsell_price = { value = 1, min = 0, max = 10 }        # times the game's own price for what it sells\n", t)
tomllib.loads(t)
wr("bigdig_cold_planer_sell.toml", t)

t = rd("mod.toml")
iid = [x["id"] for x in tomllib.loads(t)["item"] if x["file"] == "bigdig_cold_planer.toml"][0]
sid = iid.replace("cold_planer", "cold_planer_sell")
assert len(sid) <= 32
t = re.sub(r'(file = "bigdig_cold_planer\.toml"\r?\n)', lambda m: m[1] + '\n[[item]]\nid = "%s"\nfile = "bigdig_cold_planer_sell.toml"\n' % sid, t)
assert len(tomllib.loads(t)["item"]) <= 32
wr("mod.toml", t)
for e in ("jpg", "png"):            # the order picture, named after the item
    p = os.path.join(d, iid + "." + e)
    if os.path.exists(p):
        open(os.path.join(d, sid + "." + e), "wb").write(open(p, "rb").read())
print(d, new, sid)
