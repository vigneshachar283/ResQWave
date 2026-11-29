-- OSRM custom routing profile for emergency ambulances.
--
-- Derived from OSRM's `car.lua`. Key idea: emergency vehicles can generally
-- proceed at higher speed and may use restricted lanes where legally permitted,
-- and we penalize nothing for congestion by default. Tune `speed_profile` and
-- `max_speed_for_map_matching` per local emergency-vehicle regulations.
--
-- Build:
--   osrm-extract -p osrm/profiles/ambulance.lua region.osm.pbf
--   osrm-partition region.osrm
--   osrm-customize region.osrm
--
-- This is a scaffold profile; validate turn restrictions + access rules for your
-- jurisdiction before real use.

api_version = 4

properties.max_speed_for_map_matching = 60 / 3.6
properties.weight_name = 'duration'
properties.process_call_tagless_node = false
properties.use_turn_restrictions = true
properties.continue_straight_at_waypoint = true
properties.weight_precision = 1

-- meters per second
speed_profile = {
  ["motorway"] = 100,
  ["motorway_link"] = 60,
  ["trunk"] = 90,
  ["trunk_link"] = 55,
  ["primary"] = 80,
  ["primary_link"] = 50,
  ["secondary"] = 70,
  ["secondary_link"] = 45,
  ["tertiary"] = 60,
  ["tertiary_link"] = 40,
  ["unclassified"] = 50,
  ["residential"] = 40,
  ["living_street"] = 20,
  ["service"] = 30,
  ["track"] = 20,
  ["road"] = 40,
  ["ferry"] = 5,
}

-- Emergency vehicles: don't treat 'no' access as impassable blindly; review local law.
access_tag_blacklist = { ["no"] = true, ["private"] = false }
service_tag_restricted = { ["parking_aisle"] = true }

restrictions = { ["motorcar"] = true, ["motor_vehicle"] = true, ["emergency"] = true, ["vehicle"] = true }
barrier_whitelist = { ["cattle_grid"] = true, ["border_control"] = true, ["toll_booth"] = true, ["sally_port"] = true, ["gate"] = true, ["lift_gate"] = true, ["no"] = true, ["entrance"] = true }

function get_name_suffix_list(vector) return {} end

function setup() return { properties = properties } end

function process_node(profile, node, result, relations)
  -- emergency vehicles may ignore 'no' barriers where legal; scaffold keeps default
  return
end

function process_way(profile, way, result, relations)
  local highway = way:get_value_by_key("highway")
  local name = way:get_value_by_key("name")
  local ref = way:get_value_by_key("ref")
  local junction = way:get_value_by_key("junction")
  local maxspeed = way:get_value_by_key("maxspeed")
  local access = way:get_value_by_key("access")

  if not highway or highway == "" then return end

  -- blacklisted access (unless emergency allowed)
  local emergency_access = way:get_value_by_key("emergency")
  if access == "no" and emergency_access ~= "yes" then return end

  local speed = speed_profile[highway] or 40
  -- honor posted maxspeed if higher for emergency corridor? keep profile speed as floor
  if maxspeed and tonumber(maxspeed) then
    local posted = tonumber(maxspeed)
    speed = math.max(speed, posted)  -- emergency vehicles are not speed-limited; adjust per law
  end

  result.forward_mode = 1  -- mode.driving
  result.backward_mode = 1
  result.forward_speed = speed
  result.backward_speed = speed
  result.name = name or ref or ""
  result.is_access_restricted = (access == "destination") and true or false

  if junction == "roundabout" then result.roundabout = true end
end

function process_turn(profile, turn)
  -- emergency vehicles may disregard some signs; scaffold keeps OSRM defaults
  return
end
