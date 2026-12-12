from datetime import date

import pytest

from socal_snow.avy.labels import LabelError, read_labels

HEADER = "center,zone,date,band,level,problems\n"
ROWS = (
    "TEST,north-range,2020-01-15,above,3,storm_slab;wind_slab\n"
    "TEST,north-range,2020-01-15,near,3,storm_slab\n"
    "TEST,north-range,2020-01-15,below,2,\n"
)


def write(tmp_path, text):
    path = tmp_path / "labels.csv"
    path.write_text(text, encoding="utf-8")
    return path


def test_reads_rows_by_column_name(tmp_path):
    labels = read_labels(write(tmp_path, HEADER + ROWS))
    assert len(labels) == 3
    first = labels[0]
    assert (first.center, first.zone, first.band, first.level) == ("TEST", "north-range", "above", 3)
    assert first.day == date(2020, 1, 15)
    assert first.problems == ("storm_slab", "wind_slab")


def test_columns_in_another_order(tmp_path):
    text = "level,band,problems,date,zone,center\n3,above,storm_slab;wind_slab,2020-01-15,north-range,TEST\n"
    assert read_labels(write(tmp_path, text)) == read_labels(write(tmp_path, HEADER + ROWS))[:1]


def test_no_rating_day_is_level_zero(tmp_path):
    labels = read_labels(write(tmp_path, HEADER + "TEST,z,2020-05-01,above,0,\n"))
    assert len(labels) == 1
    assert labels[0].level == 0


def test_empty_problems_is_empty_tuple(tmp_path):
    assert read_labels(write(tmp_path, HEADER + ROWS))[2].problems == ()


def test_problems_sorted_and_deduplicated(tmp_path):
    labels = read_labels(write(tmp_path, HEADER + "TEST,z,2020-01-15,above,3,wind_slab;storm_slab;wind_slab\n"))
    assert labels[0].problems == ("storm_slab", "wind_slab")


@pytest.mark.parametrize(
    "row, needle",
    [
        ("TEST,z,2020-01-15,above,6,", "level"),
        ("TEST,z,2020-01-15,above,x,", "level"),
        ("TEST,z,2020-01-15,upper,3,", "upper"),
        ("TEST,z,2020-01-15,above,3,slush", "slush"),
        ("TEST,z,01/15/2020,above,3,", "01/15/2020"),
        ("TEST,z,20200115,above,3,", "20200115"),
        (",z,2020-01-15,above,3,", "center"),
        ("TEST,,2020-01-15,above,3,", "zone"),
    ],
)
def test_bad_row_names_line_and_value(tmp_path, row, needle):
    with pytest.raises(LabelError) as err:
        read_labels(write(tmp_path, HEADER + row + "\n"))
    assert "line 2" in str(err.value)
    assert needle in str(err.value)


def test_duplicate_key_names_both_lines(tmp_path):
    row = "TEST,z,2020-01-15,above,3,\n"
    with pytest.raises(LabelError) as err:
        read_labels(write(tmp_path, HEADER + row + "TEST,z,2020-01-15,above,2,\n"))
    assert "line 2" in str(err.value)
    assert "line 3" in str(err.value)


def test_missing_column_is_named(tmp_path):
    with pytest.raises(LabelError) as err:
        read_labels(write(tmp_path, "center,zone,date,level,problems\nTEST,z,2020-01-15,3,\n"))
    assert "band" in str(err.value)


@pytest.mark.parametrize("level", [1, 2, 3, 4, 5])
def test_every_level_reads(tmp_path, level):
    assert read_labels(write(tmp_path, HEADER + f"TEST,z,2020-01-15,above,{level},\n"))[0].level == level


def test_minus_one_is_not_a_level(tmp_path):
    with pytest.raises(LabelError) as err:
        read_labels(write(tmp_path, HEADER + "TEST,z,2020-01-15,above,-1,\n"))
    assert "'-1'" in str(err.value)


def test_all_nine_problems_read(tmp_path):
    names = "storm_slab;wind_slab;persistent_slab;deep_slab;wet_slab;wet_loose;dry_loose;cornice;glide"
    labels = read_labels(write(tmp_path, HEADER + f"TEST,z,2020-01-15,above,3,{names}\n"))
    assert labels[0].problems == tuple(sorted(names.split(";")))


def test_spaces_around_values_are_dropped(tmp_path):
    labels = read_labels(write(tmp_path, HEADER + " TEST , z , 2020-01-15 , above , 3 , wind_slab ; cornice \n"))
    assert labels[0] == read_labels(write(tmp_path, HEADER + "TEST,z,2020-01-15,above,3,cornice;wind_slab\n"))[0]


def test_same_band_on_another_center_zone_or_day_is_not_a_duplicate(tmp_path):
    rows = (
        "TEST,z,2020-01-15,above,3,\n"
        "OTHER,z,2020-01-15,above,3,\n"
        "TEST,y,2020-01-15,above,3,\n"
        "TEST,z,2020-01-16,above,3,\n"
    )
    assert len(read_labels(write(tmp_path, HEADER + rows))) == 4


def test_duplicate_with_other_problems_is_still_a_duplicate(tmp_path):
    with pytest.raises(LabelError):
        read_labels(write(tmp_path, HEADER + "TEST,z,2020-01-15,above,3,\nTEST,z,2020-01-15,above,3,cornice\n"))


def test_comma_between_problems_is_an_error(tmp_path):
    with pytest.raises(LabelError) as err:
        read_labels(write(tmp_path, HEADER + "TEST,z,2020-01-15,above,3,storm_slab,wind_slab\n"))
    assert "line 2" in str(err.value)


def test_short_row_is_an_error(tmp_path):
    with pytest.raises(LabelError) as err:
        read_labels(write(tmp_path, HEADER + "TEST,z,2020-01-15,above,3\n"))
    assert "line 2" in str(err.value)


def test_line_numbers_count_blank_lines(tmp_path):
    with pytest.raises(LabelError) as err:
        read_labels(write(tmp_path, HEADER + "TEST,z,2020-01-15,above,3,\n\n\nTEST,z,2020-01-15,above,9,\n"))
    assert "line 5" in str(err.value)


def test_byte_order_mark_is_ignored(tmp_path):
    path = tmp_path / "labels.csv"
    path.write_bytes(b"\xef\xbb\xbf" + (HEADER + ROWS).encode())
    assert len(read_labels(path)) == 3


def test_week_date_is_refused(tmp_path):
    with pytest.raises(LabelError):
        read_labels(write(tmp_path, HEADER + "TEST,z,2020-W03-3,above,3,\n"))


def test_empty_file_names_the_missing_columns(tmp_path):
    with pytest.raises(LabelError) as err:
        read_labels(write(tmp_path, ""))
    assert "center" in str(err.value)
