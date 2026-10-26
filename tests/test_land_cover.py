import pytest

import demo_data
from src.vegetation.land_cover import (
    CLASS_KEYS,
    IMPERVIOUS_CLASSES,
    VEGETATION_CLASSES,
    classify_demo_records,
    mean_composition,
    validate_classified_records,
)


def test_demo_land_cover_is_reproducible_and_sums_to_one_hundred():
    source = demo_data.get_districts(reload=True)
    first = classify_demo_records(source)
    second = classify_demo_records(source)

    assert len(CLASS_KEYS) == 14
    assert first == second
    assert validate_classified_records(first) == []
    for source_row, classified in zip(source, first):
        assert classified["total_pct"] == 100
        assert sum(classified[key] for key in VEGETATION_CLASSES) == pytest.approx(
            source_row["vegetation_pct"]
        )
        assert sum(classified[key] for key in IMPERVIOUS_CLASSES) == pytest.approx(
            source_row["impervious_pct"]
        )
        assert classified["data_status"] == "SAMPLE_NON_REAL"


def test_demo_land_cover_mean_is_a_percentage_composition():
    records = classify_demo_records()
    mean = mean_composition(records)

    assert sum(mean.values()) == pytest.approx(100, abs=0.1)
    assert sum(mean[key] for key in VEGETATION_CLASSES) == pytest.approx(
        sum(row["vegetation_pct"] for row in demo_data.get_districts()) / 22,
        abs=0.1,
    )


def test_demo_land_cover_rejects_inconsistent_cover_margins():
    with pytest.raises(ValueError, match="Invalid cover percentages"):
        classify_demo_records(
            [
                {
                    "district_no": 1,
                    "vegetation_pct": 60,
                    "impervious_pct": 50,
                }
            ]
        )
