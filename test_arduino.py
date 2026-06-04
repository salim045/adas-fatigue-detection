import serial
import time

try:
    arduino = serial.Serial('/dev/ttyUSB0', 9600, timeout=1)
    time.sleep(2)  # Attendre l'initialisation Arduino
    print("✅ Arduino connecté !")

    print("Test niveau 0 — Eveillé...")
    arduino.write(b'0')
    time.sleep(2)

    print("Test niveau 1 — Alerte LED...")
    arduino.write(b'1')
    time.sleep(2)

    print("Test niveau 2 — Danger LED + Vibration !")
    arduino.write(b'2')
    time.sleep(3)

    print("Retour niveau 0...")
    arduino.write(b'0')
    arduino.close()
    print("✅ Test terminé !")

except Exception as e:
    print(f"❌ Erreur : {e}")
