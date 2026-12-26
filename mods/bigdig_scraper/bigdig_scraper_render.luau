-- Big Dig scraper render script (tools/build_scraper.py, v24).
-- Turns each steering ram's barrel about its pin on the tractor and its rod about its pin on the gooseneck, so the two
-- keep pointing at each other and the rod slides in its barrel as the hitch steers. The steer is read from the two
-- bodies' facings, so it needs no sign convention. The pins stand round the hitch's upright axis at x = z = 0.
local tractor = machine.body("tractor")
local goose = machine.body("gooseneck")
local bowl = machine.body("bowl")
local UP = vector.create(0, 1, 0)
local LEFT = vector.create(1, 0, 0)
local AX, AZ, BX, BZ = 1.070, 0.900, 0.289, -0.345
local TY, TZ, LAY, LAZ, LBY, LBZ = 1.000, -4.450, 2.900, -2.600, 1.500, -3.070
local rams = {}
local FORWARD = vector.create(0, 0, 1)
local fans = { machine.part("fan_front"), machine.part("fan_rear") }
local fanAngle, fanRate = 0, 0
local lifts = { { barrel = machine.part("lift_barrel_l"), rod = machine.part("lift_rod_l") },
	{ barrel = machine.part("lift_barrel_r"), rod = machine.part("lift_rod_r") } }
for _, side in ipairs({ { "l", 1 }, { "r", -1 } }) do
	table.insert(rams, { barrel = machine.part("steer_barrel_" .. side[1]), rod = machine.part("steer_rod_" .. side[1]), sx = side[2] })
end

local function heading(x, z)
	return math.atan2(x, z)
end

function render(dt)
	-- v31: the two cooling fans, spun up while the engines run and coasting down after
	local fanWant = if machine.running() then 900 + machine.rpm() * 0.5 else 0
	fanRate += math.clamp(fanWant - fanRate, -300 * dt, 600 * dt)
	if fanRate > 0 then
		fanAngle = (fanAngle + dt * fanRate) % 360
		for _, f in fans do f:spin(fanAngle, FORWARD) end
	end
	local fg = goose:forward()
	local gx = -vector.dot(fg, tractor:right())          -- the gooseneck's forward in the tractor's frame (+x its left)
	local gz = vector.dot(fg, tractor:forward())
	local phi = math.atan2(gx, gz)                       -- the gooseneck's turn about +y on the tractor
	local c, s = math.cos(phi), math.sin(phi)
	for _, r in ipairs(rams) do
		local ax, bx = r.sx * AX, r.sx * BX
		-- the rod's pin, carried round by the gooseneck, seen from the tractor
		local bxt, bzt = bx * c + BZ * s, -bx * s + BZ * c
		r.barrel:spin(math.deg(heading(bxt - ax, bzt - AZ) - heading(bx - ax, BZ - AZ)), UP)
		-- the barrel's pin seen from the gooseneck
		local axg, azg = ax * c - AZ * s, ax * s + AZ * c
		r.rod:spin(math.deg(heading(axg - bx, azg - BZ) - heading(ax - bx, AZ - BZ)), UP)
	end
	-- the lift rams: the bowl turns about +x on the gooseneck, about the trunnions (y TY, z TZ); in the (y, z) plane a
	-- turn t about +x adds t to atan2(z, y)
	local fb = bowl:forward()
	local t = math.atan2(-vector.dot(fb, goose:up()), vector.dot(fb, goose:forward()))
	local ct, st = math.cos(t), math.sin(t)
	local by, bz = LBY - TY, LBZ - TZ                    -- the rod's pin, from the trunnions, at rest
	local ay, az = LAY - TY, LAZ - TZ                    -- the barrel's pin, likewise
	local byt, bzt = by * ct - bz * st, by * st + bz * ct     -- the rod's pin as the bowl stands, seen from the gooseneck
	local ayb, azb = ay * ct + az * st, -ay * st + az * ct    -- the barrel's pin seen from the bowl
	local barrel = math.deg(math.atan2(bzt - az, byt - ay) - math.atan2(bz - az, by - ay))
	local rod = math.deg(math.atan2(azb - bz, ayb - by) - math.atan2(az - bz, ay - by))
	for _, r in ipairs(lifts) do
		r.barrel:spin(barrel, LEFT)
		r.rod:spin(rod, LEFT)
	end
end
