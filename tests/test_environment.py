import zoneinfo


def test_asia_kolkata_zoneinfo_available():
    tz = zoneinfo.ZoneInfo("Asia/Kolkata")
    assert str(tz) == "Asia/Kolkata"