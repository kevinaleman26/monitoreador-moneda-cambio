"""Pruebas del parseo (python tests/test_parsing.py)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from scraper.parsing import find_oanda_average, find_oanda_table, parse_currency_option, parse_number  # noqa: E402


def test_formats():
    assert parse_number("3,529.51") == 3529.51
    assert parse_number("3,529.510") == 3529.51
    assert parse_number("3529,51") == 3529.51
    assert parse_number("3.529,51") == 3529.51
    assert parse_number("3 529,51") == 3529.51
    assert parse_number("1,234,567.8") == 1234567.8
    assert parse_number("1.234.567") == 1234567
    assert parse_number("0.000283") == 0.000283
    assert parse_number("0,85") == 0.85
    assert parse_number("1,234") == 1234
    assert parse_number("") is None
    assert parse_number("abc") is None
    assert parse_number("0") is None


def test_oanda_text():
    page = "Convert US Dollar to Colombian Peso\n USD\t COP\n1 USD\n\t3,529.510 COP\n\n5 USD\n\t17,647.55 COP"
    assert find_oanda_table(page, "USD", "COP")[0] == 3529.51
    daily = "Min\t3,498.02\t3,501.52\nAvg\t3,529.51\t3,532.98\nMax\t3,551.95"
    assert find_oanda_average(daily)[0] == 3529.51
    assert find_oanda_table("nada", "USD", "COP") is None


def test_currency_options():
    assert parse_currency_option(" COP Colombian Peso") == ("COP", "Colombian Peso")
    assert parse_currency_option(" 1INCH 1INCH") == ("1INCH", "1INCH")
    assert parse_currency_option(" AED Utd. Arab Emir. Dirham") == ("AED", "Utd. Arab Emir. Dirham")
    assert parse_currency_option("Recent") is None


if __name__ == "__main__":
    test_formats()
    test_oanda_text()
    test_currency_options()
    print("OK")
