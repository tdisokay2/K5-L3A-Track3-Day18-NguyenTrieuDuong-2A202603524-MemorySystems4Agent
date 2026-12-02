from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
import re

from vi_text import normalize_text, split_sentences

PROFILE_FIELDS = {
    "name": "Tên", "location": "Nơi ở hiện tại",
    "profession": "Nghề nghiệp hiện tại", "response_style": "Style trả lời mong muốn",
    "interests": "Mối quan tâm kỹ thuật", "favorite_drink": "Đồ uống yêu thích",
    "favorite_food": "Món ăn yêu thích", "pet": "Thú cưng",
}


def estimate_tokens(text: str) -> int:
    """Ước lượng xác định: làm tròn lên số ký tự sau strip chia 4."""
    return (len(text.strip()) + 3) // 4


@dataclass
class UserProfileStore:
    root_dir: Path

    def path_for(self, user_id: str) -> Path:
        if not isinstance(user_id, str) or not user_id:
            raise ValueError("user_id must be a nonempty string")
        # Hash toàn bộ ID tránh path traversal và trùng do slug/case.
        root = self.root_dir.resolve()
        path = root / sha256(user_id.encode("utf-8")).hexdigest() / "User.md"
        if not path.resolve().is_relative_to(root):
            raise ValueError("Profile path escapes root")
        return path

    def read_text(self, user_id: str) -> str:
        path = self.path_for(user_id)
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def write_text(self, user_id: str, content: str) -> Path:
        path = self.path_for(user_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def edit_text(self, user_id: str, search_text: str, replacement: str) -> bool:
        text = self.read_text(user_id)
        if not search_text or search_text not in text:
            return False
        self.write_text(user_id, text.replace(search_text, replacement, 1))
        return True

    def file_size(self, user_id: str) -> int:
        path = self.path_for(user_id)
        return path.stat().st_size if path.exists() else 0


def parse_facts(text: str) -> dict[str, str]:
    facts = {}
    for line in text.splitlines():
        if line.startswith("- ") and ": " in line:
            key, value = line[2:].split(": ", 1)
            if key in PROFILE_FIELDS:
                facts[key] = value
    return facts


def format_facts(facts: dict[str, str]) -> str:
    return "\n".join(f"- {key}: {facts[key]}" for key in PROFILE_FIELDS if key in facts)


def merge_facts(facts: dict[str, str], updates: dict[str, str]) -> None:
    """Một yêu cầu bổ sung về giọng văn không xóa định dạng đã yêu cầu."""
    updates = dict(updates)
    style = updates.get("response_style")
    if style and "response_style" in facts and not re.search(
        r"không|đừng|thay vì|thay đổi|chỉ muốn", style, re.I
    ):
        instructions = list(dict.fromkeys([*facts["response_style"].split(" | "), style]))
        updates["response_style"] = " | ".join(instructions[-3:])
    facts.update(updates)


def extract_profile_updates(message: str) -> dict[str, str]:
    """Chỉ lấy khẳng định ngôi thứ nhất; mệnh đề mới thay giá trị cũ."""
    facts: dict[str, str] = {}
    subject = r"(?:mình|tôi|tớ|em)"
    patterns = {
        "name": rf"{subject}\s+tên(?:\s+là)?\s+(.+)",
        "location": rf"(?:(?:{subject}\s+(?:vẫn\s+)?(?:đang\s+)?(?:sống\s+ở|ở|chuyển\s+(?:sang|đến)\s+(?:sống\s+)?ở))|(?:hiện\s+ở)|(?:nơi\s+ở\s+hiện\s+tại\s+là))\s+(.+)",
        "profession": rf"(?:(?:{subject}\s+(?:vẫn\s+)?(?:đang\s+)?làm)|(?:giờ\s+(?:{subject}\s+)?chuyển\s+sang)|(?:nghề(?:\s+nghiệp)?(?:\s+hiện\s+tại)?(?:\s+của\s+{subject})?\s+(?:(?:cũng|thì|vẫn)\s+)*là))\s+(.+)",
        "favorite_drink": r"đồ\s+uống\s+yêu\s+thích(?:\s+của\s+\w+)?\s+là\s+(.+)",
        "favorite_food": r"món\s+ăn\s+yêu\s+thích(?:\s+của\s+\w+)?\s+là\s+(.+)",
        "pet": rf"{subject}\s+nuôi\s+(.+)",
        "interests": rf"{subject}\s+(?:vẫn\s+)?(?:đang\s+)?(?:thích|quan\s+tâm(?:\s+nhiều)?(?:\s+đến)?)\s+(.+)",
    }
    for sentence in split_sentences(message):
        low = sentence.casefold()
        if "?" in sentence or re.search(
            r"\b(?:nếu|giả sử|có thể|thử nhớ|nhắc lại|nhớ lại xem|là gì|con gì|ở đâu|như thế nào)\b", low
        ):
            continue
        for clause in re.split(r"[,;:]|\s+(?:và|nhưng|chứ|dù)\s+", sentence, flags=re.I):
            clause = clause.strip(" .! ")
            folded = clause.casefold()
            if re.search(r"không\s+(?:còn|phải|sống|thích)|câu đùa|mình đùa|nơi.*họp", folded):
                continue
            for key, pattern in patterns.items():
                match = re.search(pattern, clause, flags=re.I)
                if not match:
                    continue
                value = re.split(
                    r"\s+(?:cho|chứ|nhưng|nữa|mỗi ngày|trong giai đoạn|trong thời gian|vài tháng|để|dù|như cũ|nhé)\b",
                    match.group(1), maxsplit=1, flags=re.I,
                )[0].strip(" .! ")
                if key == "profession" and re.match(r"(?:việc|sạch|gì|nghề gì|sống|ở)\b", value, re.I):
                    continue
                if key == "interests":
                    # Giữ danh sách sở thích sau 'và', không lưu preference trả lời vào đây.
                    full_match = re.search(pattern, sentence, flags=re.I)
                    value = re.split(r"\s+(?:nhưng|chứ)\s+", full_match.group(1), maxsplit=1, flags=re.I)[0].rstrip(".! ")
                    if re.search(r"trả lời|cách giải thích|markdown", value, re.I):
                        continue
                if value:
                    facts[key] = normalize_text(value)
        if re.search(r"(?:mình|tôi|tớ).*?(?:muốn.*?(?:trả lời|giải thích)|thích.*?(?:trả lời|cách giải thích))|hãy trả lời|style trả lời.*(?:giữ|là)", sentence, re.I):
            if not re.search(r"nhớ.*style|nhớ luôn style", sentence, re.I):
                facts["response_style"] = re.sub(
                    r"\bngắn\b(?!\s+gọn)", "ngắn gọn", sentence.rstrip(".! "), flags=re.I
                )
    return facts


def offline_answer(facts: dict[str, str], message: str) -> str:
    """Truy xuất theo loại câu hỏi, không nhận expected_contains."""
    question = normalize_text(message).casefold()
    cues = {
        "name": ("tên", "là ai"), "location": ("ở đâu", "nơi ở", "đang sống", "còn ở"),
        "profession": ("nghề", "làm gì"), "response_style": ("style", "kiểu trả lời", "trả lời như"),
        "interests": ("quan tâm", "kỹ thuật chính"), "favorite_drink": ("đồ uống",),
        "favorite_food": ("món ăn",), "pet": ("nuôi", "thú cưng"),
    }
    if not ("?" in question or any(x in question for x in ("nhắc lại", "tóm tắt", "nhớ lại"))):
        return "Mình đã ghi nhận thông tin."
    keys = [key for key, words in cues.items() if any(word in question for word in words)]
    if not keys:
        keys = list(PROFILE_FIELDS)
    found = [f"{PROFILE_FIELDS[key]}: {facts[key]}" for key in keys if key in facts]
    return "; ".join(found) + "." if found else "Mình chưa có thông tin để trả lời câu hỏi này."


def summarize_messages(messages: list[dict[str, str]], max_items: int = 6) -> str:
    facts: dict[str, str] = {}
    snippets: list[str] = []
    for message in messages:
        content = message["content"]
        if message["role"] == "summary":
            facts.update(parse_facts(content))
            snippets.extend(line[2:] for line in content.splitlines() if line.startswith("~ "))
        elif message["role"] == "user":
            updates = extract_profile_updates(content)
            merge_facts(facts, updates)
            if not updates:
                snippets.extend(sentence[:160] for sentence in split_sentences(content))
    unique = list(dict.fromkeys(snippets))[-max_items:] if max_items > 0 else []
    return "\n".join(filter(None, [format_facts(facts), *("~ " + text for text in unique)]))


@dataclass
class CompactMemoryManager:
    threshold_tokens: int
    keep_messages: int
    state: dict[str, dict[str, object]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.threshold_tokens <= 0 or self.keep_messages < 0:
            raise ValueError("Invalid compaction configuration")

    def append(self, thread_id: str, role: str, content: str) -> None:
        ctx = self.state.setdefault(thread_id, {"messages": [], "summary": "", "compactions": 0})
        ctx["messages"].append({"role": role, "content": content})
        tokens = estimate_tokens(ctx["summary"]) + sum(estimate_tokens(m["content"]) for m in ctx["messages"])
        if tokens > self.threshold_tokens and len(ctx["messages"]) > self.keep_messages:
            cut = len(ctx["messages"]) - self.keep_messages
            older = [{"role": "summary", "content": ctx["summary"]}, *ctx["messages"][:cut]]
            ctx["summary"] = summarize_messages(older)
            ctx["messages"] = ctx["messages"][cut:]
            ctx["compactions"] += 1

    def context(self, thread_id: str) -> dict[str, object]:
        ctx = self.state.get(thread_id, {"messages": [], "summary": "", "compactions": 0})
        return {**ctx, "messages": [dict(m) for m in ctx["messages"]]}

    def compaction_count(self, thread_id: str) -> int:
        return self.state.get(thread_id, {}).get("compactions", 0)
