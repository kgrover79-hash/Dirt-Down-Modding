-- Big Dig scraper render script (tools/build_scraper.py, v24).
-- Turns each steering ram's barrel about its pin on the tractor and its rod about its pin on the gooseneck, so the two
-- keep pointing at each other and the rod slides in its barrel as the hitch steers. The steer is read from the two
-- bodies' facings, so it needs no sign convention. The pins stand round the hitch's upright axis at x = z = 0.
local tractor = machine.body("tractor")
local goose = machine.body("gooseneck")
local UP = vector.create(0, 1, 0)
local AX, AZ, BX, BZ = 0.660, 1.450, 0.620, -0.250
local rams = {}
for _, side in ipairs({ { "l", 1 }, { "r", -1 } }) do
	table.insert(rams, { barrel = machine.part("steer_barrel_" .. side[1]), rod = machine.part("steer_rod_" .. side[1]), sx = side[2] })
end

local function heading(x, z)
	return math.atan2(x, z)
end

function render(dt)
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
end
