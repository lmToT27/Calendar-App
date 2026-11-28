import shutil

from cal.ui.ctk import _copy_font_if_missing


def test_existing_customtkinter_font_is_not_overwritten(tmp_path):
    source_dir = tmp_path / "source"
    destination_dir = tmp_path / "destination"
    source_dir.mkdir()
    destination_dir.mkdir()
    source = source_dir / "Roboto-Regular.ttf"
    destination = destination_dir / source.name
    source.write_bytes(b"new")
    destination.write_bytes(b"installed")

    result = _copy_font_if_missing(source, destination_dir)

    assert result == str(destination)
    assert destination.read_bytes() == b"installed"


def test_missing_customtkinter_font_is_copied(tmp_path):
    source = tmp_path / "CustomTkinter_shapes_font.otf"
    destination_dir = tmp_path / "fonts"
    source.write_bytes(b"font")
    destination_dir.mkdir()

    result = _copy_font_if_missing(source, destination_dir)

    destination = destination_dir / source.name
    assert result == str(destination)
    assert destination.read_bytes() == b"font"


def test_unrelated_existing_file_uses_normal_copy(tmp_path):
    source = tmp_path / "source.txt"
    destination = tmp_path / "destination.txt"
    source.write_text("new")
    destination.write_text("old")

    _copy_font_if_missing(source, destination)

    assert destination.read_text() == "new"
    assert shutil.copy is not _copy_font_if_missing
