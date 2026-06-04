# 🚗 ADAS — Intelligent Driver Fatigue Detection System

Real-time driver drowsiness detection system using Computer Vision,
MediaPipe Face Mesh, and Arduino.

## 🔍 Features
- 👁️ Eye closure detection (EAR < 0.22)
- 🙆 Head inclination detection (Roll / Pitch / Yaw)
- 🚨 3-level alert system (OK / Alert / Danger)
- 🔴 Arduino hardware alerts (LED + Servo motor)
- 📊 Real-time web dashboard
- 📝 Event logging with timestamp

## 🛠️ Tech Stack
- Python 3.10
- OpenCV 4.13
- MediaPipe 0.10.9
- Flask
- Arduino Uno
- WSL2 Ubuntu 22.04

## 🚀 Installation
```bash
git clone https://github.com/TON_USERNAME/adas-fatigue-detection.git
cd adas-fatigue-detection
python -m venv adas_env
source adas_env/bin/activate
pip install opencv-python mediapipe numpy pygame flask pyserial
```

## ▶️ Usage
```bash
python dashboard.py
```
Open http://localhost:5000 in your browser.

## 📐 How it works
The system analyzes 468 facial landmarks via MediaPipe Face Mesh:
- **EAR** (Eye Aspect Ratio) — detects eye closure
- **solvePnP** — estimates head pose in 3D (Roll, Pitch, Yaw)
- **Arduino** — triggers LED + servo motor on danger

## 👤 Author
Salim — ADAS Project
