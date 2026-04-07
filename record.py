import cv2
from datetime import datetime
import os
import requests
import time

# ---------------- Telegram Config ---------------- #
TELEGRAM_BOT_TOKEN = "7912232674:AAExxDwNSh2SzuNisND5F9ROPavpODOerfU"   
TELEGRAM_CHAT_ID = "2094376277"      

# Ensure recordings directory exists
os.makedirs("recordings", exist_ok=True)

def send_video_to_telegram(file_path, caption="🎥 Auto Recording Finished"):
    """Send the recorded video to Telegram"""
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendVideo"
        with open(file_path, "rb") as video:
            files = {"video": video}
            data = {"chat_id": TELEGRAM_CHAT_ID, "caption": caption}
            response = requests.post(url, files=files, data=data)
        if response.status_code == 200:
            print("[INFO] Video sent to Telegram successfully.")
        else:
            print("[ERROR] Failed to send video:", response.text)
    except Exception as e:
        print("[ERROR] Exception while sending video:", e)

def record_auto(duration=30):
    """Record for a fixed duration (in seconds), then send to Telegram"""
    cap = cv2.VideoCapture(0)

    fourcc = cv2.VideoWriter_fourcc(*'XVID')
    filename = f'recordings/{datetime.now().strftime("%Y-%m-%d_%H-%M-%S")}.avi'
    out = cv2.VideoWriter(filename, fourcc, 20.0, (640, 480))

    start_time = time.time()
    print(f"[INFO] Recording started for {duration} seconds...")

    while True:
        ret, frame = cap.read()
        if not ret:
            continue

        # Add timestamp on video
        cv2.putText(frame, f'{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}',
                    (20, 40), cv2.FONT_HERSHEY_SIMPLEX,
                    0.7, (255, 255, 255), 2)

        out.write(frame)
        cv2.imshow("Recording...", frame)

        # Stop after duration
        if time.time() - start_time >= duration:
            print("[INFO] Auto stop reached.")
            break

        if cv2.waitKey(1) == 27:  # ESC pressed (optional early stop)
            print("[INFO] Stopped manually with ESC.")
            break

    cap.release()
    out.release()
    cv2.destroyAllWindows()
    print("[INFO] Recording stopped. Sending video to Telegram...")
    send_video_to_telegram(filename, caption=f"📹 Recording Finished ({duration} sec)")

if __name__ == "__main__":
    record_auto(duration=30)  # ⏱ change duration here
