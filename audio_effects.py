"""Short local casino UI effects, played asynchronously on Windows."""

from pathlib import Path

try:
    import winsound
except ImportError:
    winsound = None


SOUND_DIR = Path(__file__).with_name("audio")


def play_effect(name):
    if winsound is None:
        return
    path = SOUND_DIR / f"{name}.wav"
    if path.exists():
        try:
            winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC)
        except RuntimeError:
            pass


if __name__ == "__main__":
    print("Audio files are shipped in the audio folder.")
