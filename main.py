#!/usr/bin/env python3

import sys, time, select
from threading import Thread

from gpiozero import DistanceSensor, Buzzer, Robot, PWMOutputDevice
from gpiozero.pins.lgpio import LGPIOFactory

import cv2
from picamera2 import Picamera2
from flask import Flask, Response

from evdev import InputDevice, ecodes, list_devices

# ---------------- CAMERA ----------------
app = Flask(__name__)
picam2 = Picamera2()
picam2.configure(picam2.create_preview_configuration(main={"size": (640, 480)}))
picam2.start()

def generate_frames():
    while True:
        frame = picam2.capture_array()
        ok, buf = cv2.imencode('.jpg', frame)
        if not ok:
            continue
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + buf.tobytes() + b'\r\n')

@app.route('/video')
def video_feed():
    return Response(generate_frames(),
                    mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/')
def index():
    return '<h1>Camera Stream</h1><img src="/video" width="640" height="480">'

def run_http():
    app.run(host='0.0.0.0', port=5000, threaded=True, use_reloader=False)

Thread(target=run_http, daemon=True).start()

# ---------------- SENSORS ----------------
TEMP_C = 25.0
SPEED_OF_SOUND = 331.3 + 0.606 * TEMP_C
MIN_DISTANCE = 20.0

PF = LGPIOFactory()

front = DistanceSensor(echo=5, trigger=6, pin_factory=PF)
left  = DistanceSensor(echo=24, trigger=23, pin_factory=PF)
right = DistanceSensor(echo=17, trigger=27, pin_factory=PF)
back  = DistanceSensor(echo=12, trigger=16, pin_factory=PF)

buzzer = Buzzer(18)

def safe_read(sensor):
    try:
        return sensor.distance * 100
    except:
        return None

# ---------------- MOTORS ----------------
robot = Robot(left=(19, 26), right=(20, 21), pin_factory=PF)

def apply_drive(throttle, steer):
    left = throttle + steer
    right = throttle - steer
    robot.value = (left, right)

# ---------------- CONTROLLER ----------------
def find_ds4():
    for path in list_devices():
        dev = InputDevice(path)
        if "Controller" in (dev.name or ""):
            return dev
    return None

dev = find_ds4()
if not dev:
    print("Controller not found")
    sys.exit(1)

ax_x = 0.0
ax_y = 0.0

# ---------------- MAIN LOOP ----------------
while True:
    f = safe_read(front)

    if f and f < MIN_DISTANCE:
        buzzer.on()
    else:
        buzzer.off()

    rlist, _, _ = select.select([dev.fd], [], [], 0.0)
    if dev.fd in rlist:
        for event in dev.read():
            if event.type == ecodes.EV_ABS:
                if event.code == ecodes.ABS_X:
                    ax_x = event.value / 255
                elif event.code == ecodes.ABS_Y:
                    ax_y = event.value / 255

    throttle = -ax_y
    steer = ax_x

    apply_drive(throttle, steer)
    time.sleep(0.02)