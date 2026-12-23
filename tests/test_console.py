import re

from ultron import console

ANSI = re.compile(r"\x1b\[[0-9;]*m")


def test_blank_messages_print_nothing(capsys):
    console.info("")
    console.info("   \n  ")
    console.ultron(None)
    assert capsys.readouterr().out == ""


def test_lines_have_timestamp_and_tag(capsys):
    console.ok("tier 0 router online", "67 tools")
    out = ANSI.sub("", capsys.readouterr().out)
    assert re.match(r"\d\d:\d\d:\d\d  OK     tier 0 router online", out)
    assert "67 tools" in out


def test_long_text_is_clipped_to_the_terminal(capsys, monkeypatch):
    monkeypatch.setattr(console, "width", lambda: 60)
    console.info("x" * 500)
    assert len(ANSI.sub("", capsys.readouterr().out).rstrip("\n")) <= 60


def test_table_aligns_colored_cells(capsys, monkeypatch):
    monkeypatch.setattr(console, "_color", True)
    console.table("", [("a", console.status_cell("PASS"), "ok"), ("longer name", console.status_cell("FAIL"), "bad")],
                  headers=("Check", "Status", "Detail"))
    rows = [ANSI.sub("", line) for line in capsys.readouterr().out.splitlines()]
    starts = {line.index("ok") if "ok" in line else line.index("bad") for line in rows if line.strip().endswith(("ok", "bad"))}
    assert len(starts) == 1


def test_debug_is_hidden_unless_verbose(capsys, monkeypatch):
    monkeypatch.delenv("ULTRON_VERBOSE", raising=False)
    console.debug("hidden")
    assert capsys.readouterr().out == ""
    monkeypatch.setenv("ULTRON_VERBOSE", "1")
    console.debug("shown")
    assert "shown" in capsys.readouterr().out
