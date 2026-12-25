local saved_facings = {}

core.register_chatcommand("save_facing", {
    privs = {
        interact = true,
    },

    description = "Save current camera facing",

    func = function(name)
        local player = core.get_player_by_name(name)

        -- Check if the player is online
        if not player then
            return false, "Player not found."
        end

        saved_facings[name] = {
            yaw = player:get_look_horizontal(),
            pitch = player:get_look_vertical(),
        }

        return true, "Camera facing saved."
    end,
})

core.register_chatcommand("load_facing", {
    privs = {
        interact = true,
    },

    description = "Load saved camera facing",

    func = function(name)
        local player = core.get_player_by_name(name)

        -- Check if the player is online
        if not player then
            return false, "Player not found."
        end

        local saved_facing = saved_facings[name]

        if not saved_facing then
            return false, "No saved facing found for player."
        end

        player:set_look_horizontal(saved_facing.yaw)
        player:set_look_vertical(saved_facing.pitch)

        saved_facings[name] = nil

        -- Clear the saved facing after loading
        return true, "Camera facing loaded."
    end,
})

-- Clear saved data when a player leaves
core.register_on_leaveplayer(function(player)
    saved_facings[player:get_player_name()] = nil
end)

-- Set camera facing with chat command
core.register_chatcommand("set_facing", {
    privs = {
        interact = true,
    },

    description = "Set camera facing to specified yaw and pitch",

    func = function(name, param)
        local player = core.get_player_by_name(name)

        -- Check if the player is online
        if not player then
            return false, "Player not found."
        end

        local yaw, pitch = param:match("([^%s]+)%s+([^%s]+)")
        
        yaw = tonumber(yaw)
        yaw = math.rad(yaw)
        pitch = tonumber(pitch)
        pitch = math.rad(pitch)

        if not yaw or not pitch then
            return false, "Invalid parameters. Usage: /set_facing <yaw_rad> <pitch_rad>"
        end

        player:set_look_horizontal(yaw)
        player:set_look_vertical(pitch)

        return true, "Camera facing set to yaw: " .. yaw .. ", pitch: " .. pitch
    end,
})