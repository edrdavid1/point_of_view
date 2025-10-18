import threading
import queue
from datetime import datetime
from typing import Optional
import platform

import numpy as np
from faster_whisper import WhisperModel


def _select_device() -> str:
	# Prefer Metal on Apple Silicon, else auto
	machine = platform.machine().lower()
	system = platform.system().lower()
	if system == "darwin" and ("arm" in machine or "aarch" in machine or "apple" in machine):
		return "metal"
	return "auto"


class TranscriberWorker:
	def __init__(self, audio_queue: "queue.Queue[np.ndarray]", transcript_queue: "queue.Queue[tuple[str, str]]", model_size: str = "tiny") -> None:
		self.audio_queue = audio_queue
		self.transcript_queue = transcript_queue
		self.model_size = model_size
		self._stop_evt = threading.Event()
		self._thread: Optional[threading.Thread] = None
		self._model: Optional[WhisperModel] = None

	def start(self) -> None:
		self._stop_evt.clear()
		self._thread = threading.Thread(target=self._run, name="Transcriber", daemon=True)
		self._thread.start()

	def stop(self) -> None:
		self._stop_evt.set()
		if self._thread and self._thread.is_alive():
			self._thread.join(timeout=2.0)
		# Explicitly free model
		self._model = None

	def _init_model(self) -> WhisperModel:
		device = _select_device()
		compute_type = "float16" if device in {"cuda", "metal"} else "int8"
		try:
			return WhisperModel(self.model_size, device=device, compute_type=compute_type)
		except Exception:
			# Fallback to CPU if metal/cuda not available
			return WhisperModel(self.model_size, device="cpu", compute_type="int8")

	def _run(self) -> None:
		self._model = self._init_model()
		assert self._model is not None
		while not self._stop_evt.is_set():
			try:
				audio = self.audio_queue.get(timeout=0.1)
			except queue.Empty:
				continue
			if audio is None:
				continue
			segments, _ = self._model.transcribe(audio=audio, language=None, vad_filter=True)
			collected = []
			for seg in segments:
				collected.append(seg.text.strip())
			if not collected:
				continue
			text = " ".join(collected).strip()
			ts = datetime.now().strftime("%H:%M:%S")
			try:
				self.transcript_queue.put((ts, text), timeout=0.1)
			except queue.Full:
				pass

