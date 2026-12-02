from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
import json
import unicodedata

from agent_advanced import AdvancedAgent
from agent_baseline import BaselineAgent
from config import load_config


@dataclass
class BenchmarkRow:
    agent_name: str
    agent_tokens_only: int
    prompt_tokens_processed: int
    recall_score: float
    response_quality: float
    memory_growth_bytes: int
    compactions: int


def load_conversations(path: Path) -> list[dict[str, Any]]:
    return json.loads(path.read_text(encoding="utf-8"))


def recall_points(answer: str, expected: list[str]) -> float:
    normalized = unicodedata.normalize("NFC", answer).casefold()
    hits = sum(unicodedata.normalize("NFC", item).casefold() in normalized for item in expected)
    if not expected or not hits:
        return 0.0
    return 1.0 if hits == len(expected) else 0.5


def heuristic_quality(answer: str, expected: list[str]) -> float:
    """Quality = 5 x recall, chỉ chấm độ phủ chuỗi kỳ vọng."""
    return 5.0 * recall_points(answer, expected)


def run_agent_benchmark(agent_name: str, agent, conversations: list[dict[str, Any]], config) -> BenchmarkRow:
    users = {conversation["user_id"] for conversation in conversations}
    before = sum(agent.memory_file_size(user) for user in users)
    threads = []
    recalls = []
    qualities = []
    for index, conversation in enumerate(conversations):
        user = conversation["user_id"]
        thread = f"train-{index}"
        threads.append(thread)
        for turn in conversation["turns"]:
            agent.reply(user, thread, turn)
        for number, item in enumerate(conversation["recall_questions"]):
            thread = f"recall-{index}-{number}"
            threads.append(thread)
            answer = agent.reply(user, thread, item["question"])["response"]
            recalls.append(recall_points(answer, item["expected_contains"]))
            qualities.append(heuristic_quality(answer, item["expected_contains"]))
    return BenchmarkRow(
        agent_name,
        sum(agent.token_usage(thread) for thread in threads),
        sum(agent.prompt_token_usage(thread) for thread in threads),
        sum(recalls) / len(recalls) if recalls else 0.0,
        sum(qualities) / len(qualities) if qualities else 0.0,
        sum(agent.memory_file_size(user) for user in users) - before,
        sum(agent.compaction_count(thread) for thread in threads),
    )


def format_rows(rows: list[BenchmarkRow]) -> str:
    header = "| Agent | Agent tokens only | Prompt tokens processed | Cross-session recall | Response quality | Memory growth (bytes) | Compactions |"
    lines = [header, "|---|---:|---:|---:|---:|---:|---:|"]
    for row in rows:
        lines.append(
            f"| {row.agent_name} | {row.agent_tokens_only} | {row.prompt_tokens_processed} | "
            f"{row.recall_score:.4f} | {row.response_quality:.4f} | {row.memory_growth_bytes} | {row.compactions} |"
        )
    return "\n".join(lines)


def main() -> None:
    root = Path(__file__).resolve().parents[2]
    # load_config cũng tạo state_dir, nên đặt root cấu hình trong thư mục tạm.
    with TemporaryDirectory(prefix="memory-lab-") as temporary:
        config = replace(load_config(Path(temporary)), base_dir=root, data_dir=root / "lab/raw-data")
        suites = (
            ("Standard benchmark", "conversations.json"),
            ("Long-context stress benchmark", "advanced_long_context.json"),
        )
        for index, (title, filename) in enumerate(suites):
            conversations = load_conversations(config.data_dir / filename)
            rows = []
            for name, agent_class in (("Baseline", BaselineAgent), ("Advanced", AdvancedAgent)):
                suite_config = replace(config, state_dir=Path(temporary) / str(index) / name)
                agent = agent_class(suite_config, force_offline=True)
                rows.append(run_agent_benchmark(name, agent, conversations, suite_config))
            print(title)
            print(format_rows(rows))
            print()


if __name__ == "__main__":
    main()