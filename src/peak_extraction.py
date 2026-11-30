"""Empirical COVID-19 wave peak extraction and flank-slope analysis from OWID data."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats
from scipy.signal import find_peaks


DEFAULT_OWID_PATH = Path(__file__).resolve().parent.parent / "data" / "Owid-covid-data.csv"


@dataclass(frozen=True)
class WavePeakSummary:
    """Summary of a single empirical epidemic wave peak and its flank slopes."""

    peak_index: int
    peak_value: float
    left_index: int
    right_index: int
    left_slope: float
    left_intercept: float
    right_slope: float
    right_intercept: float


def load_country_series(
    data_path: Path | str = DEFAULT_OWID_PATH,
    country: str = "Spain",
    smoothing_window: int = 7,
) -> pd.DataFrame:
    """Load and smooth daily new cases for a single country from an OWID CSV."""
    path = Path(data_path)
    if not path.is_file():
        raise FileNotFoundError(f"OWID dataset not found at '{path}'")

    df = pd.read_csv(path, parse_dates=["date"])
    country_df = df[df["location"] == country].copy().reset_index(drop=True)
    if country_df.empty:
        raise ValueError(f"No rows found for country '{country}' in '{path}'")

    country_df["New_cases_averaged"] = (
        country_df["new_cases_smoothed"].rolling(smoothing_window, min_periods=1).mean()
    )
    return country_df


def _find_flank_threshold_indices(
    values: np.ndarray,
    peak_idx: int,
    threshold: float,
    min_left: int,
    max_right: int,
) -> tuple[int, int]:
    """Locate left and right indices around `peak_idx` where `values` drops to `threshold`."""
    left_idx = min_left
    for idx in range(peak_idx, min_left - 1, -1):
        if np.isnan(values[idx]) or values[idx] <= threshold:
            left_idx = idx
            break

    right_idx = max_right
    for idx in range(peak_idx, max_right + 1):
        if np.isnan(values[idx]) or values[idx] <= threshold:
            right_idx = idx
            break

    return left_idx, right_idx


def extract_wave_peaks(
    series: np.ndarray | pd.Series,
    distance: int = 80,
    height: float = 4000.0,
    half_max_fraction: float = 0.5,
) -> list[WavePeakSummary]:
    """Detect wave peaks and fit linear regression slopes on both flanks."""
    values = np.asarray(series, dtype=np.float64)
    clean_values = np.nan_to_num(values, nan=0.0)
    peaks, _ = find_peaks(clean_values, distance=distance, height=height)

    summaries: list[WavePeakSummary] = []
    for i, peak_idx in enumerate(peaks):
        peak_val = float(clean_values[peak_idx])
        threshold = half_max_fraction * peak_val

        # Bound flank search by midpoints to neighboring peaks so waves stay separated
        min_left = 0 if i == 0 else int((peaks[i - 1] + peak_idx) // 2)
        max_right = len(clean_values) - 1 if i == len(peaks) - 1 else int((peak_idx + peaks[i + 1]) // 2)

        left_idx, right_idx = _find_flank_threshold_indices(
            clean_values, int(peak_idx), threshold, min_left, max_right
        )

        # Ensure at least 2 points per flank for linear regression
        if peak_idx - left_idx < 1:
            left_idx = max(0, int(peak_idx) - 1)
        if right_idx - peak_idx < 1:
            right_idx = min(len(clean_values) - 1, int(peak_idx) + 1)

        x_left = np.arange(left_idx, peak_idx + 1, dtype=np.float64)
        slope_l, intercept_l, _, _, _ = stats.linregress(x_left, clean_values[left_idx : peak_idx + 1])

        x_right = np.arange(peak_idx, right_idx + 1, dtype=np.float64)
        slope_r, intercept_r, _, _, _ = stats.linregress(x_right, clean_values[peak_idx : right_idx + 1])

        summaries.append(
            WavePeakSummary(
                peak_index=int(peak_idx),
                peak_value=peak_val,
                left_index=int(left_idx),
                right_index=int(right_idx),
                left_slope=float(slope_l),
                left_intercept=float(intercept_l),
                right_slope=float(slope_r),
                right_intercept=float(intercept_r),
            )
        )
    return summaries


def plot_wave_peaks(
    series: np.ndarray | pd.Series,
    summaries: list[WavePeakSummary],
    country: str = "Spain",
    save_path: Path | str | None = None,
    show: bool = False,
) -> plt.Figure:
    """Plot smoothed daily cases, detected peaks, and half-max flank regression lines."""
    values = np.asarray(series, dtype=np.float64)
    fig, ax = plt.subplots(figsize=(12, 5))
    ax.plot(values, label="7-day smoothed new cases")

    if summaries:
        peak_x = [s.peak_index for s in summaries]
        peak_y = [s.peak_value for s in summaries]
        ax.scatter(peak_x, peak_y, color="g", zorder=5, label="Detected peaks")

        for i, s in enumerate(summaries, start=1):
            x_l = np.arange(s.left_index, s.peak_index + 1, dtype=np.float64)
            ax.plot(
                x_l,
                s.left_slope * x_l + s.left_intercept,
                color="dimgrey",
                linestyle="--",
                label=f"Peak {i} up: {s.left_slope:.1f}/day",
            )
            x_r = np.arange(s.peak_index, s.right_index + 1, dtype=np.float64)
            ax.plot(
                x_r,
                s.right_slope * x_r + s.right_intercept,
                color="black",
                linestyle=":",
                label=f"Peak {i} down: {s.right_slope:.1f}/day",
            )

    ax.set_title(f"COVID-19 Wave Peaks & Flank Slopes ({country})")
    ax.set_xlabel("Days")
    ax.set_ylabel("Weekly average of new cases")
    ax.grid(linewidth=0.5)
    ax.legend(fontsize=8, ncol=2)
    fig.tight_layout()

    if save_path is not None:
        out = Path(save_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out, dpi=150)

    if show:
        plt.show()
    else:
        plt.close(fig)
    return fig


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract empirical COVID-19 wave peaks from OWID data.")
    parser.add_argument("--data", type=Path, default=DEFAULT_OWID_PATH, help="Path to Owid-covid-data.csv")
    parser.add_argument("--country", type=str, default="Spain", help="Country name in OWID 'location' column")
    parser.add_argument("--distance", type=int, default=80, help="Minimum days between peaks")
    parser.add_argument("--height", type=float, default=4000.0, help="Minimum peak height")
    parser.add_argument("--output-dir", type=Path, default=None, help="Optional directory to save outputs")
    parser.add_argument("--show", action="store_true", help="Display matplotlib figure interactively")
    args = parser.parse_args()

    country_df = load_country_series(args.data, country=args.country)
    summaries = extract_wave_peaks(
        country_df["New_cases_averaged"], distance=args.distance, height=args.height
    )
    print(f"Found {len(summaries)} wave peak(s) for {args.country}:")
    for idx, s in enumerate(summaries, start=1):
        print(
            f"  Peak {idx}: day={s.peak_index}, cases={s.peak_value:.1f}, "
            f"window=[{s.left_index}, {s.right_index}], "
            f"up_slope={s.left_slope:.2f}, down_slope={s.right_slope:.2f}"
        )

    save_fig = args.output_dir / f"empirical_peaks_{args.country.lower().replace(' ', '_')}.png" if args.output_dir else None
    if args.output_dir is not None:
        args.output_dir.mkdir(parents=True, exist_ok=True)
        country_df.to_csv(args.output_dir / f"{args.country.lower().replace(' ', '_')}_filtered.csv", index=False)

    plot_wave_peaks(
        country_df["New_cases_averaged"],
        summaries,
        country=args.country,
        save_path=save_fig,
        show=args.show,
    )


if __name__ == "__main__":
    main()
