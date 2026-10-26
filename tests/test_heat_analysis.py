import pytest

import demo_data
from src.heat.analysis import summarize_heat


def test_heat_summary_is_consistent_with_demo_records():
    rows = demo_data.get_districts(reload=True)
    summary = summarize_heat(rows)

    assert summary["count"] == 22
    assert summary["mean_lst_c"] == demo_data.aggregate(rows)["lst_mean_c"]
    assert summary["max_lst_c"] == demo_data.aggregate(rows)["lst_max_c"]
    assert summary["hot_sample_count"] == 6
    assert len(summary["hot_sample_districts"]) == 6
    assert [row["region"] for row in summary["regions"]] == [
        "south",
        "center",
        "north",
    ]
    assert sum(row["count"] for row in summary["regions"]) == 22
    assert -1 <= summary["vegetation_lst_correlation"] <= 1


def test_heat_summary_rejects_empty_or_non_finite_data():
    with pytest.raises(ValueError, match="at least one record"):
        summarize_heat([])

    with pytest.raises(ValueError, match="non-finite"):
        summarize_heat(
            [
                {
                    "lst_c": float("nan"),
                    "vegetation_pct": 10,
                    "impervious_pct": 80,
                    "centroid_lat": 35,
                    "district_no": 1,
                }
            ]
        )
