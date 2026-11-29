from datetime import datetime, timezone

from forgeai.docs import load_folder
from forgeai.tools import (calculator, csv_lookup, current_date, run_tool, ungrounded_numbers,
                           weather)


def test_calculator_does_arithmetic_and_functions():
    assert calculator("(12.5 - 11.0) * 3.2808").endswith("= 4.9212")
    assert calculator("max(1, 2) + 1,000").endswith("= 1002")
    assert calculator("2^3").endswith("= 8")


def test_calculator_refuses_code():
    for bad in ["__import__('os').system('ls')", "open('x')", "a + 1", "9**9999", "1/0"]:
        assert calculator(bad).startswith("ERROR"), bad


def _ports(tmp_path):
    (tmp_path / "ports.csv").write_text(
        "PORT_NAME,COUNTRY,CHAN_DEPTH,LATITUDE\nROTTERDAM,NL,J,51.9\nMUMBAI (BOMBAY),IN,J,18.97\n"
        "KANDLA,IN,M,23.0\n")
    return load_folder(tmp_path)


def test_csv_lookup_filters_and_selects_columns(tmp_path):
    c = _ports(tmp_path)
    out = csv_lookup("COUNTRY=in; LATITUDE>20 | PORT_NAME,LATITUDE", c)
    assert "1 row(s)" in out and "PORT_NAME=KANDLA; LATITUDE=23.0" in out
    assert "CHAN_DEPTH" not in out
    assert "MUMBAI" in csv_lookup("port_name~bombay", c)  # column names case-insensitive


def test_csv_lookup_accepts_the_syntax_small_models_actually_write(tmp_path):
    # both seen on the port fresh exam, each failing 3 times in a row before this fix
    c = _ports(tmp_path)
    out = csv_lookup("PORT_NAME~KANDLA | CHAN_DEPTH;LATITUDE", c)
    assert "CHAN_DEPTH=M; LATITUDE=23.0" in out
    out = csv_lookup("PORT_NAME~MUMBAI | COUNTRY~IN | PORT_NAME,CHAN_DEPTH", c)
    assert "1 row(s)" in out and "CHAN_DEPTH=J" in out and "LATITUDE" not in out


def test_csv_lookup_errors_are_helpful(tmp_path):
    c = _ports(tmp_path)
    assert "unknown column" in csv_lookup("PORT=X", c)
    assert "No rows" in csv_lookup("PORT_NAME~ATLANTIS", c)
    assert "at least one condition" in csv_lookup("", c)
    assert "Columns:" in csv_lookup("PORT_NAME~X | NOPE", c)


def test_weather_uses_fake_fetch_and_validates_input():
    def fake(url):
        if "marine" in url:
            return {"current": {"wave_height": 0.3, "wave_direction": 255, "wave_period": 6.9}}
        return {"current": {"temperature_2m": 28.1, "wind_speed_10m": 8.8, "wind_direction_10m": 300}}
    out = weather("18.97, 72.87", fetch=fake)
    assert "waves 0.3 m" in out and "wind 8.8 km/h" in out
    assert weather("Mumbai").startswith("ERROR")
    assert weather("95, 10").startswith("ERROR")


def test_weather_survives_network_failure():
    def broken(url):
        raise TimeoutError("slow")
    out = weather("51.9, 4.48", fetch=broken)
    assert "unavailable (TimeoutError)" in out


def test_ungrounded_numbers_allows_rounding_but_catches_memory():
    ctx = "LATITUDE=18.966667; LONGITUDE=72.866667"
    assert ungrounded_numbers("18.97, 72.87", ctx) == []  # rounded from the table: fine
    assert ungrounded_numbers("19.07, 72.88", ctx) == ["19.07", "72.88"]  # from memory


def test_current_date_and_unknown_tool(tmp_path):
    fixed = lambda: datetime(2026, 11, 26, 9, 30, tzinfo=timezone.utc)  # noqa: E731
    assert "Thursday 26 November 2026" in current_date("", now=fixed)
    assert run_tool("rm_rf", "", _ports(tmp_path)).startswith("ERROR")
