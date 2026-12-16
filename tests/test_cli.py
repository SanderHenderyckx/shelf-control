"""Additional tests of terminal interactions, using disposable data."""

import sqlite3

import pytest

from shelf_control.cli import run
from shelf_control.database import Database


@pytest.fixture
def db():
    connection = sqlite3.connect(":memory:")
    try:
        yield Database(connection)
    finally:
        connection.close()


def play_menu(db, monkeypatch, *answers):
    replies = iter(answers)
    monkeypatch.setattr("builtins.input", lambda prompt: next(replies))
    run(db)
    assert next(replies, None) is None


def test_detailed_stock_report_follows_search_and_can_show_all(db, monkeypatch, capsys):
    first = db.add_material("MDF 18 mm", "m2", "From the workshop")
    second = db.add_material(" mdf 18 mm ", "m2", "Leftover panel")
    grade = db.add_material("MDF 18 mm vochtwerend", "m2")
    other_unit = db.add_material("MDF 18 mm", "piece")
    wheel = db.add_material("Wheel", "piece", "Spare wheel")
    db.add_stock_entry(first.id, 5, 50)
    db.add_stock_entry(second.id, 3, 24)
    db.record_stock_out(second.id, 1)
    db.add_stock_entry(grade.id, 2)
    db.add_stock_entry(other_unit.id, 9, 18)
    db.add_stock_entry(wheel.id, 1)

    play_menu(db, monkeypatch, "1", "s", "onbekend", "s", " MDF 18 ",
              "mdf", "d", "b", "s", "", "d", "b", "b", "q")
    output = capsys.readouterr().out
    assert "Find material" not in output
    assert "1. Show stock report" in output
    assert "No materials match this search." in output
    assert "Enter D for details, S to search, or B to go back." in output
    before, filtered, unfiltered = output.split("Detailed stock report")
    detail, returned = filtered.split("\nStock report\n", 1)
    full_detail = unfiltered.split("\nStock report\n", 1)[0]
    assert "From the workshop" not in before
    assert "Filter: MDF 18" in returned
    assert "Filter: MDF 18" in detail
    assert "Wheel:" not in detail
    assert "Wheel:" not in returned.split("Type a material name", 1)[0]
    assert "Filter:" not in full_detail
    assert (
        "Total: MDF 18 mm: 7 m2 | price: \u20ac 9,25 per m2\n"
        "  5 m2 | price: \u20ac 10,00 per m2 | Description: From the workshop\n"
        "  2 m2 | price: \u20ac 8,00 per m2 | Description: Leftover panel\n"
    ) in detail
    assert "Total: MDF 18 mm: 9 pieces | price: \u20ac 2,00 per piece\n  9 pieces" in detail
    assert "Total: MDF 18 mm vochtwerend: 2 m2" in detail
    assert "Total: Wheel: 1 piece | price: Unknown\n  1 piece | price: Unknown" in full_detail


def test_search_directly_from_stock_details(db, monkeypatch, capsys):
    db.add_material("MDF", "m2")
    db.add_material("Wheel", "piece")

    play_menu(db, monkeypatch, "1", "d", "x", "S", "wheel", "b", "q")
    output = capsys.readouterr().out
    detail, summary = output.split("Detailed stock report", 1)[1].split("\nStock report\n", 1)
    assert "Enter S to search, B to go back, or M for the main menu." in detail
    assert "Filter: wheel" in summary
    assert any(line.split() == ["Wheel", "0", "pieces", "Unknown"] for line in summary.splitlines())
    assert "MDF:" not in summary


def test_add_stock_retries_material_name(db, monkeypatch, capsys):
    play_menu(db, monkeypatch, "2", "33", "  ", "Schroef 4x40", "1",
              "", "10", "", "q")
    assert capsys.readouterr().out.count("Enter a material name with at least one letter.") == 2
    assert db.get_stock_report() == [("Schroef 4x40", "piece", 10, None)]


def test_project_usage_correction_and_undo(db, monkeypatch, capsys):
    material = db.add_material("Schroeven", "piece")
    db.add_stock_entry(material.id, 100, 25)
    project = db.add_project("Cabinet")
    other = db.add_project("Shelf")
    db.record_stock_out(material.id, 20, project_id=project)
    db.record_stock_out(material.id, 10, project_id=other)
    entry, _, _, _, _, recorded_at = db.get_project_usage(project)[0]

    with pytest.raises(ValueError):
        db.undo_project_usage(other, entry)
    with pytest.raises(ValueError):
        db.correct_project_usage(project, entry, float("inf"))

    play_menu(db, monkeypatch, "6", "1", "2", "1", "1", "102", "n",
              "2", "1", "1", "2", "y", "b", "b", "q")
    output = capsys.readouterr().out
    assert "Warning: stock after this correction will be -12 pieces." in output
    assert "Estimated material cost: \u20ac 0,50" in output
    assert db.get_stock_report() == [("Schroeven", "piece", 88, 0.25)]
    assert db.get_project_usage(project)[0][-2:] == (2, recorded_at)

    play_menu(db, monkeypatch, "6", "1", "2", "1", "2", "", "2", "1", "2", "y",
              "b", "b", "q")
    assert db.get_project_usage(project) == []
    assert db.get_project_cost(other)[1] == 2.50
    assert db.get_stock_report() == [("Schroeven", "piece", 90, 0.25)]


def test_export_offers_another_file_and_keeps_original(db, monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    material = db.add_material("MDF", "m2")
    db.add_stock_entry(material.id, 2, 20)
    old = tmp_path / "stock_report.csv"
    old.write_text("original", encoding="utf-8")
    new = tmp_path / "new report.csv"

    play_menu(db, monkeypatch, "4", "", "n", str(new.with_suffix(".xlsx")),
              str(new.with_suffix("")), "4", "", "", "n", "b", "q")

    assert old.read_text(encoding="utf-8") == "original"
    assert "MDF;m2;2,0;10,00" in new.read_text(encoding="utf-8-sig")
    output = capsys.readouterr().out
    assert "Report saved to:" in output
    assert "Enter y for yes or n for no." in output
    assert "Export cancelled." in output
    assert "4. Export stock summary (CSV)" in output
    assert "Includes all materials, regardless of any search filter." in output
    assert "Enter: save as stock_report.csv in this folder" in output
    assert "Choose a different file name or path." in output
    assert "Use a .csv file name." in output
    assert not new.with_suffix(".xlsx").exists()
    assert "B: back to the main menu" in output



def test_stock_report_waits_before_main_menu_returns(db, monkeypatch, capsys):
    db.add_material("MDF", "m2")
    prompts = []

    def answer(prompt):
        prompts.append(prompt.strip())
        if len(prompts) == 1:
            return "1"
        if len(prompts) == 2:
            output = capsys.readouterr().out
            assert output.count("Shelf Control") == 1
            assert any(line.split() == ["MDF", "0", "m2", "Unknown"] for line in output.splitlines())
            return ""
        if len(prompts) == 3:
            output = capsys.readouterr().out
            assert "Shelf Control" not in output
            assert "Enter D for details, S to search, or B to go back." in output
            return "b"
        return "q"

    monkeypatch.setattr("builtins.input", answer)
    run(db)
    assert prompts == [
        "Choose:",
        "Choose:",
        "Choose:",
        "Choose:",
    ]


def test_cancel_search_from_details_returns_to_details_with_filter(db, monkeypatch, capsys):
    db.add_material("MDF", "m2")
    db.add_material("Wheel", "piece")
    play_menu(db, monkeypatch, "1", "s", "mdf", "d", "s", "b", "b", "b", "q")
    output = capsys.readouterr().out
    _, first_detail, returned_detail = output.split("Detailed stock report")
    assert "B: back to the detailed report without changing the filter" in first_detail
    assert "Filter: mdf" in returned_detail
    assert "Wheel:" not in returned_detail


def test_cancel_new_material_returns_to_search(db, monkeypatch, capsys):
    material = db.add_material("MDF", "m2")
    play_menu(db, monkeypatch, "2", "", "0", "Wood", "b", "b", "q")
    output = capsys.readouterr().out
    assert "B: cancel new material and return to search" in output
    assert db.get_materials() == [material]


def test_cancel_stock_entry_selection_keeps_material_search(db, monkeypatch, capsys):
    db.add_material_with_stock("MDF", "m2", "Panel", 2, 20)
    db.add_material("Wheel", "piece")
    play_menu(db, monkeypatch, "5", "mdf", "1", "1", "b", "b", "b", "q")
    output = capsys.readouterr().out
    assert "Total price: \u20ac 20,00" in output
    assert "B. Back to material selection" in output
    assert "Material results for: mdf" in output
    assert "Wheel" not in output


def test_cancel_new_project_name_returns_to_projects(db, monkeypatch, capsys):
    db.add_project("Shelf")
    play_menu(db, monkeypatch, "6", "0", "b", "1", "b", "b", "q")
    assert "Project: Shelf" in capsys.readouterr().out
    assert len(db.get_projects()) == 1


def test_standalone_usage_allows_enter_to_skip_project(db, monkeypatch, capsys):
    material = db.add_material_with_stock("MDF", "m2", None, 2, 20)
    db.add_project("Shelf")
    play_menu(db, monkeypatch, "3", "mdf", "1", "1", "", "y", "q")
    output = capsys.readouterr().out
    assert "Number: link to that project" in output
    assert "Enter: record without a project" in output
    assert "B: cancel usage" in output
    assert db.get_material_stock_summary(material.id)[0] == 1


def test_windows_prompt_and_error_colors_respect_no_color(monkeypatch, capsys):
    from types import SimpleNamespace
    import shelf_control.cli as cli
    import shelf_control.terminal_style as style

    terminal = SimpleNamespace(isatty=lambda: True)
    windows = SimpleNamespace(name="nt", environ={})
    with monkeypatch.context() as patch:
        patch.setattr(style, "sys", SimpleNamespace(stdout=terminal))
        patch.setattr(style, "os", windows)
        patch.setattr(style, "_enable_windows_colors", lambda: True)
        patch.setattr("builtins.input", lambda prompt: prompt)
        assert cli.ask("Choose: ") == "\033[33mChoose: \033[0m"
        cli.show_error("Invalid choice.")
        cli.heading("Stock report")
        windows.environ["NO_COLOR"] = ""
        cli.heading("Confirm material usage")
        assert cli.ask("Choose: ") == "Choose: "
        windows.environ.clear()
        patch.setattr(style, "_enable_windows_colors", lambda: False)
        assert cli.ask("Choose: ") == "Choose: "
    assert capsys.readouterr().out == ("\033[31mInvalid choice.\033[0m\n"
                                      "\n\033[1mStock report\033[0m\n"
                                      "\nConfirm material usage\n")


def test_rename_material_keeps_stock_and_project_usage(db, monkeypatch, capsys):
    screw = db.add_material_with_stock("Screw", "piece", "For wood", 5, 5)
    project = db.add_project("Shelf")
    db.record_stock_out(screw.id, 2, project_id=project)
    original_entries = db.get_stock_entries(screw.id)

    play_menu(db, monkeypatch, "5", "screw", "1", "2", "Screw 4x4", "y", "q")

    assert "Material renamed: Screw -> Screw 4x4." in capsys.readouterr().out
    assert db.get_material(screw.id).description == "For wood"
    assert db.get_stock_entries(screw.id) == original_entries
    assert db.get_stock_report() == [("Screw 4x4", "piece", 3, 1)]
    assert db.get_project_cost(project) == ([("Screw 4x4", "piece", 2, 1)], 2, 0)


def test_rename_does_not_merge_materials_and_requires_confirmation(db, monkeypatch, capsys):
    screw = db.add_material_with_stock("Screw", "piece", None, 5, 5)
    db.add_material_with_stock("Screw 4x4", "piece", None, 6, 12)
    with pytest.raises(ValueError):
        db.rename_material(screw.id, " screw 4x4 ")
    play_menu(db, monkeypatch, "5", "screw", "1", "2", "123", "Screw 4x4", "", "n", "Screw 4x5", "n", "q")
    output = capsys.readouterr().out
    assert "Combined stock: 11 piece" in output
    assert "Merge cancelled. No changes were saved." in output
    assert "Enter a material name with at least one letter." in output
    assert "Rename cancelled." in output
    assert db.get_material(screw.id).name == "Screw"
    assert len(db.get_stock_report()) == 2


def test_rename_collision_can_merge_without_losing_stock_or_usage(db, monkeypatch, capsys):
    source = db.add_material_with_stock("Screw", "piece", "First purchase", 5, 5)
    target = db.add_material_with_stock("Screw 4x4", "piece", "Second purchase", 50, 15)
    project = db.add_project("Shelf")
    db.record_stock_out(source.id, 2, project_id=project)
    db.record_stock_out(target.id, 1)
    original_usage = db.get_project_usage(project)[0]
    purchases = sorted(db.get_purchase_history(source.id) + db.get_purchase_history(target.id))

    play_menu(db, monkeypatch, "5", "Screw", "1", "2", "Screw 4x4", "y", "q")

    output = capsys.readouterr().out
    assert "Combined stock: 52 piece" in output
    assert "Materials merged into Screw 4x4." in output
    assert [m.id for m in db.get_materials()] == [target.id]
    assert db.get_material(target.id).description == "Second purchase | First purchase"
    assert sorted(db.get_purchase_history(target.id)) == purchases
    assert db.get_project_usage(project) == [
        (original_usage[0], target.id, target.name, target.unit, *original_usage[4:])
    ]
    assert db.get_material_stock_summary(target.id) == (52, pytest.approx(20 / 55), 55)
    assert db.get_project_cost(project)[1] == pytest.approx(2 * 20 / 55)


def test_merge_refuses_different_units(db):
    piece = db.add_material_with_stock("Screw", "piece", None, 5, 5)
    box = db.add_material_with_stock("Screw box", "m2", None, 1, 10)
    with pytest.raises(ValueError, match="same unit"):
        db.merge_materials(piece.id, box.id)
    assert len(db.get_materials()) == 2
    assert db.get_material_stock_summary(piece.id) == (5, 1, 5)


def test_main_menu_shortcut_leaves_detail_and_project_screens(db, monkeypatch, capsys):
    db.add_material("MDF", "m2")
    db.add_project("Shelf")
    play_menu(db, monkeypatch, "1", "d", "m", "6", "1", "M", "q")
    output = capsys.readouterr().out
    assert "Detailed stock report" in output
    assert "  M: main menu" in output
    assert "Project: Shelf" in output
    assert "M. Main menu" in output
    assert output.splitlines().count("Shelf Control") == 3


def test_ctrl_c_exits_cleanly_during_material_search(db, monkeypatch, capsys):
    import main

    answers = iter(("2",))

    class Connection:
        closed = False

        def close(self):
            self.closed = True

    connection = Connection()

    def interrupt_search(prompt):
        answer = next(answers, None)
        if answer is None:
            raise KeyboardInterrupt
        return answer

    monkeypatch.setattr(main, "load_settings", lambda: {"database": "unused.db"})
    monkeypatch.setattr(main, "Database", lambda _: db)
    monkeypatch.setattr(main.sqlite3, "connect", lambda _: connection)
    monkeypatch.setattr("builtins.input", interrupt_search)

    main.main()
    output = capsys.readouterr()
    assert "Q: quit from any screen" in output.out
    assert "Shelf Control closed." in output.out
    assert not output.err
    assert connection.closed


def test_back_in_project_picker_uses_b_and_a_short_prompt(db, monkeypatch, capsys):
    db.add_project("Kruiwagen")
    prompts = []
    replies = iter(("6", "x", "B", "Q"))

    def answer(prompt):
        prompts.append(prompt.strip())
        return next(replies)

    monkeypatch.setattr("builtins.input", answer)
    run(db)
    assert next(replies, None) is None
    assert prompts == [
        "Choose:",
        "Choose:",
        "Choose:",
        "Choose:",
    ]
    output = capsys.readouterr().out
    assert "B. Back" in output
    assert "Enter a number from the list, or B to go back." in output


def test_main_menu_layout_and_stock_report_spacing(db, monkeypatch, capsys):
    db.add_material_with_stock("MDF 18 mm", "m2", None, 2, 20)
    db.add_material("Wheel", "piece")
    play_menu(db, monkeypatch, "1", "b", "q")
    output = capsys.readouterr().out
    assert "\nStock\n  1. Show stock report\n" in output
    assert "\nProjects\n  6. Manage projects\n\nExit\n  Q: quit from any screen\n\n" in output
    assert "\nStock report\n\nMaterial" in output
    lines = output.splitlines()
    heading, mdf, wheel = lines[lines.index("Stock report") + 2:][:3]
    assert "10,00" in mdf and "Unknown" in wheel
    assert heading.index("Unit price") == mdf.index("\u20ac 10,00") == wheel.index("Unknown")


def test_quit_from_price_discards_unfinished_stock_entry_and_keeps_saved_stock(db, monkeypatch, capsys):
    db.add_material_with_stock("Q-board", "piece", None, 5, 5)
    play_menu(db, monkeypatch, "2", "Q-board", "1", "2", " Q ")
    output = capsys.readouterr().out
    assert "Add stock: Q-board" in output
    assert output.splitlines().count("Shelf Control") == 1
    assert "Shelf Control closed." in output
    assert db.get_stock_report() == [("Q-board", "piece", 5, 1)]


def test_quit_from_confirmation_does_not_save_unconfirmed_usage(db, monkeypatch, capsys):
    material = db.add_material_with_stock("MDF", "m2", None, 2, 20)
    project = db.add_project("Shelf")
    play_menu(db, monkeypatch, "6", "1", "1", "", "1", "1", "q")
    output = capsys.readouterr().out
    assert "Shelf Control closed." in output
    assert db.get_project_usage(project) == []
    assert db.get_material_stock_summary(material.id) == (2, 10, 2)


def test_first_purchase_and_another_purchase_without_main_menu(db, monkeypatch, capsys):
    play_menu(db, monkeypatch, "2", '"Q"', "1", "", "2", "2,50",
              "1", '"q"', "1", "3", "", "m", "q")
    output = capsys.readouterr().out
    assert "Add your first material." in output
    assert "Added 2 pieces of Q." in output
    assert output.count("Type a material name or part of it.") == 1
    assert db.get_stock_report() == [("Q", "piece", 5, 1.25)]


def test_usage_confirms_after_accent_insensitive_search(db, monkeypatch, capsys):
    material = db.add_material_with_stock("Ge\u00efmpregneerd hout", "meter", None, 2, 8)
    play_menu(db, monkeypatch, "3", "geimpregneerd", "1", "3,5", "", "", "n", "q")
    output = capsys.readouterr().out
    assert "In stock: 2 meters" in output
    assert "No project" in output and "No projects yet." in output
    assert "Stock: 2 meters -> -1,5 meters" in output
    assert "Estimated cost: \u20ac 14,00" in output
    assert "Enter y for yes or n for no." in output
    assert db.get_material_stock_summary(material.id) == (2, 4, 2)


def test_removing_mistaken_bookings_keeps_project_usage(db, monkeypatch, capsys):
    material = db.add_material_with_stock("MDF", "m2", None, 10, 20)
    db.add_stock_entry(material.id, 100, 300)
    project = db.add_project("Shelf")
    db.record_stock_out(material.id, 2, project_id=project)
    db.record_stock_out(material.id, 3)

    play_menu(db, monkeypatch, "5", "mdf", "1", "3", "1", "1", "5", "y",
              "5", "mdf", "1", "3", "1", "2", "y",
              "5", "mdf", "1", "1", "1", "2", "y", "q")
    output = capsys.readouterr().out
    assert "Usage corrected." in output
    assert "Usage undone." in output
    assert "Purchase undone." in output
    assert db.get_material_stock_summary(material.id) == (8, 2, 10)
    assert db.get_project_cost(project)[1] == 4


def test_empty_records_can_be_edited_and_deleted_but_bookings_are_protected(db):
    empty = db.add_material("Wood", "meter")
    db.set_material_description(empty.id, "Offcuts")
    db.change_material_unit(empty.id, "piece")
    assert db.get_material(empty.id).description == "Offcuts"
    assert db.get_material(empty.id).unit == "piece"
    db.delete_material(empty.id)

    empty_project = db.add_project("Empty")
    db.rename_project(empty_project, "Empty shelf")
    db.set_project_description(empty_project, "In the shed")
    assert db.get_project_description(empty_project) == "In the shed"
    db.delete_project(empty_project)

    material = db.add_material_with_stock("Wood", "meter", None, 4, 8)
    project = db.add_project("Shelf")
    db.record_stock_out(material.id, 1, project_id=project)
    for edit in (lambda: db.delete_material(material.id),
                 lambda: db.change_material_unit(material.id, "piece"),
                 lambda: db.delete_project(project)):
        with pytest.raises(ValueError):
            edit()
    with pytest.raises(ValueError):
        db.undo_standalone_usage(material.id, db.get_project_usage(project)[0][0])
    assert db.get_material_stock_summary(material.id) == (3, 2, 4)
    assert db.get_project_cost(project)[1] == 2


def test_only_empty_stock_skips_export(db, monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    play_menu(db, monkeypatch, "4", "q")
    assert "No materials to export yet." in capsys.readouterr().out
    assert not list(tmp_path.iterdir())

    db.add_material("MDF", "m2")
    play_menu(db, monkeypatch, "4", "", "q")
    assert "MDF;m2;0;" in (tmp_path / "stock_report.csv").read_text(encoding="utf-8-sig")


def test_project_total_rounds_after_adding_usage(db, monkeypatch, capsys):
    material = db.add_material_with_stock("MDF", "m2", None, 4, 0.50)
    separate = db.add_project("Separate bookings")
    together = db.add_project("Single booking")
    db.record_stock_out(material.id, 1, project_id=separate)
    db.record_stock_out(material.id, 1, project_id=separate)
    db.record_stock_out(material.id, 2, project_id=together)
    play_menu(db, monkeypatch, "6", "1", "b", "2", "q")
    output = capsys.readouterr().out
    assert output.count("Estimated material cost: \u20ac 0,25") == 2
