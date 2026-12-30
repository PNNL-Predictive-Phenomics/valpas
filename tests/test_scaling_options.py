"""Tests for input scaling, missing-value fill and the ``normalization`` option.

None of these tests trains a model.
"""

import io
from unittest import mock

import numpy as np
import pandas as pd
import pytest
from sklearn.preprocessing import RobustScaler

from valpas._core.autoencoder import ProteomicsDataset
from valpas._core.classes.experiments import SingleExperiment
from valpas.valpas_core import associate


def _make_data(n_features=12, n_samples=8, seed=0):
    """Feature-by-sample frame whose rows differ in level and spread."""
    rng = np.random.default_rng(seed)
    level = rng.uniform(-5, 20, size=(n_features, 1))
    spread = rng.uniform(0.1, 6, size=(n_features, 1))
    values = level + spread * rng.standard_normal((n_features, n_samples))
    return pd.DataFrame(
        values,
        index=[f"F{i}" for i in range(n_features)],
        columns=[f"S{j}" for j in range(n_samples)],
    )


# ---------------------------------------------------------------------------
# scaling_method
# ---------------------------------------------------------------------------

class TestScalingMethod:

    def test_feature_zscore_matches_row_formula(self):
        data = _make_data()
        x = data.values
        expected = (x - x.mean(axis=1, keepdims=True)) / x.std(axis=1, keepdims=True)

        dataset = ProteomicsDataset(data, scaling_method='feature_zscore')

        np.testing.assert_allclose(dataset.scaled_data, expected, rtol=1e-10, atol=1e-10)
        np.testing.assert_allclose(dataset.scaled_data.mean(axis=1), 0, atol=1e-10)
        np.testing.assert_allclose(dataset.scaled_data.std(axis=1), 1, atol=1e-10)
        assert dataset.scaled_data.shape == data.shape
        assert tuple(dataset.data_tensor.shape) == data.shape

    def test_feature_zscore_constant_row_is_zero(self, capsys):
        data = _make_data()
        data.iloc[3, :] = 7.5

        dataset = ProteomicsDataset(data, scaling_method='feature_zscore')

        assert np.isfinite(dataset.scaled_data).all()
        np.testing.assert_array_equal(dataset.scaled_data[3], np.zeros(data.shape[1]))
        # the other rows are still scaled
        np.testing.assert_allclose(dataset.scaled_data[0].std(), 1, atol=1e-10)
        assert "1 feature(s) are constant" in capsys.readouterr().out

    def test_feature_zscore_prefitted_scaler(self):
        data = _make_data()
        first = ProteomicsDataset(data, scaling_method='feature_zscore')

        second = ProteomicsDataset(
            data, scaler=first.scaler, scaling_method='feature_zscore'
        )

        assert second.scaler is first.scaler
        np.testing.assert_allclose(second.scaled_data, first.scaled_data)

    def test_robust_is_global_scaling(self):
        data = _make_data()
        x = data.values
        flat = RobustScaler().fit_transform(x.flatten().reshape(-1, 1))
        expected = flat.reshape(x.shape)

        dataset = ProteomicsDataset(data, scaling_method='robust')

        np.testing.assert_allclose(dataset.scaled_data, expected)
        # one centre and one spread for the whole matrix
        q25, q50, q75 = np.percentile(x, [25, 50, 75])
        np.testing.assert_allclose(dataset.scaled_data, (x - q50) / (q75 - q25))

    def test_standard_is_global_scaling(self):
        data = _make_data()
        x = data.values

        dataset = ProteomicsDataset(data, scaling_method='standard')

        np.testing.assert_allclose(dataset.scaled_data, (x - x.mean()) / x.std())

    def test_none_leaves_data_unchanged(self):
        data = _make_data()

        dataset = ProteomicsDataset(data, scaling_method='none')

        assert dataset.scaler is None
        np.testing.assert_array_equal(dataset.scaled_data, data.values)

    def test_unknown_scaling_method_raises(self):
        with pytest.raises(ValueError, match="scaling_method"):
            ProteomicsDataset(_make_data(), scaling_method='zscore')


# ---------------------------------------------------------------------------
# missing_fill
# ---------------------------------------------------------------------------

class TestMissingFill:

    @pytest.fixture
    def data_with_gap(self):
        data = _make_data()
        data.iloc[2, 5] = np.nan
        return data

    def test_default_is_sample_median(self, data_with_gap):
        expected = data_with_gap.iloc[:, 5].median()

        dataset = ProteomicsDataset(data_with_gap, scaling_method='none')

        assert dataset.missing_fill == 'sample_median'
        assert dataset.scaled_data[2, 5] == pytest.approx(expected)

    def test_feature_mean_uses_row_mean(self, data_with_gap):
        expected = data_with_gap.iloc[2, :].mean()
        assert expected != pytest.approx(data_with_gap.iloc[:, 5].median())

        dataset = ProteomicsDataset(
            data_with_gap, scaling_method='none', missing_fill='feature_mean'
        )

        assert dataset.scaled_data[2, 5] == pytest.approx(expected)
        # observed cells are not changed
        observed = ~data_with_gap.isnull().values
        np.testing.assert_array_equal(
            dataset.scaled_data[observed], data_with_gap.values[observed]
        )

    def test_feature_mean_with_feature_zscore_gives_zero(self, data_with_gap):
        dataset = ProteomicsDataset(
            data_with_gap, scaling_method='feature_zscore', missing_fill='feature_mean'
        )

        assert dataset.scaled_data[2, 5] == pytest.approx(0, abs=1e-10)

    def test_fill_named_in_warning(self, data_with_gap, capsys):
        ProteomicsDataset(data_with_gap, scaling_method='none')
        assert "sample (column) median" in capsys.readouterr().out

        ProteomicsDataset(data_with_gap, scaling_method='none', missing_fill='feature_mean')
        assert "feature (row) mean" in capsys.readouterr().out

    def test_feature_mean_all_missing_row_raises(self):
        data = _make_data()
        data.iloc[4, :] = np.nan

        with pytest.raises(ValueError, match="no observed values"):
            ProteomicsDataset(data, scaling_method='none', missing_fill='feature_mean')

    def test_unknown_missing_fill_raises(self):
        with pytest.raises(ValueError, match="missing_fill"):
            ProteomicsDataset(_make_data(), missing_fill='zero')


# ---------------------------------------------------------------------------
# associate(normalization=...)
# ---------------------------------------------------------------------------

class TestAssociateNormalization:

    @pytest.fixture
    def infile(self, tmp_path):
        path = tmp_path / "demo__proteomics.csv"
        _make_data().to_csv(path)
        return path

    def _run(self, infile, normalization):
        """Run associate() with Pearson and return the ``normalize`` values
        that reached ``SingleExperiment.pre_process``."""
        seen = []
        original = SingleExperiment.pre_process

        def recording_pre_process(self, *args, **kwargs):
            seen.append(kwargs.get('normalize', args[0] if args else False))
            return original(self, *args, **kwargs)

        with mock.patch.object(SingleExperiment, 'pre_process', recording_pre_process):
            associate(
                association_type="pearson",
                infile=infile,
                file_type="csv",
                normalization=normalization,
                outfile=io.StringIO(),
            )
        return seen

    def test_none_does_not_normalize(self, infile):
        assert self._run(infile, "none") == [False]

    def test_default_does_not_normalize(self, infile):
        seen = []
        original = SingleExperiment.pre_process

        def recording_pre_process(self, *args, **kwargs):
            seen.append(kwargs.get('normalize', args[0] if args else False))
            return original(self, *args, **kwargs)

        with mock.patch.object(SingleExperiment, 'pre_process', recording_pre_process):
            associate(association_type="pearson", infile=infile, file_type="csv",
                      outfile=io.StringIO())

        assert seen == [False]

    def test_pre_normalizes(self, infile):
        assert self._run(infile, "pre") == [True]

    def test_post_does_not_normalize_single_experiment(self, infile):
        assert self._run(infile, "post") == [False]

    def test_unknown_normalization_raises(self, infile):
        with pytest.raises(ValueError, match="not supported"):
            self._run(infile, "zscore")
