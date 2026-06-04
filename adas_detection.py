import cv2
import mediapipe as mp
import numpy as np
import serial
import time
from flask import Flask, Response

app = Flask(__name__)

# ── Arduino ────────────────────────────────────────
try:
    arduino = serial.Serial('/dev/ttyUSB0', 9600, timeout=1)
    time.sleep(2)
    print("✅ Arduino connecté !")
    ARDUINO_OK = True
except:
    print("⚠️  Arduino non connecté, mode visuel seulement")
    ARDUINO_OK = False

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

# ── Landmarks yeux ─────────────────────────────────
LEFT_EYE  = [362, 385, 387, 263, 373, 380]
RIGHT_EYE = [33,  160, 158, 133, 153, 144]

# ── Seuils ─────────────────────────────────────────
EAR_THRESHOLD   = 0.25
EAR_FRAMES      = 10   # réduit de 15 → 10
ROLL_THRESHOLD  = 20
PITCH_THRESHOLD = 15
HEAD_FRAMES     = 10   # réduit de 15 → 10
# ── Compteurs ──────────────────────────────────────
ear_counter  = 0
head_counter = 0
last_command = '0'

def send_arduino(cmd):
    global last_command
    if ARDUINO_OK and cmd != last_command:
        arduino.write(cmd.encode())
        last_command = cmd

def calculate_ear(landmarks, eye_indices, w, h):
    pts = []
    for i in eye_indices:
        pts.append((int(landmarks[i].x * w), int(landmarks[i].y * h)))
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
        (0.0,    0.0,    0.0),
        (0.0,   -330.0, -65.0),
        (-225.0, 170.0, -135.0),
        (225.0,  170.0, -135.0),
        (-150.0, -150.0, -125.0),
        (150.0,  -150.0, -125.0),
    ])

    focal_length  = w
    camera_matrix = np.array([
        [focal_length, 0, w / 2],
        [0, focal_length, h / 2],
        [0, 0, 1]
    ], dtype="double")

    dist_coeffs = np.zeros((4, 1))
    success, rotation_vec, _ = cv2.solvePnP(
        model_points, image_points, camera_matrix, dist_coeffs,
        flags=cv2.SOLVEPNP_ITERATIVE
    )
    if not success:
        return None, None, None

    rotation_mat, _ = cv2.Rodrigues(rotation_vec)
    angles, _, _, _, _, _ = cv2.RQDecomp3x3(rotation_mat)
    return angles[0], angles[1], angles[2]

def generate():
    global ear_counter, head_counter

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        h, w = frame.shape[:2]
        rgb     = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = face_mesh.process(rgb)

        ear_alert  = False
        head_alert = False
        ear_avg    = 0.0
        pitch = yaw = roll = 0.0

        if results.multi_face_landmarks:
            landmarks = results.multi_face_landmarks[0].landmark

            # ── EAR ──────────────────────────────
            ear_left  = calculate_ear(landmarks, LEFT_EYE,  w, h)
            ear_right = calculate_ear(landmarks, RIGHT_EYE, w, h)
            ear_avg   = (ear_left + ear_right) / 2.0

            if ear_avg < EAR_THRESHOLD:
                ear_counter += 1
                if ear_counter >= EAR_FRAMES:
                    ear_alert = True
            else:
                ear_counter = 0

            # ── POSE TÊTE ─────────────────────────
            pitch, yaw, roll = calculate_head_pose(landmarks, w, h)

            if pitch is not None:
                if abs(roll) > ROLL_THRESHOLD or pitch < -PITCH_THRESHOLD:
                    head_counter += 1
                    if head_counter >= HEAD_FRAMES:
                        head_alert = True
                else:
                    head_counter = 0

                cv2.putText(frame, f"Roll : {roll:.1f}°",  (20, 150),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200, 200, 0), 1)
                cv2.putText(frame, f"Pitch: {pitch:.1f}°", (20, 172),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200, 200, 0), 1)
                cv2.putText(frame, f"Yaw  : {yaw:.1f}°",   (20, 194),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200, 200, 0), 1)

            cv2.putText(frame, f"EAR: {ear_avg:.2f} ({ear_counter} frames)", (20, 110),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 0), 1)
# ── NIVEAU ALERTE + ARDUINO ───────────────
        head_down = False
        if pitch is not None:
            head_down = (
                abs(roll)  > ROLL_THRESHOLD or   # gauche ou droite
                pitch      < -PITCH_THRESHOLD     # tête en avant/bas
            )

        if head_down and ear_alert:
            # DANGER — les deux en même temps
            msg   = "DANGER — SOMNOLENCE SEVERE !"
            color = (0, 0, 255)
            bg    = (0, 0, 180)
            if ARDUINO_OK:
                arduino.write(b'2')
        elif ear_alert:
            # Alerte yeux seulement
            msg   = "ALERTE — Yeux fermes !"
            color = (0, 100, 255)
            bg    = (0, 0, 80)
            if ARDUINO_OK:
                arduino.write(b'1')
        elif head_down and head_counter >= HEAD_FRAMES:
            # Alerte tête seulement
            msg   = "ALERTE — Tete inclinee !"
            color = (0, 165, 255)
            bg    = (0, 60, 100)
            if ARDUINO_OK:
                arduino.write(b'1')
        else:
            msg   = "Conducteur eveille"
            color = (0, 255, 0)
            bg    = (0, 60, 0)
            if ARDUINO_OK:
                arduino.write(b'0')
        # ── AFFICHAGE ─────────────────────────────
        cv2.rectangle(frame, (0, 0), (w, 55), bg, -1)
        cv2.putText(frame, msg, (20, 36),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.85, color, 2)

        # Indicateur Arduino
        ard_color = (0, 255, 0) if ARDUINO_OK else (0, 0, 255)
        ard_text  = "Arduino OK" if ARDUINO_OK else "Arduino OFF"
        cv2.putText(frame, ard_text, (w - 160, 36),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, ard_color, 1)

        _, buffer = cv2.imencode('.jpg', frame)
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')

@app.route('/')
def index():
    return '''
        <html>
        <head>
            <title>ADAS - Détection Fatigue</title>
            <style>
                body { margin:0; background:#111; display:flex;
                       flex-direction:column; align-items:center;
                       font-family:Arial; color:white; }
                h2   { margin:16px 0 8px; }
                p    { color:#aaa; margin:0 0 12px; font-size:13px; }
                img  { border:2px solid #333; border-radius:8px; }
            </style>
        </head>
        <body>
            <h2>🚗 ADAS — Détection Fatigue Conducteur</h2>
            <p>Détection : Yeux fermés · Inclinaison tête · Alerte Arduino</p>
            <img src="/video" width="640" height="480">
        </body>
        </html>
    '''

@app.route('/video')
def video():
    return Response(generate(), mimetype='multipart/x-mixed-replace; boundary=frame')

if __name__ == '__main__':
    print("✅ Ouvre ton navigateur sur : http://localhost:5000")
    app.run(host='0.0.0.0', port=5000)
