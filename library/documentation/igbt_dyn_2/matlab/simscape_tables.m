function simscape_tables(outdir)
%SIMSCAPE_TABLES  Simscape values and waveforms of the note igbt_dyn_2.
%
%   simscape_tables           writes to ../figures (seen from this file)
%   simscape_tables(outdir)   writes to outdir
%
%   Runs igbt_dyn_2.test_igbt_dyn_2 (library/foundation/semiconductors on the MATLAB path, with the
%   built libraries igbt_dyn_2_lib.slx and diode_rr_lib.slx) twelve times:
%     var, be100, be250   variable step; local solver at 100 ns and 250 ns (backward Euler, fixed
%                         cost, 5 iterations): the three runs of the comparison with the check script
%     be100nl3, be100nl10, be100nl0   100 ns with 3 and with 10 iterations and with iterations to
%                         convergence (fixed cost off), for the section on the solver settings
%     vartol4, vartol3    variable step with looser settings: relative tolerance 1e-4 and 1e-3, step
%                         left to the solver
%     be10, be250nl0      10 ns (5 iterations) and 250 ns with iterations to convergence
%     varlib, be100lib    variable step and 100 ns with the blocks copied from the built libraries
%   Some of these runs are expected to fail checks of the test, which compares with the reference
%   values (3 iterations, relative tolerance 1e-3): the note quotes by how much they differ. Writes
%     simscape_values.tex        the times, energies and charges of every case as TeX definitions
%                                \igs{<run>.<case>.<name>}: run = one of the twelve names above; case =
%                                off_low, on_low, and for var, be100, be250 also off_high, on_high;
%                                name = the quantities of the test, dqg (change of the gate charge,
%                                uC), npts (samples of the run); \igs{<run>.nfail} = number of failed
%                                checks of the run, out of 64
%     simscape_off.dat,          61 samples of the variable-step cases on the low side around the
%     simscape_on.dat            commutation (time in us from the command)
%     simscape_off_be100.dat,    every sample of the turn-off on the low side with the local solver, in
%     simscape_off_be250.dat     the same window
%   The printed output of a run is kept in simscape_tables_output.txt (diary). Two to three minutes
%   with MATLAB R2026b.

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
        write_run(fid, tags{k}, nfail, res, fieldnames(res));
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
    % the number of iterations of the fixed cost at 100 ns: 3, 10, and to convergence (0)
    for nl = [3 10 0]
        [nfail, res] = igbt_dyn_2.test_igbt_dyn_2([], 100e-9, [], nl);
        write_run(fid, sprintf('be100nl%d', nl), nfail, res, {'off_low'; 'on_low'});
    end
    % variable step with looser settings: relative tolerance 1e-4 and 1e-3, step left to the solver
    for k = [4 3]
        [nfail, res] = igbt_dyn_2.test_igbt_dyn_2([], 0, [], [], {sprintf('1e-%d', k), 'auto'});
        write_run(fid, sprintf('vartol%d', k), nfail, res, {'off_low'; 'on_low'});
    end
    % the other ways of running the test that the note quotes: 10 ns; 250 ns with iterations to
    % convergence; the blocks copied from the built libraries, with the variable step and at 100 ns
    [nfail, res] = igbt_dyn_2.test_igbt_dyn_2([], 10e-9);
    write_run(fid, 'be10', nfail, res, {'off_low'; 'on_low'});
    [nfail, res] = igbt_dyn_2.test_igbt_dyn_2([], 250e-9, [], 0);
    write_run(fid, 'be250nl0', nfail, res, {'off_low'; 'on_low'});
    [nfail, res] = igbt_dyn_2.test_igbt_dyn_2([], 0, true);
    write_run(fid, 'varlib', nfail, res, {'off_low'; 'on_low'});
    [nfail, res] = igbt_dyn_2.test_igbt_dyn_2([], 100e-9, true);
    write_run(fid, 'be100lib', nfail, res, {'off_low'; 'on_low'});
    fprintf('simscape_tables: files written\n');
end

function write_run(fid, tag, nfail, res, names)
%WRITE_RUN  Number of failed checks of a run of the test and the values of its cases names.
    def(fid, [tag '.nfail'], sprintf('%d', nfail));
    for j = 1:numel(names)
        if ~isfield(res, names{j}), continue, end       % a case that ended with an error
        r = res.(names{j});
        f = fieldnames(r.m);
        for i = 1:numel(f)
            def(fid, [tag '.' names{j} '.' f{i}], sprintf('%.6g', r.m.(f{i})));
        end
        def(fid, [tag '.' names{j} '.dqg'], sprintf('%.6g', (r.qg(end) - r.qg(1))*1e6));
        def(fid, [tag '.' names{j} '.npts'], sprintf('%d', numel(r.t)));
    end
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
