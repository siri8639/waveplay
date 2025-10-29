# waveplay_app.py
import tkinter as tk
from tkinter import messagebox
import threading, time, math
import cv2
import mediapipe as mp
import pyautogui
from pynput.keyboard import Controller, Key
from pynput.mouse import Controller as MouseController, Button
from PIL import Image, ImageDraw, ImageTk
import numpy as np

# ---------------- CONFIG ----------------
APP_TITLE = "WavePlay"
BG = "#0b0f16"
TEXT = "#7be0d6"
BTN_BG = "#1e7f63"
COOLDOWN = 0.9
PINCH_PIXELS = 40
ICON_SIZE = 64

# ---------------- SETUP ----------------
keyboard = Controller()
mouse = MouseController()
pyautogui.FAILSAFE = False

mpHands = mp.solutions.hands
hands = mpHands.Hands(max_num_hands=1, min_detection_confidence=0.65)
mpDraw = mp.solutions.drawing_utils

screen_w, screen_h = pyautogui.size()

running = False
thread_obj = None
cap = None
last_action_time = 0

TIP_IDS = [4, 8, 12, 16, 20]  # thumb,index,middle,ring,pinky

# -------------- ICONS (generated at runtime) --------------
def make_outline_icon(symbol):
    # symbol: one of 'play','pause','mouse','left','right','volup','voldown','hand'
    img = Image.new("RGBA", (ICON_SIZE, ICON_SIZE), (0,0,0,0))
    d = ImageDraw.Draw(img)
    stroke = 4
    mid = ICON_SIZE//2
    if symbol == "play":
        d.polygon([(18,14),(18,50),(50,32)], outline=(255,255,255,255), width=stroke, fill=(0,0,0,0))
    elif symbol == "pause":
        d.rectangle([18,14,28,50], outline=(255,255,255,255), width=stroke)
        d.rectangle([36,14,46,50], outline=(255,255,255,255), width=stroke)
    elif symbol == "mouse":
        d.ellipse([12,8,52,56], outline=(255,255,255,255), width=stroke)
        d.rectangle([26,20,38,36], outline=(255,255,255,255), width=stroke)
    elif symbol == "left":
        d.polygon([(44,16),(20,32),(44,48)], outline=(255,255,255,255), width=stroke)
    elif symbol == "right":
        d.polygon([(20,16),(44,32),(20,48)], outline=(255,255,255,255), width=stroke)
    elif symbol == "volup":
        d.polygon([(12,26),(24,18),(24,46),(12,38)], outline=(255,255,255,255), width=stroke)
        d.arc([34,18,56,46], start=300, end=60, fill=(255,255,255,255), width=stroke)
    elif symbol == "voldown":
        d.polygon([(12,26),(24,18),(24,46),(12,38)], outline=(255,255,255,255), width=stroke)
        d.arc([34,18,56,46], start=330, end=30, fill=(255,255,255,255), width=stroke)
    elif symbol == "hand":
        d.rectangle([18,18,46,50], outline=(255,255,255,255), width=stroke)
        d.line([(24,18),(24,8)], fill=(255,255,255,255), width=stroke)
    return img

icons = {k: make_outline_icon(k) for k in ["play","pause","mouse","left","right","volup","voldown","hand"]}

# convert to OpenCV-friendly arrays when needed
def pil_to_cv(img):
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGBA2BGRA)

icons_cv = {k: pil_to_cv(v) for k,v in icons.items()}

# -------------- Helpers --------------
def fingers_state(lm):
    f = []
    f.append(1 if lm[TIP_IDS[0]].x < lm[TIP_IDS[0]-1].x else 0)
    for i in range(1,5):
        f.append(1 if lm[TIP_IDS[i]].y < lm[TIP_IDS[i]-2].y else 0)
    return f

def dist_pixels(a_x,a_y,b_x,b_y,w,h):
    ax,ay = int(a_x*w), int(a_y*h)
    bx,by = int(b_x*w), int(b_y*h)
    return math.hypot(ax-bx, ay-by)

def media_play_pause_fallback():
    try:
        keyboard.press(Key.media_play_pause); keyboard.release(Key.media_play_pause)
    except Exception:
        pyautogui.press('space')

def media_volume_up():
    try:
        keyboard.press(Key.media_volume_up); keyboard.release(Key.media_volume_up)
    except Exception:
        pyautogui.press('volumeup')

def media_volume_down():
    try:
        keyboard.press(Key.media_volume_down); keyboard.release(Key.media_volume_down)
    except Exception:
        pyautogui.press('volumedown')

# ------------- Gesture loop -------------
def gesture_loop(preview_window=True):
    global running, cap, last_action_time
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    if not cap.isOpened():
        messagebox.showerror("Camera error", "Cannot access camera. Check permissions.")
        running = False
        return
    last_action_time = 0
    while running:
        ret, frame = cap.read()
        if not ret:
            continue
        frame = cv2.flip(frame, 1)
        h,w,_ = frame.shape
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = hands.process(rgb)
        overlay_icon = None
        gesture_label = ""
        if results.multi_hand_landmarks:
            lm = results.multi_hand_landmarks[0].landmark
            fs = fingers_state(lm)
            count = fs.count(1)
            now = time.time()
            # Mouse move: index+middle up only
            if fs[1]==1 and fs[2]==1 and fs[3]==0 and fs[4]==0:
                sx = int(lm[8].x * screen_w); sy = int(lm[8].y * screen_h)
                try: mouse.position = (sx, sy)
                except: pass
                overlay_icon = icons_cv["mouse"]; gesture_label = "Mouse Mode"
            # Left click: pinch index+thumb
            if dist_pixels(lm[8].x,lm[8].y,lm[4].x,lm[4].y,w,h) < PINCH_PIXELS:
                mouse.click(Button.left,1); overlay_icon = icons_cv["left"]; gesture_label = "Left Click"
                time.sleep(0.06)
            # Right click: pinch middle+thumb
            if dist_pixels(lm[12].x,lm[12].y,lm[4].x,lm[4].y,w,h) < PINCH_PIXELS:
                mouse.click(Button.right,1); overlay_icon = icons_cv["right"]; gesture_label = "Right Click"
                time.sleep(0.06)
            # Volume up: exactly 3 fingers
            if count==3 and now - last_action_time > COOLDOWN:
                media_volume_up(); overlay_icon = icons_cv["volup"]; gesture_label = "Volume Up"; last_action_time = now
            # Volume down: exactly 4 fingers
            elif count==4 and now - last_action_time > COOLDOWN:
                media_volume_down(); overlay_icon = icons_cv["voldown"]; gesture_label = "Volume Down"; last_action_time = now
            # Play: 5 fingers
            elif count==5 and now - last_action_time > COOLDOWN:
                media_play_pause_fallback(); overlay_icon = icons_cv["play"]; gesture_label = "Play"; last_action_time = now
            # Pause: 0 fingers
            elif count==0 and now - last_action_time > COOLDOWN:
                media_play_pause_fallback(); overlay_icon = icons_cv["pause"]; gesture_label = "Pause"; last_action_time = now
            mpDraw.draw_landmarks(frame, results.multi_hand_landmarks[0], mpHands.HAND_CONNECTIONS)
        # overlay icon and label top-left
        if overlay_icon is not None:
            try:
                ih,iw,_ = overlay_icon.shape
                frame[10:10+ih, 10:10+iw] = overlay_icon
                cv2.putText(frame, gesture_label, (10+ICON_SIZE+8, 10+ICON_SIZE//2+6),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255,255,255), 2)
            except Exception:
                pass
        if preview_window:
            cv2.putText(frame, "WavePlay — Press ESC to close preview", (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0,255,0), 2)
            cv2.imshow("WavePlay Preview (ESC to close)", frame)
            if cv2.waitKey(1) & 0xFF == 27:
                break
    if cap is not None and cap.isOpened():
        cap.release()
    cv2.destroyAllWindows()
    running = False

# ------------------ GUI ------------------
root = tk.Tk()
root.title(APP_TITLE)
root.configure(bg=BG)
root.geometry("760x520")
root.resizable(False, False)

title = tk.Label(root, text=APP_TITLE, font=("Segoe UI", 28, "bold"), fg=TEXT, bg=BG)
title.pack(pady=(20,6))

subtitle = tk.Label(root, text="Control media & mouse with hand gestures", font=("Segoe UI", 12),
                    fg="#a0f0e8", bg=BG)
subtitle.pack(pady=(0,14))

instructions = (
    "• Index + Middle: Move mouse\n"
    "• Pinch (Index + Thumb): Left click\n"
    "• Pinch (Middle + Thumb): Right click\n"
    "• 3 fingers (index+middle+ring): Volume Up\n"
    "• 4 fingers (index+middle+ring+pinky): Volume Down\n"
    "• All 5 fingers: Play\n"
    "• No fingers (fist): Pause\n\n"
    "Click START to begin. Preview window will open for calibration."
)
inst_label = tk.Label(root, text=instructions, font=("Segoe UI", 13), fg="#c9fff6", bg=BG, justify="left")
inst_label.pack(padx=22)

button_frame = tk.Frame(root, bg=BG)
button_frame.pack(pady=18)

start_btn = tk.Button(button_frame, text="START", font=("Segoe UI", 18, "bold"),
                      fg="white", bg=BTN_BG, width=14, height=1)
stop_btn = tk.Button(button_frame, text="STOP", font=("Segoe UI", 14),
                     fg="white", bg="#a32f2f", width=10, state="disabled")

start_btn.grid(row=0, column=0, padx=8)
stop_btn.grid(row=0, column=1, padx=8)

status_label = tk.Label(root, text="Status: Idle", font=("Segoe UI", 11), fg=TEXT, bg=BG)
status_label.pack(pady=(6,0))

def start_pressed():
    global running, thread_obj
    if running:
        return
    running = True
    start_btn.config(state="disabled")
    stop_btn.config(state="normal")
    status_label.config(text="Status: Running — show your hand")
    thread_obj = threading.Thread(target=lambda: gesture_loop(preview_window=True), daemon=True)
    thread_obj.start()

def stop_pressed():
    global running
    running = False
    start_btn.config(state="normal")
    stop_btn.config(state="disabled")
    status_label.config(text="Status: Stopped")

start_btn.config(command=start_pressed)
stop_btn.config(command=stop_pressed)

def on_close():
    # stop thread then destroy
    global running
    running = False
    root.after(200, root.destroy)

root.protocol("WM_DELETE_WINDOW", on_close)

if __name__ == "__main__":
    root.mainloop()
