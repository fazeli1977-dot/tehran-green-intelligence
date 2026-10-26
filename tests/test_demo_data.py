import demo_data


def test_demo_records_are_valid_and_deterministic():
    first = demo_data.get_districts(reload=True)
    second = demo_data.get_districts(reload=True)

    assert len(first) == 22
    assert demo_data.validate_records(first) == []
    assert first == second
    assert {row["data_status"] for row in first} == {"SAMPLE_NON_REAL"}


def test_demo_csv_is_explicitly_downloadable_as_utf8_bom():
    csv_text = demo_data.to_csv_text(demo_data.get_districts())

    assert csv_text.startswith("\ufeff")
    assert "SAMPLE_NON_REAL" in csv_text
    assert csv_text.count("\n") == 23
