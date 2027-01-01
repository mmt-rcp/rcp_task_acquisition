import numpy as np
import sounddevice as sd


def play_wave(frequency: float, duration: float, sample_rate: float, volume: float = 0.75):
    # sample_rate = 44100
    # duration = 0.5  # seconds
    # frequency = 440  # Hz (A4 note)

    t = np.linspace(0, duration, int(sample_rate * duration), endpoint=False)
    wave = 0.5 * np.sin(2 * np.pi * frequency * t)

    sd.play(wave * volume, sample_rate)
    sd.wait()


if __name__ == "__main__":
    play_wave(790, 1, 44100, 0.5)
