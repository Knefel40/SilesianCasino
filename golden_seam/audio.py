"""Centralized local sound playback for The Golden Seam."""

from __future__ import annotations

from array import array
from pathlib import Path
import tempfile
import wave

try:
    import winsound
except ImportError:
    winsound = None


class AudioController:
    EFFECT_MAP = {
        "spin": "reels",
        "stop": "chip",
        "win": "win",
        "cascade": "chip",
        "rune": "win",
        "multiplier": "win",
        "scatter": "ball",
        "bonus": "win",
        "retrigger": "win",
        "max_win": "win",
        "big_win": "win",
        "mega_win": "win",
        "legendary_win": "win",
    }

    def __init__(self, effects_volume: int = 75, music_volume: int = 55, muted: bool = False):
        self.effects_dir = Path(__file__).resolve().parent.parent / "audio"
        self.music_path = self.effects_dir / "golden_seam_ambient.wav"
        self.effects_volume = max(0, min(100, int(effects_volume)))
        self.music_volume = max(0, min(100, int(music_volume)))
        self.muted = bool(muted)
        self._scaled_cache: dict[tuple[str, int], Path] = {}
        self.music_available = self.music_path.exists()

    @staticmethod
    def _scale_wav(source: Path, amount: int) -> Path:
        cache_dir = Path(tempfile.gettempdir()) / "silesian_golden_seam_audio"
        cache_dir.mkdir(parents=True, exist_ok=True)
        destination = cache_dir / f"{source.stem}_{amount}.wav"
        if destination.exists():
            return destination
        with wave.open(str(source), "rb") as reader:
            params = reader.getparams()
            frames = reader.readframes(reader.getnframes())
        if params.sampwidth == 2:
            samples = array("h")
            samples.frombytes(frames)
            if samples.itemsize != 2:
                samples.byteswap()
            factor = amount/100
            for index, value in enumerate(samples):
                samples[index] = max(-32768, min(32767, int(value*factor)))
            frames = samples.tobytes()
        with wave.open(str(destination), "wb") as writer:
            writer.setparams(params)
            writer.writeframes(frames)
        return destination

    def set_levels(self, *, effects_volume: int | None = None,
                   music_volume: int | None = None, muted: bool | None = None) -> None:
        if effects_volume is not None:
            self.effects_volume = max(0, min(100, int(effects_volume)))
        if music_volume is not None:
            self.music_volume = max(0, min(100, int(music_volume)))
            if self.music_available and winsound:
                self.start_music()
        if muted is not None:
            self.muted = bool(muted)
            if self.muted:
                self.stop_music()
            elif self.music_available:
                self.start_music()

    def play(self, event: str) -> None:
        if self.muted or self.effects_volume <= 0 or winsound is None:
            return
        name = self.EFFECT_MAP.get(event, event)
        source = self.effects_dir / f"{name}.wav"
        if not source.exists():
            return
        key = (name, self.effects_volume)
        path = self._scaled_cache.get(key)
        if path is None:
            path = self._scale_wav(source, self.effects_volume)
            self._scaled_cache[key] = path
        try:
            winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC)
        except RuntimeError:
            pass

    def start_music(self) -> bool:
        if not self.music_available or self.muted or self.music_volume <= 0 or winsound is None:
            return False
        path = self._scale_wav(self.music_path, self.music_volume)
        try:
            winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_LOOP)
            return True
        except RuntimeError:
            return False

    @staticmethod
    def stop_music() -> None:
        if winsound is not None:
            winsound.PlaySound(None, 0)
