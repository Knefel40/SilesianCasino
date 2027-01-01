"""Create the short local UI sound effects shipped with the casino."""

import math
import random
import struct
import wave
from pathlib import Path

RATE = 22050
OUT = Path(__file__).with_name("audio")
RNG = random.Random(211)


def write(name, duration, sample_fn):
    count = int(RATE*duration)
    path = OUT / f"{name}.wav"
    OUT.mkdir(exist_ok=True)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(RATE)
        frames = bytearray()
        for i in range(count):
            value = max(-1.0, min(1.0, sample_fn(i/RATE)))
            frames.extend(struct.pack("<h", int(value*26000)))
        wav.writeframes(frames)


def card(t):
    noise = RNG.uniform(-1, 1)
    sweep = math.sin(2*math.pi*(720+380*t)*t)
    env = max(0, 1-t/.29)
    flick = math.exp(-((t-.025)/.012)**2)*math.sin(2*math.pi*1550*t)
    return env*(.20*noise+.12*sweep)+.18*flick


def chip(t):
    result = 0.0
    for start, freq, gain in [(0.01, 960, .55), (.105, 1420, .38), (.22, 1110, .42), (.34, 1780, .24)]:
        age = t-start
        if age >= 0:
            env = math.exp(-age*24)
            result += gain*env*(math.sin(2*math.pi*freq*age)+.27*math.sin(2*math.pi*freq*2.71*age))
    return result


def wheel(t):
    env = max(0, 1-t/1.9)
    rumble = math.sin(2*math.pi*(74+9*math.sin(t*2))*t)
    swish = RNG.uniform(-1, 1)
    tick_rate = 7-5*min(1, t/1.9)
    tick_phase = (t*tick_rate) % 1
    tick = math.exp(-tick_phase*38) if tick_phase < .22 else 0
    return env*(.15*rumble+.11*swish+.12*tick)


def ball(t):
    result = 0.0
    starts = [.03, .14, .28, .45, .64, .86, 1.1, 1.36]
    for index, start in enumerate(starts):
        age = t-start
        if age >= 0:
            freq = 1750-index*105
            result += .44*math.exp(-age*(29+index*2))*math.sin(2*math.pi*freq*age)
    return result


def win(t):
    tones = [(784, .02, .75), (1047, .07, .60), (1319, .14, .48), (1568, .20, .30)]
    result = 0.0
    for freq, start, gain in tones:
        age = t-start
        if age >= 0:
            env = math.exp(-age*3.1)
            result += gain*env*(math.sin(2*math.pi*freq*age)+.16*math.sin(2*math.pi*freq*2.01*age))
    return result


def reels(t):
    env = max(0, 1-t/1.1)
    sweep = 105+240*t
    hum = math.sin(2*math.pi*sweep*t)+.45*math.sin(2*math.pi*(sweep*1.52)*t)
    pulse = math.sin(2*math.pi*7*t)*.08
    return env*(.18*hum+pulse)


def dice(t):
    result = 0.0
    hits = [
        (0.02, 1480, 0.42, 42),
        (0.09, 1720, 0.36, 46),
        (0.18, 1280, 0.55, 36),  # backboard impact
        (0.24, 1610, 0.44, 40),
        (0.35, 1390, 0.34, 44),
        (0.47, 1520, 0.24, 48),
        (0.58, 1240, 0.16, 52),
    ]
    for start, freq, gain, decay in hits:
        age = t - start
        if age >= 0:
            env = math.exp(-age * decay)
            clack = (
                math.sin(2 * math.pi * freq * age)
                + 0.45 * math.sin(2 * math.pi * (freq * 1.83) * age)
                + 0.22 * RNG.uniform(-1, 1)
            )
            result += gain * env * clack
    return result * 0.65


if __name__ == "__main__":
    write("card", .32, card)
    write("chip", .52, chip)
    write("wheel", 1.9, wheel)
    write("ball", 1.3, ball)
    write("win", 1.55, win)
    write("reels", 1.1, reels)
    write("dice", .72, dice)
    print(f"Created sound effects in {OUT}")
