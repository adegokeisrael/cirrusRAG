from cirrus.text import extract_quantities, extract_years, format_value, numbers_in, split_sentences, stem


def test_money_and_multipliers():
    vals = {(q.value, q.unit) for q in extract_quantities("Spend was $1.31 million, versus USD 1,240,000 and £5k.")}
    assert (1_310_000.0, "USD") in vals
    assert (1_240_000.0, "USD") in vals
    assert (5_000.0, "GBP") in vals


def test_units_word_numbers_and_years_are_not_quantities():
    q = extract_quantities("Records are kept for seven years. In FY2025 and 2024 we had 25 days.")
    assert [(x.value, x.unit) for x in q] == [(7.0, "years"), (25.0, "days")]
    assert extract_years("FY2025 and 2024") == ["2025", "2024"]


def test_numbers_in_and_format():
    assert 1_310_000.0 in numbers_in("about $1.31 million")
    assert format_value(1240000.0, "USD") == "USD 1,240,000"
    assert format_value(25.0, "days") == "25 days"


def test_stem_and_sentences():
    assert stem("departments") == stem("department")
    assert stem("engineering") == stem("engineer")
    assert len(split_sentences("One. Two! Three?")) == 3
