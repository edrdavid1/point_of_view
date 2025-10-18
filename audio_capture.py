import threading
import queue
from typing import Optional

import numpy as np
import soundcard as sc


class AudioCapture:
	def __init__(self, output_queue: "queue.Queue[np.ndarray]", samplerate: int = 16000, seconds_per_block: float = 5.0, device_name: Optional[str] = None, use_loopback: bool = False) -> None:
		self.output_queue = output_queue
		self.samplerate = int(samplerate)
		self.seconds_per_block = float(seconds_per_block)
		self.device_name = device_name
		self.use_loopback = use_loopback
		self._stop_evt = threading.Event()
		self._thread: Optional[threading.Thread] = None

	def start(self) -> None:
		self._stop_evt.clear()
		self._thread = threading.Thread(target=self._run, name="AudioCapture", daemon=True)
		self._thread.start()

	def stop(self) -> None:
		self._stop_evt.set()
		if self._thread and self._thread.is_alive():
			self._thread.join(timeout=2.0)

	def _find_microphone_by_name(self, name: str) -> Optional[object]:
		for mic in sc.all_microphones():
			if mic.name == name:
				return mic
		return None

	def _auto_pick_blackhole(self) -> Optional[object]:
		candidates = ["BlackHole 2ch", "BlackHole", "BlackHole 16ch"]
		for mic in sc.all_microphones():
			for c in candidates:
				if c in mic.name:
					return mic
		return None

	def _run(self) -> None:
		# Choose input source without relying on CoreAudio loopback (not supported)
		mic = None
		if self.device_name:
			mic = self._find_microphone_by_name(self.device_name)
		if mic is None:
			mic = self._auto_pick_blackhole()
		if mic is None:
			mic = sc.default_microphone()

		frames_per_block = int(self.samplerate * self.seconds_per_block)

		with mic.recorder(samplerate=self.samplerate, channels=2) as rec:
			while not self._stop_evt.is_set():
				data = rec.record(numframes=frames_per_block)
				# Convert to mono float32
				mono = data.mean(axis=1).astype(np.float32, copy=False)
				try:
					self.output_queue.put(mono, timeout=0.1)
				except queue.Full:
					# Drop if downstream is slower
					pass
