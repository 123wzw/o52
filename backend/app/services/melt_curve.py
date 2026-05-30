import logging
from typing import List, Tuple

from app.models import MeltCurveRequest, MeltCurveResponse, MeltPeak

logger = logging.getLogger(__name__)


class MeltCurveAnalyzer:
    @staticmethod
    def _moving_average(data: List[float], window_size: int) -> List[float]:
        if window_size <= 1:
            return data.copy()

        half = window_size // 2
        result = []
        n = len(data)
        for i in range(n):
            start = max(0, i - half)
            end = min(n, i + half + 1)
            window = data[start:end]
            result.append(sum(window) / len(window))
        return result

    @staticmethod
    def _compute_derivative(
        temperatures: List[float], fluorescence: List[float]) -> Tuple[List[float], List[float]]:
        n = len(temperatures)
        deriv_temps = []
        deriv_vals = []

        for i in range(n):
            if i == 0:
                dt = temperatures[1] - temperatures[0]
                df = fluorescence[1] - fluorescence[0]
                deriv = df / dt if dt != 0 else 0
                deriv_temps.append(temperatures[0])
                deriv_vals.append(deriv)
            elif i == n - 1:
                dt = temperatures[-1] - temperatures[-2]
                df = fluorescence[-1] - fluorescence[-2]
                deriv = df / dt if dt != 0 else 0
                deriv_temps.append(temperatures[-1])
                deriv_vals.append(deriv)
            else:
                dt = temperatures[i+1] - temperatures[i-1]
                df = fluorescence[i+1] - fluorescence[i-1]
                deriv = df / dt if dt != 0 else 0
                deriv_temps.append(temperatures[i])
                deriv_vals.append(deriv)

        return deriv_temps, deriv_vals

    @staticmethod
    def _find_peaks(
        temperatures: List[float], values: List[float], prominence_ratio: float = 0.1
    ) -> List[MeltPeak]:
        n = len(values)
        if n < 3:
            return []

        max_val = max(values)
        threshold = prominence_ratio * max_val

        peaks = []
        for i in range(1, n - 1):
            if values[i] > threshold and values[i] > values[i-1] and values[i] > values[i+1]:
                left_idx = i - 1
                while left_idx > 0 and values[left_idx - 1] < values[left_idx]:
                    left_idx -= 1

                right_idx = i + 1
                while right_idx < n - 1 and values[right_idx + 1] < values[right_idx]:
                    right_idx += 1

                left_min = min(values[left_idx:i+1])
                right_min = min(values[i:right_idx+1])
                prominence = values[i] - max(left_min, right_min)

                if prominence >= threshold:
                    start_temp = temperatures[left_idx]
                    end_temp = temperatures[right_idx]
                    peaks.append(MeltPeak(
                        tm=round(temperatures[i], 2),
                        peak_height=round(values[i], 4),
                        peak_width=round(end_temp - start_temp, 2),
                        start_temp=round(start_temp, 2),
                        end_temp=round(end_temp, 2),
                    ))

        peaks.sort(key=lambda x: x.peak_height, reverse=True)
        return peaks

    def analyze(self, request: MeltCurveRequest) -> MeltCurveResponse:
        temps = request.temperatures
        fluoro = request.fluorescence

        sorted_pairs = sorted(zip(temps, fluoro), key=lambda x: x[0])
        temps_sorted = [p[0] for p in sorted_pairs]
        fluoro_sorted = [p[1] for p in sorted_pairs]

        deriv_temps, deriv_vals = self._compute_derivative(temps_sorted, fluoro_sorted)

        neg_deriv = [-v for v in deriv_vals]

        smoothed = self._moving_average(neg_deriv, request.smooth_window)

        peaks = self._find_peaks(deriv_temps, smoothed, request.prominence_threshold)

        return MeltCurveResponse(
            sample_name=request.sample_name,
            temperatures=deriv_temps,
            raw_fluorescence=fluoro_sorted,
            negative_derivative=neg_deriv,
            smoothed_derivative=smoothed,
            peaks=peaks,
            analysis_metadata={
                "smooth_window": request.smooth_window,
                "prominence_threshold": request.prominence_threshold,
                "data_points": len(temps_sorted),
                "temp_range": {
                    "min": min(temps_sorted),
                    "max": max(temps_sorted),
                },
            },
        )


analyzer = MeltCurveAnalyzer()
