import csv
import os
from datetime import datetime

LOG_FILE = "adas_logs.csv"

def init_logger():
    if not os.path.exists(LOG_FILE):
        with open(LOG_FILE, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(["timestamp", "niveau", "ear", "roll", "pitch", "yaw"])

def log_event(niveau, ear, roll, pitch, yaw):
    with open(LOG_FILE, 'a', newline='') as f:
        writer = csv.writer(f)
        writer.writerow([
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            niveau,
            round(ear, 3),
            round(roll, 1),
            round(pitch, 1),
            round(yaw, 1)
        ])

def get_logs(limit=50):
    if not os.path.exists(LOG_FILE):
        return []
    with open(LOG_FILE, 'r') as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    return rows[-limit:]
