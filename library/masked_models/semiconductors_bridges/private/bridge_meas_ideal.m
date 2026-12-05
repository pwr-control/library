function m = bridge_meas_ideal(M)
%BRIDGE_MEAS_IDEAL  Measurements of the ideal-switch bridges: output M of the Simscape component
%   (bridges_ssc.*_ideal_switch) -> elements of the bus m.
%
%   M  [2n x 1]  two values per device k = 1..n (cell bridges_ssc.cells.ideal_switch_cell), SI units:
%                [i; v] = current from collector to emitter (negative when the antiparallel diode
%                conducts) [A], voltage collector - emitter [V]
%   m  [2n x 1]  switch_current_Qk, switch_voltage_Qk: the same values, in the same order.
%
%   Source of the MATLAB Function block bridge_meas_ideal of the ideal-switch bridges of
%   masked_models/semiconductors_bridges; update_semiconductors_bridges.m copies it into the blocks.
%   Nothing to compute for this family: the block is the place for a post-processing of the
%   measurements (filters, scaling, derived quantities) common to the cells of the bridge.

    m = M;
end
