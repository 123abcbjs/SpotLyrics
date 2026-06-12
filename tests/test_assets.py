from pathlib import Path


def test_app_icon_uses_blue_gradient():
    svg = (Path(__file__).parent.parent / "assets" / "icon.svg").read_text(encoding="utf-8")
    assert "#4F9DFF" in svg
    assert "#2563EB" in svg
    assert "#53e68b" not in svg
