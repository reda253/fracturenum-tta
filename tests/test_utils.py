import numpy as np
import pandas as pd
import pytest

from src import config, utils
from src.utils import load_communes, norm, temporary_axes, wmean, wmedian


def test_norm_strips_prefixes_and_accents():
    assert norm("Commune de Sebt Azzinate") == "sebtazzinate"
    assert norm("Commune d'Aïn Lahsan") == "ainlahsan"
    assert norm("M'diq") == "mdiq"


def test_weighted_statistics():
    assert wmedian([1, 2, 3, 4], [1, 1, 1, 10]) == 4
    assert wmean([1, 2], [1, 3]) == 1.75


def test_weighted_statistics_with_zero_weights():
    assert np.isnan(wmedian([1, 2], [0, 0]))
    assert np.isnan(wmean([1, 2], [0, 0]))


def test_interim_reference_layer():
    gdf = load_communes(require_codes=False)
    assert len(gdf) == config.N_COMMUNES
    assert gdf.crs.to_string() == config.CRS_METRIC
    assert 15_000 < gdf.geometry.area.sum() / 1e6 < 17_000


def test_reference_table_requires_codes():
    if (config.PROCESSED / "communes_ref.gpkg").exists():
        pytest.skip("reference table already built")
    with pytest.raises(KeyError):
        load_communes()


# --- temporary axis scores (used until src.index is merged) -----------------
def _synthetic_features():
    columns = [c for group in utils.TEMP_AXIS_INDICATORS.values() for c in group]
    n = 8
    data = {column: np.linspace(1, 10, n) for column in columns}
    data["is_rural"] = [True] * 6 + [False] * 2
    data["dist_paved_road_km"] = [1, 2, 3, 4, 5, 6, np.nan, np.nan]
    data["dispersed_douar_pop_pct"] = [10, 20, 30, 40, 50, 60, np.nan, np.nan]
    frame = pd.DataFrame(data)
    dictionary = pd.DataFrame({"column": columns, "direction": "+"})
    dictionary.loc[dictionary["column"] == "mobile_dl_mbps_wmed", "direction"] = "-"
    return frame, dictionary


def test_temporary_axes_are_bounded_and_ignore_missing_indicators():
    frame, dictionary = _synthetic_features()
    axes = temporary_axes(frame, dictionary)
    assert list(axes.columns) == ["axis_A", "axis_B", "axis_C", "axis_D"]
    assert axes.to_numpy().min() >= 0 and axes.to_numpy().max() <= 1
    # urban communes have no rural-only value but still get an axis D score
    assert axes["axis_D"].notna().all()


def test_temporary_axes_are_deterministic():
    frame, dictionary = _synthetic_features()
    assert temporary_axes(frame, dictionary).equals(temporary_axes(frame, dictionary))


def test_temporary_axes_orient_the_minus_columns():
    frame, dictionary = _synthetic_features()
    others = [c for c in utils.TEMP_AXIS_INDICATORS["A"] if c != "mobile_dl_mbps_wmed"]
    frame[others] = 5.0  # isolate the download column inside axis A
    axes = temporary_axes(frame, dictionary)
    fastest = frame["mobile_dl_mbps_wmed"].idxmax()
    slowest = frame["mobile_dl_mbps_wmed"].idxmin()
    # direction is "-": the fastest commune must be the least vulnerable on A
    assert axes.loc[fastest, "axis_A"] < axes.loc[slowest, "axis_A"]
