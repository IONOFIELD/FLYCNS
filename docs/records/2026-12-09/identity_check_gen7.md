# Identity check for generation 7's model files, 9 December 2026

Question: do the generation 7 changes to `flycns/model.py` and `flycns/graph.py` (new options, all off by
default) leave every existing default simulation unchanged?

Method: `scripts/fingerprint.py`. Every standard rerun job is run with a few trials on the real connectome, and
every simulation in it is fingerprinted (spike count, spike-time sum, cell-id sum). Two cloud runs of the
"real-data rerun" workflow on the branch `fingerprint/gate`:

| Run | Commit | Model files |
|---|---|---|
| 39 | ba97ddb (`gen6/phaseA-decisions`) | generations 5 and 6 (simulator hash df7e16022378) |
| 40 | 3dcc07a (`gen7/model-code`) | generation 7, not yet frozen |

Between the two commits the only differences under `flycns/` are `graph.py` and `model.py`. `requirements.lock`
and `data/MANIFEST.json` are the same.

Result: **55 of 55 jobs identical; 7,591 fingerprints compared.** Both runs finished with every job successful.
The 55 fingerprint files of the two runs are also byte-identical after line-ending conversion (checked
separately from the tool). Six jobs contain no simulation (check-modulators, diagnose-feeding, embodiment-gate,
feeding-mechanism, gustatory-map, sugar-laterality), so they contribute an exit code and no fingerprint.

The count equals generation 5's identity check (cloud runs 20 and 21: 55 jobs, 7,591 fingerprints).

What this does not cover: the manual jobs (phase 1b, phase A, generation 7). For those, generation 7's arm P0
is the control: it must reproduce phase A's cell 1.

To reproduce: for each run, put the `<job>.jsonl` of every `fingerprint-out/<run>/<job>` branch into one folder,
then `python scripts/fingerprint.py compare <folder 39> <folder 40>`. Output of that command:

```
  same      a2                               750 fingerprints
  same      a2-contact-em                    504 fingerprints
  same      a2-contact-em-flip               504 fingerprints
  same      a2-robustness                     90 fingerprints
  same      auditory-wing                     14 fingerprints
  same      battery-dt005                    132 fingerprints
  same      battery-glu_vnc_excitatory       132 fingerprints
  same      battery-jon_em                   132 fingerprints
  same      battery-minweight10              132 fingerprints
  same      battery-minweight20              132 fingerprints
  same      battery-null_superclass          132 fingerprints
  same      battery-seed1                    132 fingerprints
  same      battery-seed2                    132 fingerprints
  same      battery-signflip05_a             132 fingerprints
  same      battery-signflip05_b             132 fingerprints
  same      battery-signflip10               132 fingerprints
  same      battery-signflip_targeted        132 fingerprints
  same      battery-wscale030                132 fingerprints
  same      battery-wscale035                132 fingerprints
  same      battery-wscale045                132 fingerprints
  same      check-jon-calibration             20 fingerprints
  same      check-modulators                   0 fingerprints
  same      core                             620 fingerprints
  same      diagnose-feeding                   0 fingerprints
  same      dnp13-control                     18 fingerprints
  same      dnp31                             14 fingerprints
  same      embodiment-gate                    0 fingerprints
  same      engines-real                      12 fingerprints
  same      export-brainsets                  18 fingerprints
  same      feeding-by-modality               24 fingerprints
  same      feeding-mechanism                  0 fingerprints
  same      fit-baseline                      66 fingerprints
  same      fit-gains                        456 fingerprints
  same      fit-regional                      95 fingerprints
  same      flight-graded                    156 fingerprints
  same      flight-loop                      244 fingerprints
  same      flight-robustness                210 fingerprints
  same      flight-snpp16                     24 fingerprints
  same      gf-adapt                         656 fingerprints
  same      gustatory-map                      0 fingerprints
  same      null-dc-auditory                  18 fingerprints
  same      null-dc-escape                    18 fingerprints
  same      null-dc-song                      18 fingerprints
  same      pc1-song                          66 fingerprints
  same      peptide-asta                      24 fingerprints
  same      screen-200hz                     348 fingerprints
  same      screen-50hz                      180 fingerprints
  same      screen-w045                       32 fingerprints
  same      screen-w06                        32 fingerprints
  same      screen-w075                       44 fingerprints
  same      screen-w1                        180 fingerprints
  same      select-wscale                     30 fingerprints
  same      sensitivity-cord                  60 fingerprints
  same      sensitivity-flight                66 fingerprints
  same      sugar-laterality                   0 fingerprints

55 of 55 jobs identical; 7591 fingerprints compared
```
