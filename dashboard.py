import cv2
import mediapipe as mp
import numpy as np
import serial
import time
import json
from flask import Flask, Response, jsonify
from logger import init_logger, log_event, get_logs
from sound_alert import play_alert
from datetime import datetime

app = Flask(__name__)

# ── Arduino ────────────────────────────────────────
try:
    arduino = serial.Serial('/dev/ttyUSB0', 9600, timeout=1)
    time.sleep(2)
    ARDUINO_OK = True
    print("✅ Arduino connecté !")
except:
    ARDUINO_OK = False
    print("⚠️  Arduino non connecté")

# ── MediaPipe ──────────────────────────────────────
mp_face_mesh = mp.solutions.face_mesh
face_mesh = mp_face_mesh.FaceMesh(
    max_num_faces=1,
    refine_landmarks=True,
    min_detection_confidence=0.5,
    min_tracking_confidence=0.5
)

# ── Caméra ─────────────────────────────────────────
cap = cv2.VideoCapture("/dev/video0", cv2.CAP_V4L2)
cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*'MJPG'))
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
cap.set(cv2.CAP_PROP_FPS, 30)

# ── Landmarks ──────────────────────────────────────
LEFT_EYE  = [362, 385, 387, 263, 373, 380]
RIGHT_EYE = [33,  160, 158, 133, 153, 144]

# ── Seuils ─────────────────────────────────────────
EAR_THRESHOLD   = 0.20
EAR_FRAMES      = 10
ROLL_THRESHOLD  = 20
PITCH_THRESHOLD = 15
HEAD_FRAMES     = 10

# ── État global ────────────────────────────────────
state = {
    "niveau": 0,
    "message": "Conducteur éveillé",
    "ear": 0.0,
    "roll": 0.0,
    "pitch": 0.0,
    "yaw": 0.0,
    "ear_counter": 0,
    "head_counter": 0,
    "arduino": ARDUINO_OK,
    "session_start": datetime.now().strftime("%H:%M:%S"),
    "total_alertes": 0,
    "total_dangers": 0,
}

ear_counter  = 0
head_counter = 0
last_log_time = 0

init_logger()

def calculate_ear(landmarks, eye_indices, w, h):
    pts = [(int(landmarks[i].x * w), int(landmarks[i].y * h)) for i in eye_indices]
    A = np.linalg.norm(np.array(pts[1]) - np.array(pts[5]))
    B = np.linalg.norm(np.array(pts[2]) - np.array(pts[4]))
    C = np.linalg.norm(np.array(pts[0]) - np.array(pts[3]))
    return (A + B) / (2.0 * C)

def calculate_head_pose(landmarks, w, h):
    image_points = np.array([
        (landmarks[1].x * w,   landmarks[1].y * h),
        (landmarks[152].x * w, landmarks[152].y * h),
        (landmarks[263].x * w, landmarks[263].y * h),
        (landmarks[33].x * w,  landmarks[33].y * h),
        (landmarks[287].x * w, landmarks[287].y * h),
        (landmarks[57].x * w,  landmarks[57].y * h),
    ], dtype="double")
    model_points = np.array([
        (0.0, 0.0, 0.0), (0.0, -330.0, -65.0),
        (-225.0, 170.0, -135.0), (225.0, 170.0, -135.0),
        (-150.0, -150.0, -125.0), (150.0, -150.0, -125.0),
    ])
    focal_length  = w
    camera_matrix = np.array([
        [focal_length, 0, w/2],
        [0, focal_length, h/2],
        [0, 0, 1]
    ], dtype="double")
    success, rotation_vec, _ = cv2.solvePnP(
        model_points, image_points, camera_matrix, np.zeros((4,1)),
        flags=cv2.SOLVEPNP_ITERATIVE
    )
    if not success:
        return None, None, None
    rotation_mat, _ = cv2.Rodrigues(rotation_vec)
    angles, _, _, _, _, _ = cv2.RQDecomp3x3(rotation_mat)
    return angles[0], angles[1], angles[2]

def generate():
    global ear_counter, head_counter, last_log_time

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        h, w = frame.shape[:2]
        results = face_mesh.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))

        ear_alert  = False
        head_alert = False
        ear_avg    = 0.0
        pitch = yaw = roll = 0.0

        if results.multi_face_landmarks:
            landmarks = results.multi_face_landmarks[0].landmark

            # EAR
            ear_avg = (calculate_ear(landmarks, LEFT_EYE,  w, h) +
                       calculate_ear(landmarks, RIGHT_EYE, w, h)) / 2.0
            if ear_avg < EAR_THRESHOLD:
                ear_counter += 1
                if ear_counter >= EAR_FRAMES:
                    ear_alert = True
            else:
                ear_counter = 0

            # Pose tête
            pitch, yaw, roll = calculate_head_pose(landmarks, w, h)
            if pitch is not None:
                if abs(roll) > ROLL_THRESHOLD or pitch < -PITCH_THRESHOLD:
                    head_counter += 1
                    if head_counter >= HEAD_FRAMES:
                        head_alert = True
                else:
                    head_counter = 0

        # Déterminer niveau
        head_down = head_alert
        if head_down and ear_alert:
            niveau = 2
            msg    = "DANGER - SOMNOLENCE SEVERE"
            color  = (0, 0, 255)
            bg     = (0, 0, 150)
            state["total_dangers"] += 1
            if ARDUINO_OK: arduino.write(b'2')
        elif ear_alert:
            niveau = 1
            msg    = "ALERTE - Yeux fermes"
            color  = (0, 140, 255)
            bg     = (0, 0, 80)
            state["total_alertes"] += 1
            if ARDUINO_OK: arduino.write(b'1')
        else:
            niveau = 0
            msg    = "Conducteur eveille"
            color  = (0, 255, 0)
            bg     = (0, 60, 0)
            if ARDUINO_OK: arduino.write(b'0')
        # Son
        play_alert(niveau)

        # Log toutes les 5 secondes si alerte
        now = time.time()
        if niveau > 0 and now - last_log_time > 5:
            log_event(niveau, ear_avg,
                      roll  if roll  is not None else 0,
                      pitch if pitch is not None else 0,
                      yaw   if yaw   is not None else 0)
            last_log_time = now

        # Mettre à jour état global
        state.update({
            "niveau": niveau, "message": msg,
            "ear": round(ear_avg, 3),
            "roll":  round(roll  if roll  is not None else 0, 1),
            "pitch": round(pitch if pitch is not None else 0, 1),
            "yaw":   round(yaw   if yaw   is not None else 0, 1),
            "ear_counter":  ear_counter,
            "head_counter": head_counter,
        })

        # Affichage vidéo
        cv2.rectangle(frame, (0, 0), (w, 55), bg, -1)
        cv2.putText(frame, msg, (20, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)
        cv2.putText(frame, f"EAR:{ear_avg:.2f} Roll:{roll:.1f} Pitch:{pitch:.1f}",
                    (20, 80), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255,255,0), 1)

        _, buffer = cv2.imencode('.jpg', frame)
        yield (b'--frame\r\nContent-Type: image/jpeg\r\n\r\n'
               + buffer.tobytes() + b'\r\n')

@app.route('/video')
def video():
    return Response(generate(), mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/api/state')
def api_state():
    return jsonify(state)

@app.route('/api/logs')
def api_logs():
    return jsonify(get_logs(50))

@app.route('/')
def index():
    return open('dashboard.html').read()

if __name__ == '__main__':
    print("✅ Dashboard : http://localhost:5000")
    app.run(host='0.0.0.0', port=5000, threaded=True)
