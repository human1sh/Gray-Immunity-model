"""Unit tests for empirical COVID-19 peak extraction."""

from pathlib import Path
import numpy as np
import pytest

from src.peak_extraction import (
    DEFAULT_OWID_PATH,
    extract_wave_peaks,
    load_country_series,
    plot_wave_peaks,
)


def test_extract_wave_peaks_on_synthetic_symmetric_waves() -> None:
    x = np.arange(300, dtype=np.float64)
    wave1 = 8000.0 * np.exp(-0.5 * ((x - 70.0) / 10.0) ** 2)
    wave2 = 12000.0 * np.exp(-0.5 * ((x - 200.0) / 12.0) ** 2)
    series = wave1 + wave2

    summaries = extract_wave_peaks(series, distance=50, height=3000.0)
    assert len(summaries) == 2

    assert summaries[0].peak_index == 70
    assert summaries[1].peak_index == 200
    for s in summaries:
        assert s.left_index < s.peak_index < s.right_index
        assert s.left_slope > 0.0
        assert s.right_slope < 0.0
        # Symmetric Gaussian flanks should have nearly equal magnitude slopes
        assert np.isclose(abs(s.left_slope), abs(s.right_slope), rtol=0.15)


def test_load_owid_spain_and_plot(tmp_path: Path) -> None:
    if not DEFAULT_OWID_PATH.is_file():
        pytest.skip("OWID dataset not present")

    df = load_country_series(DEFAULT_OWID_PATH, country="Spain")
    assert not df.empty
    assert "New_cases_averaged" in df.columns

    summaries = extract_wave_peaks(df["New_cases_averaged"], distance=80, height=4000.0)
    assert len(summaries) >= 3

    fig_path = tmp_path / "peaks.png"
    plot_wave_peaks(df["New_cases_averaged"], summaries, country="Spain", save_path=fig_path, show=False)
    assert fig_path.is_file()
