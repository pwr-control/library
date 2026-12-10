classdef failure < int32
% FAILURE  Enumeration for the failure mode of sscb.sscb (parameter fail_mode): what the breaker becomes
%   when the energy absorbed by its clamp reaches the failure threshold kE*E0. Referenced in the .ssc file
%   as sscb.failure.none, sscb.failure.open_circuit, sscb.failure.short_circuit and
%   sscb.failure.short_then_open. Must stay inside the +sscb folder (namespace folder on the MATLAB path) so
%   that Simscape can resolve it. Same pattern as afe_ssc.onoff and configurable_transformer.connection of
%   pwr-control/library.
    enumeration
        none            (0)
        open_circuit    (1)
        short_circuit   (2)
        short_then_open (3)
    end
    methods (Static)
        function map = displayText()
            map = containers.Map;
            map('none') = 'No failure';
            map('open_circuit') = 'Arc, then open circuit';
            map('short_circuit') = 'Short circuit (welded)';
            map('short_then_open') = 'Short circuit, then arc and open circuit';
        end
    end
end
