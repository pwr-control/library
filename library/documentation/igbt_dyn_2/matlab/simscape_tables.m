function simscape_tables(outdir)
%SIMSCAPE_TABLES  Simscape values and waveforms of the note igbt_dyn_2.
%
%   simscape_tables           writes to ../figures (seen from this file)
%   simscape_tables(outdir)   writes to outdir
%
%   Runs igbt_dyn_2.test_igbt_dyn_2 (library/foundation/semiconductors on the MATLAB path) three times:
%   with the variable step, and with the local solver at 100 ns and 250 ns (backward Euler, fixed cost,
%   5 iterations). Writes
%     simscape_values.tex        the times, energies and charges of every case as TeX definitions
%                                \igs{<run>.<case>.<name>}: run = var, be100, be250; case = off_low,
%                                on_low, off_high, on_high; nfail = number of failed checks of the run
%     simscape_off.dat,          61 samples of the variable-step cases on the low side around the
%     simscape_on.dat            commutation (time in us from the command)
%     simscape_off_be100.dat,    every sample of the turn-off on the low side with the local solver, in
%     simscape_off_be250.dat     the same window
%   About four minutes with MATLAB R2026b.

    if nargin < 1 || isempty(outdir)
        outdir = fullfile(fileparts(fileparts(mfilename('fullpath'))), 'figures');
    end
    if ~isfolder(outdir), mkdir(outdir); end
    steps = [0 100e-9 250e-9];
    tags = {'var', 'be100', 'be250'};
    win = struct('off', [5.5 11.5], 'on', [0.5 5.5]);      % us from the command
    t_sw = 1e-6;                                           % instant of the command in the test
    cols = 't vce ic vgi vge ig iD vD itl p';
    fid = fopen(fullfile(outdir, 'simscape_values.tex'), 'w');
    assert(fid > 0, 'simscape_tables: cannot write to %s', outdir);
    closer = onCleanup(@() fclose(fid));
    fprintf(fid, '%% Simscape values of the note (MATLAB %s), written by matlab/simscape_tables.m: do not edit\n', version);
    for k = 1:numel(steps)
        [nfail, res] = igbt_dyn_2.test_igbt_dyn_2([], steps(k));
        def(fid, [tags{k} '.nfail'], sprintf('%d', nfail));
        names = fieldnames(res);
        for j = 1:numel(names)
            r = res.(names{j});
            f = fieldnames(r.m);
            for i = 1:numel(f)
                def(fid, [tags{k} '.' names{j} '.' f{i}], sprintf('%.6g', r.m.(f{i})));
            end
            def(fid, [tags{k} '.' names{j} '.dqg'], sprintf('%.6g', (r.qg(end) - r.qg(1))*1e6));
            def(fid, [tags{k} '.' names{j} '.npts'], sprintf('%d', numel(r.t)));
        end
        for kind = {'off', 'on'}
            name = [kind{1} '_low'];
            if ~isfield(res, name), continue, end
            r = res.(name);
            w = win.(kind{1})*1e-6 + t_sw;
            Y = [r.vce, r.ic, r.vgi, r.vge, r.ig, r.iD, r.vD, r.itl, r.M(:, 7)];
            if steps(k) == 0
                tq = linspace(w(1), w(2), 61).';
                [tu, iu] = unique(r.t, 'last');
                T = [(tq - t_sw)*1e6, interp1(tu, Y(iu, :), tq)];
                table(fullfile(outdir, ['simscape_' kind{1} '.dat']), cols, T);
            elseif strcmp(kind{1}, 'off')
                m = r.t >= w(1) - 1e-12 & r.t <= w(2) + 1e-12;
                T = [(r.t(m) - t_sw)*1e6, Y(m, :)];
                table(fullfile(outdir, ['simscape_off_' tags{k} '.dat']), cols, T);
            end
        end
    end
    fprintf('simscape_tables: files written to %s\n', outdir);
end

function def(fid, key, value)
    fprintf(fid, '\\expandafter\\def\\csname igs@%s\\endcsname{%s}\n', key, value);
end

function table(file, cols, T)
    fid = fopen(file, 'w');
    assert(fid > 0, 'simscape_tables: cannot write %s', file);
    fprintf(fid, '%s\n', cols);
    fprintf(fid, [repmat('%.6g ', 1, size(T, 2) - 1) '%.6g\n'], T.');
    fclose(fid);
end
