"""Tests for the offline demo in app/bot.py: no Telegram, no Gemini, no network."""

import asyncio
import io
from pathlib import Path
from typing import Any

import bot
import pytest

RECORDING = Path(__file__).parent / "fixtures" / "gemini_plan.txt"


class FakeStdin(io.StringIO):
    def __init__(self, text: str, tty: bool) -> None:
        super().__init__(text)
        self.tty = tty

    def isatty(self) -> bool:
        return self.tty


def test_the_recorded_answer_is_used_for_the_recorded_plan() -> None:
    answer = bot.demo_gemini("Go to the store,  buy milk, walk the dog", RECORDING)
    tasks = asyncio.run(bot.get_mindmap_tasks_from_gemini("ignored", ask_gemini=answer))
    assert tasks == [("go to the store", "Go to Store"), ("buy milk", "Buy Milk"), ("walk the dog", "Walk Dog")]


def test_any_other_plan_is_split_offline(tmp_path: Path) -> None:
    for recording in (RECORDING, tmp_path / "missing.txt"):
        answer = bot.demo_gemini("water the plants\ncall a plumber about the sink", recording)
        tasks = asyncio.run(bot.get_mindmap_tasks_from_gemini("ignored", ask_gemini=answer))
        assert tasks == [("water the plants", "Water Plants"), ("call a plumber about the sink", "Call Plumber About")]


def test_demo_without_dot_prints_the_chain_and_writes_the_dot_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(bot.shutil, "which", lambda name: None)
    assert bot.run_demo(bot.DEMO_SAMPLE, tmp_path / "out", RECORDING) == 0
    out = capsys.readouterr().out
    assert "Chain: Go to Store -> Buy Milk -> Walk Dog" in out and "no PNG" in out
    source = (tmp_path / "out" / "mindmap.dot").read_text(encoding="utf-8")
    assert 'label="Buy Milk"' in source and "1 -> 2" in source


def test_demo_with_dot_renders_the_png(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(bot.shutil, "which", lambda name: "/bin/dot")
    rendered: list = []

    def render(self: Any, filename: str, format: str, cleanup: bool) -> str:
        rendered.append((filename, format, cleanup))
        return f"{filename}.{format}"

    monkeypatch.setattr(bot.graphviz.Digraph, "render", render)
    assert bot.run_demo("buy milk", tmp_path, RECORDING) == 0
    assert rendered == [(str(tmp_path / "mindmap"), "png", True)]


def test_demo_with_an_empty_plan_finds_no_tasks(tmp_path: Path) -> None:
    assert bot.run_demo(" , ", tmp_path, RECORDING) == 1
    assert not (tmp_path / "mindmap.dot").exists()


def test_cli_picks_the_demo_text_from_arguments_stdin_or_the_sample(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list = []
    monkeypatch.setattr(bot, "run_demo", lambda text: seen.append(text) or 0)
    monkeypatch.delenv("MINDMAP_AI_DEMO", raising=False)
    assert bot.cli(["--demo", "buy milk,", "walk the dog"], FakeStdin("", tty=True)) == 0
    assert bot.cli(["--demo"], FakeStdin("feed the cat\n", tty=False)) == 0
    assert bot.cli(["--demo"], FakeStdin("", tty=True)) == 0
    monkeypatch.setenv("MINDMAP_AI_DEMO", "1")
    assert bot.cli([], FakeStdin("", tty=True)) == 0
    assert seen == ["buy milk, walk the dog", "feed the cat", bot.DEMO_SAMPLE, bot.DEMO_SAMPLE]


def test_cli_without_the_demo_flag_starts_the_bot(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("MINDMAP_AI_DEMO", raising=False)
    monkeypatch.setattr(bot, "default_log_dir", lambda: tmp_path)
    monkeypatch.setattr(bot, "configure_logging", lambda log_dir: log_dir / "session.log")
    monkeypatch.setattr(bot, "run_forever", lambda: 7)
    monkeypatch.setattr(bot, "run_demo", lambda text: pytest.fail("the demo must not run"))
    assert bot.cli([]) == 7
