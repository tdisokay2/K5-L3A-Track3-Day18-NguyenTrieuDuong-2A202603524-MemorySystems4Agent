from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import unicodedata
import pytest

from agent_advanced import AdvancedAgent
from agent_baseline import BaselineAgent
from config import load_config
from memory_store import CompactMemoryManager, UserProfileStore, estimate_tokens


def make_config(tmp_path: Path):
    return replace(load_config(tmp_path), state_dir=tmp_path / "state", compact_threshold_tokens=100, compact_keep_messages=2)


def test_user_markdown_read_write_edit(tmp_path: Path) -> None:
    store = UserProfileStore(tmp_path / "profiles")
    assert store.read_text("new") == ""
    path = store.write_text("A", "Quy Nhơn và Quy Nhơn")
    store.write_text("a", "Bến Tre")
    assert path.name == "User.md"
    assert store.edit_text("A", "Quy Nhơn", "Đà Lạt")
    assert not store.edit_text("A", "không tồn tại", "x")
    assert UserProfileStore(store.root_dir).read_text("A") == "Đà Lạt và Quy Nhơn"
    assert store.read_text("a") == "Bến Tre"
    assert store.file_size("A") == len("Đà Lạt và Quy Nhơn".encode("utf-8"))
    assert store.path_for("../../escape").resolve().is_relative_to(store.root_dir.resolve())


def test_compact_trigger(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    manager = CompactMemoryManager(config.compact_threshold_tokens, config.compact_keep_messages)
    manager.append("one", "user", "Tôi tên là Mai Chi.")
    messages = ["Bối cảnh thiết kế hệ thống " * 40 + str(index) for index in range(12)]
    for message in messages:
        manager.append("one", "user", message)
    context = manager.context("one")
    assert context["messages"] == [{"role": "user", "content": text} for text in messages[-2:]]
    assert "Mai Chi" in context["summary"]
    assert manager.compaction_count("one") > 1
    assert manager.compaction_count("two") == 0
    assert estimate_tokens(context["summary"]) < sum(estimate_tokens(text) for text in messages[:-2])


def test_cross_session_recall(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    baseline = BaselineAgent(config, force_offline=True)
    advanced = AdvancedAgent(config, force_offline=True)
    for agent in (baseline, advanced):
        agent.reply("chi", "learn", "Tôi tên là Mai Chi. Tôi đang sống ở Quy Nhơn. Tôi làm data engineer.")
        assert "Mai Chi" in agent.reply("chi", "learn", "Tôi tên gì?")["response"]
    assert "Mai Chi" not in baseline.reply("chi", "fresh", "Tôi tên gì?")["response"]
    restarted = AdvancedAgent(config, force_offline=True)
    restarted.reply("chi", "edit", "Tôi không còn ở Quy Nhơn, giờ tôi chuyển sang sống ở Bến Tre.")
    restarted.reply("chi", "edit", "Hải Phòng chỉ là nơi đi họp. Product manager chỉ là câu đùa.")
    restarted.reply("chi", "noise", "Tôi đang sống ở Quy Nhơn phải không?")
    answer = restarted.reply("chi", "fresh", unicodedata.normalize("NFD", "Tên tôi, nơi ở và nghề hiện tại là gì?"))["response"]
    assert all(value in answer for value in ("Mai Chi", "Bến Tre", "data engineer"))
    assert all(value not in answer for value in ("Quy Nhơn", "Hải Phòng", "Product manager"))
    restarted.reply("chi", "edit", "Tôi muốn bạn trả lời ngắn gọn thành bullet.")
    restarted.reply("chi", "edit", "Tôi muốn câu trả lời tự nhiên hơn.")
    style = AdvancedAgent(config, True).reply("chi", "style", "Nhắc lại style trả lời của tôi.")["response"]
    assert all(value in style for value in ("ngắn gọn", "bullet", "tự nhiên"))
    assert "Mai Chi" not in restarted.reply("other", "other", "Tôi tên gì?")["response"]
    with pytest.raises(ValueError):
        restarted.reply("other", "fresh", "Tôi tên gì?")


def test_compact_reduces_prompt_load_on_long_thread(tmp_path: Path) -> None:
    config = make_config(tmp_path)
    baseline = BaselineAgent(config, force_offline=True)
    advanced = AdvancedAgent(config, force_offline=True)
    totals = {baseline: 0, advanced: 0}
    for index in range(30):
        message = "Nội dung trao đổi về kiểm thử và triển khai hệ thống. " * 20 + str(index)
        for agent in (baseline, advanced):
            result = agent.reply("reader", "long", message)
            totals[agent] += estimate_tokens(message) + estimate_tokens(result["response"])
    assert advanced.compaction_count("long") > 0
    assert baseline.compaction_count("long") == 0
    assert 0 < advanced.prompt_token_usage("long") < baseline.prompt_token_usage("long")
    for agent in totals:
        assert agent.token_usage("long") == totals[agent]
        assert agent.prompt_token_usage("unseen") == 0
