from travel_mate.main import app_name


def test_app_name() -> None:
    assert app_name() == "travel-mate"

