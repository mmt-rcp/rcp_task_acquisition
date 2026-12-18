import numpy as np
import sounddevice as sd


def play_wave(sample_rate, duration, frequency, volume=1.0):
    # sample_rate = 44100
    # duration = 0.5  # seconds
    # frequency = 440  # Hz (A4 note)

    t = np.linspace(0, duration, int(sample_rate * duration), endpoint=False)
    wave = 0.5 * np.sin(2 * np.pi * frequency * t)

    sd.play(wave * volume, sample_rate)
    sd.wait()


if __name__ == "__main__":
    play_wave(44100, 1, 790, 0.5)
