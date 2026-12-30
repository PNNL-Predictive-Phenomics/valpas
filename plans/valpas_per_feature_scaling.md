# VaLPAS scaling fixes: per-feature z-score, missing-value fill, and the `normalization` default

Handoff note for a separate session. Written 2026-12-30. It covers three changes to the VaLPAS package that all concern how the autoencoder input is scaled. Nothing here has been implemented.

| # | Change | Default behaviour changes? |
|---|---|---|
| 1 | New `scaling_method='feature_zscore'` | No |
| 2 | New `missing_fill` option (`'sample_median'` or `'feature_mean'`) | No |
| 3 | `normalization="none"` in `associate()` actually skips normalization | Yes, for two-table input only |

Everything below about current behaviour comes from reading the code. None of it was confirmed by running the package.

## Why

VaLPAS offers only global scaling: one centre and one scale for the whole matrix (or per omics table). For cross-omics data on an absolute abundance scale, abundance level and the block with the larger spread then dominate the autoencoder input.

| Dataset | SD of feature means (prot / metab) | Median within-feature SD (prot / metab) |
|---|---|---|
| Lipomyces | 2.67 / 2.91 | 0.181 / 1.516 |
| Yarrowia JC-DP2 | not computed | 0.355 / 1.174 |
| E. coli | not computed | 0.228 / 0.614 |
| Y3K Resp | 0.20 / 0.19 | 0.197 / 0.200 |

The E. coli and Yarrowia benchmarks already apply a per-feature z-score outside the package and pass `scaling_method='none'`. Change 1 puts that arithmetic in the package. Changes 2 and 3 remove two behaviours that would otherwise undermine it. Whether per-feature scaling improves reference recovery has not been tested.

## Where the code is

The package is its own git repository at `valpas/` inside this workspace.

- The branch is `methodcomparison`, with uncommitted changes under `docs/`, `plans/` and `src/valpas/comparison/`. Those are unrelated; do not stage, revert or reformat them.
- Do not touch the frozen snapshot at `analysis/29_y3k_stage_b/library/src`. The Y3K, E. coli and Yarrowia fits were trained from it.

| Location | What is there |
|---|---|
| `valpas/src/valpas/_core/autoencoder.py` lines 27–76, `ProteomicsDataset.__init__` | Missing-value fill (lines 49–51) and scaling (lines 53–74). |
| same file, lines 1298–1323 and 1390–1395, `train_proteomics_autoencoder` | Signature and the `ProteomicsDataset(...)` call. |
| same file, lines 1614 and 1660 | `dataset.scaler` saved in, and loaded from, the checkpoint. |
| `valpas/src/valpas/valpas_core.py` lines 55–75, `associate()` | Default `autoencoder_args`, including `'scaling_method':'robust'`. |
| `valpas/src/valpas/valpas_core.py` line 173 | The `normalization` bug (change 3). |
| `valpas/src/valpas/_core/classes/experiments.py` lines 318–401, `pre_process` | `if normalize:` at line 376. |
| `valpas/src/valpas/_core/processing.py` lines 162–181 | `normalize` and `_norm_z_score` (one mean and SD per table). |

The input frame to `ProteomicsDataset` has features as rows and samples as columns.

## Change 1: `scaling_method='feature_zscore'`

1. **Arithmetic.** For each row, subtract the row mean and divide by the row's population SD (`ddof=0`). Both benchmark functions do this:
   - `preprocess()` in `scripts/run_ecoli_multiomics_comparison.py` lines 89–99
   - `zscore()` in `analysis/63_yarrowia_jcdp2/run_jcdp2.py` lines 103–109
2. **Suggested implementation.** `StandardScaler` fitted on the transposed matrix gives exactly this, and keeps `self.scaler` a picklable sklearn object so checkpoint save and load work unchanged:
   ```python
   self.scaler = StandardScaler().fit(data.values.T)
   self.scaled_data = self.scaler.transform(data.values.T).T
   ```
   If a pre-fitted `scaler` is passed in with this method, apply it with the same transpose.
3. **Constant features.** A row with zero SD must not produce NaN or infinity. `StandardScaler` sets the scale to 1 for such rows, so they become all zeros. Print a warning with the count. Do not drop rows inside the dataset; that would break index alignment with the caller.
4. **Text.** Update the `ValueError` message and the docstrings to list the new value.
5. **Leave alone.** The `'standard'`, `'robust'` and `'none'` branches, and the default (`'robust'`).

## Change 2: `missing_fill` option

**Current behaviour.** Lines 49–51 run `data.fillna(data.median())`. With features as rows, `data.median()` is one value per sample, so a missing cell gets the median of its sample across all features.

**Why it matters.** On abundance-scale data that value is unrelated to the feature's own level. Under per-feature z-scoring it becomes an extreme outlier in that feature's profile.

**Who reaches this path.** `pre_process` turns every exact zero into NaN (line 372) and `filter_cutoff=0.9` keeps features with up to 10% missing. Any `associate()` run on data containing zeros or missing cells therefore reaches the fill. Whether the bacterial transcriptomics runs behind Figure 2 did so was not checked, so the default must stay as it is to keep earlier results reproducible.

**What to add.**

- A `missing_fill` argument on `ProteomicsDataset.__init__` and `train_proteomics_autoencoder`, passed through explicitly, and a `'missing_fill'` key in the `associate()` default `autoencoder_args`.
- `'sample_median'` (default): the current line, unchanged.
- `'feature_mean'`: each missing cell gets the mean of the observed values of its feature, for example `data.T.fillna(data.mean(axis=1)).T`. This matches `complete()` in `analysis/65_harmonized_missing/harmonize.py`.
- A feature with no observed values cannot be filled this way. Raise a clear error.
- Any other value raises `ValueError`.
- Update the warning message to name the fill that was used.
- Docstring: recommend `'feature_mean'` whenever `'feature_zscore'` is used.

## Change 3: `normalization="none"` should mean none

**Current behaviour.** With `infile` and `infile2`, `_import_from_files` in `valpas/src/valpas/io.py` (lines 564–600) builds one `SingleExperiment` holding two omics tables. `associate()` then takes the single-experiment branch and calls, at line 173:

```python
experiment.pre_process(rm_low_conf_features=filter_cutoff, threshold=threshold, normalize=normalization, inplace=True)
```

`pre_process` tests `if normalize:`. The default string `"none"` is truthy, so `normalize()` runs and each table gets one global z-score (`_norm_z_score`) before the tables are combined. A user who leaves the default is getting per-table scaling without asking for it.

**Fix.** Pass a boolean at line 173:

```python
normalize=(normalization == "pre")
```

Also reject values other than `'pre'`, `'post'` and `'none'` in this branch, as the two-experiment branch already does. `'post'` has no meaning for a single experiment; treat it as no normalization and say so in the docstring.

**What changes for users.**

| Input | Method | Effect of the fix |
|---|---|---|
| One table | any | None beyond floating point: the per-table z-score is one affine map of the whole matrix, which correlations ignore and the autoencoder's global scaler removes. |
| Two tables | Pearson, Spearman | None (invariant per feature). |
| Two tables | autoencoder with `'robust'` or `'standard'`, cosine | Results change: the tables are no longer brought to a common centre and spread first. |
| Two tables | autoencoder with `'feature_zscore'` | None beyond floating point. |

The third row is a real behaviour change. Record it in the changelog or release notes, with the instruction that `normalization="pre"` restores the old behaviour.

**Paper consequences.** Any older run that went through `associate()` with two files and left `normalization` at its default was produced with the per-table z-score active. `analysis/03_lipomyces_multiomics` calls `associate()` for Lipomyces and may be one; its arguments were not checked. The current cross-omics benchmarks call the autoencoder directly and are unaffected.

**Out of scope.** The two-experiment (`infolder`) branch of `associate()` never assigns `result` for `'pre'` and `'none'`. Leave it.

## Tests

Add one small test file under `valpas/tests/` (for example `test_scaling_options.py`). No model training is needed except where stated.

- `'feature_zscore'` on a random frame equals `(x - x.mean(axis=1, keepdims=True)) / x.std(axis=1, keepdims=True)` to float tolerance.
- A frame with one constant row gives finite output, with that row all zeros.
- `'robust'` on the same frame matches the flattened `RobustScaler` formula (unchanged behaviour).
- An unknown `scaling_method` raises `ValueError`.
- `missing_fill='feature_mean'` puts the row's observed mean in a missing cell; the default puts the column median there.
- `missing_fill='feature_mean'` with an all-missing row raises.
- `pre_process` is called with `normalize=False` when `associate()` is given `normalization="none"`, and with `True` for `"pre"`. Patching `SingleExperiment.pre_process` and using a cheap metric such as Pearson on files from `valpas/sample_data` avoids training.

Then run the existing autoencoder tests in `valpas/tests/` that construct a `ProteomicsDataset` (`test_autoencoder_perf.py`, `test_contrastive.py` and the others in that folder).

## Documentation

Where `scaling_method` and `normalization` are documented (the `associate()` docstring and any page under `valpas/docs/` that lists the options), add:

- Per-feature scaling is recommended when two omics tables differ in abundance level or spread; global scaling keeps amplitude information and suits data that are already matched ratios.
- Use `missing_fill='feature_mean'` with `'feature_zscore'`.
- `normalization="pre"` scales each table as a whole, not each feature.

## Done when

- `scaling_method='feature_zscore'` and `missing_fill='feature_mean'` work through both `train_proteomics_autoencoder(...)` and `associate(..., autoencoder_args={...})`.
- `associate()` with `normalization="none"` no longer normalizes.
- The new tests and the existing autoencoder tests pass.
- The diff touches only `_core/autoencoder.py`, `valpas_core.py`, the new test file and documentation.

## Not included

These were raised in the same review and are not scaling changes: a `seed` argument for training, automatic `modality_split` for two-table input, an opt-out for treating zeros as missing, an optional output directory for the autoencoder, and recording the full configuration in the result.

## What follows in the paper repository (not part of this task)

The agreed plan is to refit Lipomyces only and keep Y3K on global scaling.

- `run_ae_direct` in `analysis/56_lipomyces_baseline_panel/run_baseline_panel.py` (lines 281–335) hard-codes `"scaling_method": "robust"`. `analysis/65_harmonized_missing/harmonize.py lipomyces` calls it and needs an override to `'feature_zscore'`. Three fits, about 90 s each. The input is already complete, so `missing_fill` has no effect there.
- That function passes no contrastive loss, row masking or `modality_split`, unlike the other three datasets. Decide before refitting whether to align the configuration.
- FAVA and profile cosine for Lipomyces should receive the same per-feature z-scored matrix as the autoencoder; they currently receive the unscaled matrix.
- Rerun the analysis 62 top-N tables and column plots (`run_topn_by_level.py`, `run_topn_module.py`, `plot_columns_pearson_ae.py`) after snapshotting the current `results/by_level`.
- E. coli, Yarrowia and Y3K need no refit. Pearson and Spearman are unaffected by scaling.
