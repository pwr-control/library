function m = bridge_meas_2th_npc(M, Tambient_m)
%BRIDGE_MEAS_2TH_NPC  Measurements of the NPC igbt_simple_2th / mos_simple_2th bridges: output M of the
%   Simscape component (bridges_ssc.*_three_level_npc_igbt_simple_2th, *_three_level_npc_mos_simple_2th)
%   -> elements of the bus m.
%
%   M  [46 L x 1]  per leg (L legs) four switching devices and two clamp diodes, SI units, absolute
%                  temperatures:
%                  first nine values per device k = 1..4L (cells bridges_ssc.cells.igbt_simple_2th_cell
%                  and mos_simple_2th_cell), as in bridge_meas_2th:
%                    [i_t; v; p_t; Tj_t; Ths_t; i_d; p_d; Tj_d; Ths_d]
%                  then five values per clamp diode k = 1..2L (cell bridges_ssc.cells.clamp_diode_th_cell):
%                    [i_f; v_r; p; Tj; Ths]
%                      i_f   forward current, anode -> cathode [A]
%                      v_r   reverse voltage, cathode - anode [V]
%                      p     losses of the clamp diode die [W]
%                      Tj    junction temperature [K]
%                      Ths   heatsink node of the die network [K]
%   Tambient_m     ambient temperature of the mask [degC]
%   m  [46 L x 1]  in the order of the bus elements: per device <igbt|mosfet>_current, _voltage, _ploss,
%                  _JH_temp, _HA_temp, diode_current, diode_ploss, diode_JH_temp, diode_HA_temp, then per
%                  clamp diode clamp_current, clamp_voltage, clamp_ploss, clamp_JH_temp, clamp_HA_temp:
%                  the values of M with the temperatures turned into differences [K],
%                  JH = junction - heatsink, HA = heatsink - ambient
%
%   Source of the MATLAB Function block bridge_meas_2th_npc of the NPC 2th bridges of
%   masked_models/semiconductors_bridges; update_semiconductors_bridges.m copies it into the blocks.

    nsw = 36*(numel(M)/46);            % values of the 4L switching devices
    X  = reshape(M(1:nsw), 9, []);
    C  = reshape(M(nsw + 1:end), 5, []);
    Ta = Tambient_m + 273.15;          % ambient temperature [K], as the Tamb of the component
    Y  = X;
    Y(4, :) = X(4, :) - X(5, :);       % transistor die, junction - heatsink
    Y(5, :) = X(5, :) - Ta;            % transistor die, heatsink - ambient
    Y(8, :) = X(8, :) - X(9, :);       % diode die, junction - heatsink
    Y(9, :) = X(9, :) - Ta;            % diode die, heatsink - ambient
    Z  = C;
    Z(4, :) = C(4, :) - C(5, :);       % clamp diode die, junction - heatsink
    Z(5, :) = C(5, :) - Ta;            % clamp diode die, heatsink - ambient
    m = [Y(:); Z(:)];
end
