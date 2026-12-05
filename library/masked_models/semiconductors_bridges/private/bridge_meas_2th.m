function m = bridge_meas_2th(M, Tambient_m)
%BRIDGE_MEAS_2TH  Measurements of the igbt_simple_2th / mos_simple_2th bridges: output M of the Simscape
%   component (bridges_ssc.*_igbt_simple_2th, bridges_ssc.*_mos_simple_2th) -> elements of the bus m.
%
%   M  [9n x 1]   nine values per device k = 1..n (cells bridges_ssc.cells.igbt_simple_2th_cell and
%                 mos_simple_2th_cell), SI units, absolute temperatures:
%                 [i_t; v; p_t; Tj_t; Ths_t; i_d; p_d; Tj_d; Ths_d]
%                   i_t, v  transistor current [A], device voltage [V]
%                   p_t     losses of the transistor die [W]
%                   Tj_t    junction temperature of the transistor die [K]
%                   Ths_t   heatsink node of the transistor die network [K]
%                   i_d     diode current [A]
%                   p_d     losses of the diode die [W]
%                   Tj_d    junction temperature of the diode die [K]
%                   Ths_d   heatsink node of the diode die network [K]
%   Tambient_m    ambient temperature of the mask [degC]
%   m  [9n x 1]   per device, in the order of the bus elements
%                 <igbt|mosfet>_current, _voltage, _ploss, _JH_temp, _HA_temp,
%                 diode_current, diode_ploss, diode_JH_temp, diode_HA_temp:
%                 the values of M with the temperatures turned into differences [K],
%                 JH = junction - heatsink, HA = heatsink - ambient
%
%   Source of the MATLAB Function block bridge_meas_2th of the 2th bridges of
%   masked_models/semiconductors_bridges; update_semiconductors_bridges.m copies it into the blocks.

    X  = reshape(M, 9, []);
    Ta = Tambient_m + 273.15;          % ambient temperature [K], as the Tamb of the component
    Y  = X;
    Y(4, :) = X(4, :) - X(5, :);       % transistor die, junction - heatsink
    Y(5, :) = X(5, :) - Ta;            % transistor die, heatsink - ambient
    Y(8, :) = X(8, :) - X(9, :);       % diode die, junction - heatsink
    Y(9, :) = X(9, :) - Ta;            % diode die, heatsink - ambient
    m = Y(:);
end
