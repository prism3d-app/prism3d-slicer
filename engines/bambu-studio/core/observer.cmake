# Second configure only. Patch the two generated units, never /vendor or
# the pinned factory executable. Keep upstream line numbers for process_T.
set(observer_header "#include \"${CMAKE_CURRENT_SOURCE_DIR}/observer.hpp\"\n#line 1\n")
set(seed "Vec3f gcode_last_pos = gcodegen.writer().get_position().cast<float>();")
replace_once(gcode "${seed}" "${seed}
                    const unsigned change = gcodegen.m_toolchange_count + 2;
                    const float writer_x = gcode_last_pos.x();
                    const float seed_x = h3c::seed(change, writer_x);
                    gcode_last_pos.x() = seed_x;")
set(parse "GCodeProcessor::get_last_position_from_gcode(toolchange_gcode_str, gcode_last_pos);")
replace_once(gcode "${parse}" "${parse}
                    h3c::position(change, writer_x, seed_x, gcode_last_pos.x(), gcode_last_pos.y());")
set(plan "generate_path_to_wipe_tower(gcode_last_pos2d_object, start_wipe_pos, avoid_bbx, printer_bbx);")
replace_once(gcode "${plan}" "${plan}
                h3c::route(gcodegen.m_toolchange_count + 2, travel_polyline.points, gcodegen.origin());")
file(CONFIGURE OUTPUT ${core}/GCode.cpp CONTENT "${observer_header}${gcode}" @ONLY)

file(READ ${src}/libslic3r/GCode/GCodeProcessor.cpp processor)
set(adjust "unsigned int heating_gcode_id = adjust_insert_gcode_id_backward(heating_move_iter->gcode_id);\n    if (heating_gcode_id <= free_lower_gcode_id)")
replace_once(processor "${adjust}" "const auto nominal_id = heating_move_iter->gcode_id;
    ${adjust}")
set(drop "int cooling_temp = std::max((int)cooling_thres, (int)curr_temp - real_delta_temp);")
replace_once(processor "${drop}" "${drop}
    h3c::Cooling{block.last_filament_id, block.next_filament_id,
        cooling_insert_gcode_id, nominal_id, heating_gcode_id,
        move_iter_lower->gcode_id, move_iter_lower->time[valid_machine_id],
        heating_move_iter->gcode_id, heating_move_iter->time[valid_machine_id],
        complete_free_time_gap, heating_start_time, real_cooling_time,
        ext_cooling_rate_when_free, curr_temp, cooling_thres, cooling_temp, target_temp}.report();")
file(CONFIGURE OUTPUT ${core}/GCode/GCodeProcessor.cpp CONTENT "${observer_header}${processor}" @ONLY)
