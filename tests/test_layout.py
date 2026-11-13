from ui.layout import spread


def test_spare_width_is_shared_evenly_and_fills_the_table_exactly():
    out = spread([100, 200, 100], 520)                       # 120 spare pixels, 3 columns: +40 each
    assert out == [140, 240, 140] and sum(out) == 520


def test_remainder_pixels_are_given_one_by_one_so_the_total_is_exact():
    out = spread([100, 100, 100], 503)                       # 203 spare... 203 = 3 x 67 + 2
    assert sum(out) == 503 and max(out) - min(out) <= 1 and out == [168, 168, 167]


def test_columns_keep_their_relative_differences_nobody_is_stretched_alone():
    before = [80, 300, 120, 150]
    after = spread(before, 1000)
    extras = [a - b for a, b in zip(after, before)]
    assert max(extras) - min(extras) <= 1                    # every column gains the same amount (give or take one pixel)


def test_a_table_that_is_too_narrow_or_has_no_columns_is_left_alone():
    assert spread([100, 200], 250) == [100, 200] and spread([100, 200], 300) == [100, 200]
    assert spread([], 500) == []
