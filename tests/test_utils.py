import numpy as np
import pytest

from src import config
from src.utils import load_communes, norm, wmean, wmedian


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
