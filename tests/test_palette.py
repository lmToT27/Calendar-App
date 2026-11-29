from cal.core.commands import Command, CommandRegistry
from cal.ui.palette import PaletteState, highlighted_segments


def make_registry() -> CommandRegistry:
    registry = CommandRegistry()
    registry.register(Command("event.new", "Thêm event", lambda: None, ("N",)))
    registry.register(Command("event.edit", "Sửa event", lambda: None, ("E",)))
    registry.register(Command("event.delete", "Xóa event", lambda: None, ("Delete",)))
    registry.register(Command("nav.today", "Đi đến hôm nay", lambda: None, ("T",)))
    return registry


def test_palette_state_starts_with_registered_commands() -> None:
    state = PaletteState(make_registry())
    assert [hit.command.id for hit in state.hits] == [
        "event.new", "event.edit", "event.delete", "nav.today",
    ]
    assert state.selected is not None
    assert state.selected.command.id == "event.new"


def test_query_filters_and_resets_selection() -> None:
    state = PaletteState(make_registry())
    state.move(2)
    state.update_query("sua")
    assert [hit.command.id for hit in state.hits] == ["event.edit"]
    assert state.selected_index == 0


def test_selection_wraps_in_both_directions() -> None:
    state = PaletteState(make_registry())
    selected = state.move(-1)
    assert selected is not None and selected.command.id == "nav.today"
    selected = state.move(1)
    assert selected is not None and selected.command.id == "event.new"


def test_empty_result_has_no_selection() -> None:
    state = PaletteState(make_registry())
    state.update_query("khong co lenh nay")
    assert state.hits == []
    assert state.selected is None
    assert state.move(1) is None
    assert state.select(0) is None


def test_state_honours_result_limit() -> None:
    state = PaletteState(make_registry(), limit=2)
    assert len(state.hits) == 2


def test_state_can_hide_palette_open_command() -> None:
    registry = make_registry()
    registry.register(Command(
        "app.palette", "Mở Command Palette", lambda: None, ("Ctrl+Shift+P",)))
    state = PaletteState(
        registry,
        limit=4,
        excluded_ids=frozenset({"app.palette"}),
    )
    assert len(state.hits) == 4
    assert "app.palette" not in {hit.command.id for hit in state.hits}
    state.update_query("command palette")
    assert state.hits == []


def test_highlighted_segments_keeps_title_and_marks_matches() -> None:
    segments = highlighted_segments("Command Palette", [0, 1, 8, 9, 99, -1])
    assert segments == [
        ("Co", True),
        ("mmand ", False),
        ("Pa", True),
        ("lette", False),
    ]
    assert "".join(text for text, _matched in segments) == "Command Palette"


def test_highlighted_segments_without_matches() -> None:
    assert highlighted_segments("Thoát CAL", []) == [("Thoát CAL", False)]
