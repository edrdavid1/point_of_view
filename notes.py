from typing import List, Tuple


class NotesManager:
	def __init__(self) -> None:
		self._notes: List[Tuple[str, str]] = []

	def add(self, timestamp_str: str, text: str) -> None:
		self._notes.append((timestamp_str, text))

	def clear(self) -> None:
		self._notes.clear()

	def save_to_file(self, path: str) -> None:
		with open(path, "w", encoding="utf-8") as f:
			for ts, text in self._notes:
				f.write(f"[{ts}] {text}\n")

	def combined_text(self) -> str:
		parts: List[str] = []
		for _, text in self._notes:
			if text:
				parts.append(text)
		return " ".join(parts).strip()

