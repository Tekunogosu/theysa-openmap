"""Herbs, ore veins and fishing pools where you've gathered them (Map/Gathering.lua), with the real Core.lua, in
Lua 5.1: python -P tools/offline-test/gathering.py

The game's side is its events in the order they come: the cast, the tooltips, the loot. Whether the game's own
tooltips and loot look like these has to be seen in game.
"""
import math
from pathlib import Path
import unittest

from lupa.lua51 import LuaRuntime

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1] / "OpenMap"

GAME = r"""
NOW, CLOCK, FACING, PLACE, INSTANCE, ALT = 1000, 50000, 0, { 100, 200, 0, 1 }, false, false
GetTime = function() return NOW end
time = function() return CLOCK end
function Wait(s) NOW, CLOCK = NOW + s, CLOCK + s end
GetLocale = function() return LOCALE or "enUS" end
IsInInstance = function() return INSTANCE end
UnitPosition = function() return unpack(PLACE) end
GetPlayerFacing = function() return FACING end
IsAltKeyDown = function() return ALT end
local SPELL = { [2366] = "Herb Gathering", [99366] = "Herb Gathering", [2575] = "Mining", [7620] = "Fishing", [6478] = "Opening", [133] = "Fireball" }
C_Spell = { GetSpellName = function(id) return SPELL[id] end }
-- the loot window: { guid, { { icon, class, subclass }, ... } }
GetNumLootItems = function() return LOOT and #LOOT[2] or 0 end
GetLootSourceInfo = function() return LOOT[1], 1 end
GetLootSlotLink = function(slot) return LOOT[2][slot] end
C_Item = { GetItemInfoInstant = function(i) return 1, "", "", "", i[1], i[2], i[3] end }
Enum = { TooltipDataType = { Item = 0, Object = 4 }, UIMapType = { World = 1, Continent = 2, Zone = 3, Dungeon = 4, Micro = 5 } }
-- zones 10 and 20 (x under and over 1000 yards), a cave (11) in 10, and a city (12) in it
ZONE = 10
C_Map = {
	GetBestMapForUnit = function() return ZONE end,
	GetMapInfo = function(id) return { mapID = id, mapType = id == 11 and 5 or 3, parentMapID = id == 11 and 10 or 1 } end,
}
-- the skills the character has: line -> rank
SKILLS = {}
C_SkillInfo = { GetSkillLineInfoByID = function(id) return SKILLS[id] and { name = "Skill", rank = SKILLS[id] } end }
WorldMapFrame:Show()
posts = {}
TooltipDataProcessor = { AddTooltipPostCall = function(kind, fn) posts[kind] = fn end }
GameTooltip = CreateFrame("Frame")
GameTooltip:Hide()
function Over(kind, name)                     -- the mouse over something: its tooltip
	Off()
	GameTooltip:Show()
	if posts[kind] then posts[kind](GameTooltip, { lines = { { leftText = name } } }) end
end
function Off() GameTooltip:GetScript("OnTooltipCleared")(GameTooltip) GameTooltip:Hide() end

-- the map, as far as Gathering.lua touches it
sets, BUILT, SHOWING = {}, true, true
S = { IsBuilt = function() return BUILT end }
function S.GetPinSet(key) return sets[key] end
function S.PinSet(key) sets[key] = { pins = {} } return sets[key] end
function S.SetPinSetOn(set, on)
	set.on = on
	if on and SHOWING and set.build then local build = set.build set.build = nil build(set) end
end
function S.FromYards(cont, x, y) if cont < 2 then return x / 1000, y / 1000 end end
function S.ChainAt(u) return { 0, 1, u < 1 and 10 or 20 } end
function S.ClearPinSet(set) for i = #set.pins, 1, -1 do set.pins[i] = nil end end
function S.AddPin(set, u, v, look, data)
	local pin = CreateFrame("Frame")
	pin.u, pin.v, pin.look, pin.data = u, v, look, data
	set.pins[#set.pins + 1] = pin
	return pin
end
function S.RemovePin(set, pin) for i, p in ipairs(set.pins) do if p == pin then table.remove(set.pins, i) end end end
"""

START = r"""
ns.MapStitch = S
said = {}
function ns:Print(fmt, ...) said[#said + 1] = fmt:format(...) end
"""

USE = r"""
mod = ns:GetModule("worldmap")
OpenMapDB = SAVED
ns:InitDB()
mod:SetupGathering()
mod:RefreshGathering()
BOBBER, NODE = "GameObject-0-1-1-1-35591-00AA", "GameObject-0-1-1-1-%d-00AA"
function Cast(id, target) FireEvent("UNIT_SPELLCAST_SENT", "player", target, "Cast-1", id) end
function Loot(guid, ...) LOOT = { guid, { ... } } FireEvent("LOOT_READY", true) FireEvent("LOOT_OPENED", true) end
function Gather(id, target, object, ...) Cast(id, target) Wait(2) Loot(NODE:format(object), ...) end
function Fish() Cast(7620) Wait(12) Loot(BOBBER, { 55, 7, 8 }) end
function Spots(cont) return mod.db.gathered[cont or 1] or {} end
function Pins(kind) return sets["gather_" .. kind].pins end
HERB, GEM, ORE = { 11, 7, 9 }, { 22, 3, 1 }, { 33, 7, 7 }
"""


class GatheringTests(unittest.TestCase):
    def setUp(self):
        self.start()

    def start(self, before=""):
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        run = self.lua.execute
        run((HERE / "stub.lua").read_text(encoding="utf-8"))
        run(GAME)
        run(before)
        run("ns = { Client = 'Forever', MapCityZones = { [12] = 10 } }")
        load = self.lua.eval("function(src, name) assert(loadstring(src, name))('OpenMap', ns) end")
        load((ROOT / "Core.lua").read_text(encoding="utf-8"), "Core.lua")
        run(START + "ns:NewModule('worldmap', {})")
        load((ROOT / "Map" / "Gathering.lua").read_text(encoding="utf-8"), "Gathering.lua")
        run(USE)

    def run_lua(self, code):
        self.lua.execute(code)

    def get(self, expr):
        return self.lua.eval(expr)

    def test_a_herb_is_marked_where_you_stand(self):
        self.run_lua("Gather(2366, 'Peacebloom', 1618, HERB)")
        self.assertEqual(self.get("#Spots()"), 1)
        self.assertEqual(self.get("Spots()[1].name"), "Peacebloom")
        self.assertEqual((self.get("Spots()[1].x"), self.get("Spots()[1].y")), (100, 200))
        self.assertEqual(self.get("Pins('herb')[1].look.texture"), 11)
        self.assertEqual(self.get("#Pins('ore')"), 0)

    def test_a_rank_not_listed_is_known_by_its_name(self):
        self.run_lua("Gather(99366, 'Peacebloom', 1618, HERB)")
        self.assertEqual(self.get("Spots()[1].kind"), "herb")

    def test_a_vein_has_its_ores_icon_not_its_gems(self):
        self.run_lua("Gather(2575, 'Copper Vein', 1731, GEM, ORE)")
        self.assertEqual(self.get("Spots()[1].kind"), "ore")
        self.assertEqual(self.get("Spots()[1].icon"), 33)

    def test_the_same_node_again_is_one_spot(self):
        self.run_lua("Gather(2575, 'Copper Vein', 1731, ORE) PLACE[1] = 106 Gather(2575, 'Copper Vein', 1731, ORE)")
        self.assertEqual(self.get("#Spots()"), 1)
        self.assertEqual(self.get("#Pins('ore')"), 1)
        self.assertEqual(self.get("Spots()[1].x"), 103)
        self.assertEqual(self.get("Spots()[1].count"), 1)          # (the vein's next hit)
        self.run_lua("Wait(600) Gather(2575, 'Copper Vein', 1731, ORE)")
        self.assertEqual(self.get("Spots()[1].count"), 2)          # (back later)

    def test_another_herb_or_one_further_off_is_its_own_spot(self):
        self.run_lua("Gather(2366, 'Peacebloom', 1618, HERB) Gather(2366, 'Silverleaf', 1617, HERB)")
        self.run_lua("PLACE[2] = 230 Gather(2366, 'Peacebloom', 1618, HERB)")
        self.assertEqual(self.get("#Spots()"), 3)

    def test_loot_that_is_no_node(self):
        self.run_lua("Loot(NODE:format(2843), HERB)")                                  # (no cast)
        self.run_lua("Cast(2366, 'Peacebloom') Wait(11) Loot(NODE:format(1618), HERB)")  # (long after one)
        self.run_lua("Cast(2366, 'Peacebloom') Cast(6478, 'Chest') Loot(NODE:format(2843), HERB)")  # (a chest after one)
        self.run_lua("Cast(2366, 'Peacebloom') Loot('Creature-0-1-1-1-299-00AA', HERB)")  # (a corpse)
        self.run_lua("INSTANCE = true Gather(2366, 'Gromsblood', 142145, HERB)")        # (a dungeon's)
        self.assertEqual(self.get("#Spots()"), 0)

    def test_open_water_is_not_marked(self):
        self.run_lua("Fish()")
        self.run_lua("Over(4, 'Mailbox') Fish()")
        self.run_lua("Over(4, 'Sagefish School') Off() Wait(31) Fish()")               # (seen too long before)
        self.assertEqual(self.get("#Spots()"), 0)

    def test_an_items_tooltip_is_no_pool(self):
        for name in ("Oily Blackmouth", "Minor Mana Oil", "Minor Wizard Oil", "Sagefish School"):
            self.run_lua("Over(0, '%s') Fish()" % name)
        self.run_lua("Over(4, 'Oily Blackmouth') Fish()")
        self.assertEqual(self.get("#Spots()"), 0)

    def test_a_pool_is_marked_ahead_of_you(self):
        for facing, dx, dy in ((0, 17, 0), (math.pi / 2, 0, 17), (math.pi, -17, 0)):   # (north, west, south)
            self.start("FACING = %r" % facing)
            self.run_lua("Over(4, 'Sagefish School') Off() Wait(5) Fish()")
            self.assertEqual(self.get("Spots()[1].name"), "Sagefish School")
            self.assertAlmostEqual(self.get("Spots()[1].x"), 100 + dx)
            self.assertAlmostEqual(self.get("Spots()[1].y"), 200 + dy)
            self.assertEqual(self.get("#said"), 1)

    def test_a_pool_moused_over_while_fishing(self):
        self.run_lua("Cast(7620) Wait(3) Over(4, 'Floating Wreckage') Off() Wait(5) Loot(BOBBER, { 55, 7, 8 })")
        self.assertEqual(self.get("Spots()[1].name"), "Floating Wreckage")

    def test_the_mouse_left_on_the_pool(self):
        self.run_lua("Over(4, 'Sagefish School') Wait(120) Fish()")
        self.assertEqual(self.get("#Spots()"), 1)

    def test_pools_that_take_turns_are_one_spot(self):
        self.run_lua("Over(4, 'Oily Blackmouth School') Fish() Wait(900) Over(4, 'Firefin Snapper School') Fish()")
        self.assertEqual(self.get("#Spots()"), 1)
        self.assertEqual(self.get("Spots()[1].count"), 2)
        self.assertTrue(self.get("Spots()[1].pools['Oily Blackmouth School'] and Spots()[1].pools['Firefin Snapper School']"))
        self.assertEqual(self.get("#said"), 1)

    def test_pools_in_another_language(self):
        self.start("LOCALE = 'deDE'")
        self.run_lua("Over(4, 'Weisenfischschwarm') Fish()")
        self.assertEqual(self.get("Spots()[1].name"), "Weisenfischschwarm")

    def test_secret_values_are_left_alone(self):
        self.run_lua("""
            ENABLE_SECRETS()
            FireEvent("UNIT_SPELLCAST_SENT", "player", Secret("Peacebloom"), "Cast-1", Secret(2366))
            Loot(NODE:format(1618), HERB)
            posts[4](GameTooltip, Secret("x"))
            posts[4](GameTooltip, { lines = { { leftText = Secret("Sagefish School") } } })
            Fish()
        """)
        self.assertEqual(self.get("#Spots()"), 0)
        self.run_lua("FACING = Secret(1) Over(4, 'Sagefish School') Fish()")           # (no facing: where you stand)
        self.assertEqual(self.get("Spots()[1].x"), 100)
        self.assertEqual(self.get("#ERRORS"), 0)

    def test_alt_click_deletes(self):
        self.run_lua("Gather(2366, 'Peacebloom', 1618, HERB) Gather(2366, 'Silverleaf', 1617, HERB)")
        self.run_lua("local p = Pins('herb')[1] p:OnClick()")
        self.assertEqual(self.get("#Spots()"), 2)
        self.run_lua("ALT = true local p = Pins('herb')[1] p:OnClick()")
        self.assertEqual(self.get("#Spots()"), 1)
        self.assertEqual(self.get("#Pins('herb')"), 1)
        self.assertEqual(self.get("Spots()[1].name"), "Silverleaf")

    def test_saved_spots_are_drawn_once_their_kind_shows(self):
        self.start("""SHOWING = false SAVED = { worldmap = { gathered = { [0] = {
            { kind = "ore", id = 1731, name = "Copper Vein", x = 5, y = 6, n = 1, count = 1, last = 1 } },
            [530] = { { kind = "ore", id = 1731, name = "Copper Vein", x = 5, y = 6, n = 1, count = 1, last = 1 } } } } }""")
        self.run_lua("Gather(2575, 'Tin Vein', 1732, ORE)")
        self.assertEqual(self.get("#Pins('ore')"), 0)
        self.run_lua("SHOWING = true mod:RefreshGathering() mod:RefreshGathering()")
        self.assertEqual(self.get("#Pins('ore')"), 2)                # (the saved one and the new one; not the other world's)

    def test_gathered_before_the_map_is_built(self):
        self.start("BUILT = false")
        self.run_lua("Gather(2366, 'Peacebloom', 1618, HERB) BUILT = true mod:RefreshGathering()")
        self.assertEqual(self.get("#Pins('herb')"), 1)

    def test_the_tooltip(self):
        self.run_lua("""
            Over(4, 'Oily Blackmouth School') Fish() Over(4, 'Firefin Snapper School') Fish()
            lines = {}
            GameTooltip.AddLine = function(_, text) lines[#lines + 1] = text end
            local p = Pins('fish')[1] p:GetScript("OnEnter")(p)
        """)
        self.assertEqual(self.get("table.concat(lines, '|')"),
                         "Firefin Snapper School|Oily Blackmouth School|Times gathered here: 1|Alt-click: delete it")

    TWO_ZONES = """SAVED = { worldmap = { gathered = { [0] = {
        { kind = "herb", id = 1618, name = "Peacebloom", x = 5, y = 6, n = 1, count = 1, last = 1 },
        { kind = "herb", id = 1618, name = "Peacebloom", x = 1500, y = 6, n = 1, count = 1, last = 1 },
        { kind = "ore", id = 1731, name = "Copper Vein", x = 1600, y = 6, n = 1, count = 1, last = 1 } } } } }"""

    def pins(self):
        return tuple(self.get(f"#Pins('{k}')") for k in ("herb", "ore", "fish"))

    def test_one_switch_for_them_all(self):
        self.run_lua("Gather(2366, 'Peacebloom', 1618, HERB) mod.db.gatheringOn = false mod:RefreshGathering()")
        self.assertFalse(self.get("sets.gather_herb.on or sets.gather_ore.on or sets.gather_fish.on"))
        self.run_lua("mod.db.gathering.ore = false mod.db.gatheringOn = true mod:RefreshGathering()")
        self.assertTrue(self.get("sets.gather_herb.on and not sets.gather_ore.on and sets.gather_fish.on"))
        self.assertEqual(self.pins(), (1, 0, 0))

    def test_only_the_zone_you_are_in(self):
        self.start(self.TWO_ZONES)
        self.assertEqual(self.pins(), (1, 0, 0))
        self.run_lua("ZONE = 20 FireEvent('ZONE_CHANGED_NEW_AREA')")
        self.assertEqual(self.pins(), (1, 1, 0))
        self.assertEqual(self.get("Pins('herb')[1].data.x"), 1500)
        self.run_lua("mod.db.gatheringHere = false mod:RefreshGathering()")
        self.assertEqual(self.pins(), (2, 1, 0))
        self.run_lua("mod.db.gatheringHere = true mod:RefreshGathering()")
        self.assertEqual(self.pins(), (1, 1, 0))

    def test_a_cave_and_a_city_are_their_zone(self):
        for zone in (11, 12):
            self.start(self.TWO_ZONES + f" ZONE = {zone}")
            self.assertEqual(self.pins(), (1, 0, 0))

    def test_a_dungeon_keeps_the_zone_you_came_from(self):
        self.start(self.TWO_ZONES)
        self.run_lua("INSTANCE, ZONE = true, 20 FireEvent('ZONE_CHANGED_NEW_AREA')")
        self.assertEqual(self.pins(), (1, 0, 0))

    def test_a_zone_entered_with_the_map_closed(self):
        self.start(self.TWO_ZONES)
        self.run_lua("WorldMapFrame:Hide() ZONE = 20 FireEvent('ZONE_CHANGED_NEW_AREA')")
        self.assertEqual(self.pins(), (1, 0, 0))                     # (left till it opens)
        self.run_lua("WorldMapFrame:Show()")
        self.assertEqual(self.pins(), (1, 1, 0))

    def test_no_pins_made_while_off(self):
        self.start(self.TWO_ZONES)
        self.run_lua("SHOWING = false ZONE = 20 mod:RefreshGathering()")
        self.assertEqual(self.pins(), (0, 0, 0))

    def test_gathered_and_deleted_after_a_zone_change(self):
        self.start(self.TWO_ZONES)
        self.run_lua("ZONE = 20 FireEvent('ZONE_CHANGED_NEW_AREA') PLACE[1] = 990 Gather(2366, 'Silverleaf', 1617, HERB)")
        self.assertEqual(self.pins(), (2, 1, 0))                     # (its zone is the one you stood in, not the map's at its place)
        self.run_lua("ALT = true for _, p in ipairs(Pins('herb')) do if p.data.id == 1617 then p:OnClick() break end end")
        self.assertEqual(self.pins(), (1, 1, 0))
        self.run_lua("ZONE = 10 FireEvent('ZONE_CHANGED_NEW_AREA')")
        self.assertEqual(self.pins(), (1, 0, 0))

    def test_only_your_professions(self):
        self.run_lua("SKILLS = { [182] = 75, [356] = 1, [186] = 0 } mod:GatheringByProfession()")
        self.assertTrue(self.get("mod.db.gathering.herb and mod.db.gathering.fish and not mod.db.gathering.ore"))
        self.assertTrue(self.get("sets.gather_herb.on and not sets.gather_ore.on"))
        self.assertEqual(self.get("#said"), 0)

    def test_no_profession_found_changes_nothing(self):
        for skills in ("SKILLS = {}", "C_SkillInfo = nil", "C_SkillInfo.GetSkillLineInfoByID = function() error('no') end"):
            self.start()
            self.run_lua("mod.db.gathering.ore = false " + skills + " mod:GatheringByProfession()")
            self.assertTrue(self.get("mod.db.gathering.herb and mod.db.gathering.fish and not mod.db.gathering.ore"))
            self.assertEqual(self.get("#said"), 1)


if __name__ == "__main__":
    unittest.main()
