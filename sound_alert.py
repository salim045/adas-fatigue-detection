import pygame
import numpy as np
import time

pygame.mixer.init(frequency=44100, size=-16, channels=1, buffer=512)

def generate_beep(frequency=1000, duration=0.3, volume=0.8):
    sample_rate = 44100
    samples = int(sample_rate * duration)
    t = np.linspace(0, duration, samples, False)
    wave = (np.sin(2 * np.pi * frequency * t) * volume * 32767).astype(np.int16)
    sound = pygame.sndarray.make_sound(wave)
    return sound

# Pré-générer les sons
beep_alerte = generate_beep(frequency=800,  duration=0.3)
beep_danger = generate_beep(frequency=1400, duration=0.5)

last_sound_time = 0

def play_alert(niveau):
    global last_sound_time
    now = time.time()

    if niveau == 1 and now - last_sound_time > 2.0:
        beep_alerte.play()
        last_sound_time = now
    elif niveau == 2 and now - last_sound_time > 1.0:
        beep_danger.play()
        last_sound_time = now
