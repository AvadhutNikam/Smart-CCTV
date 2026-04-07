import cv2
from datetime import datetime
import os
import time
import requests
import csv

# ---------------- Telegram Config ---------------- #
TELEGRAM_BOT_TOKEN = "7912232674:AAExxDwNSh2SzuNisND5F9ROPavpODOerfU"
TELEGRAM_CHAT_ID = "2094376277"

# Cooldown in seconds
ALERT_COOLDOWN = 5
last_alert_time = 0

def send_telegram_alert(frame, message="🚨 Movement Detected"):
    """Send frame + message to Telegram with cooldown"""
    global last_alert_time
    now = time.time()

    if now - last_alert_time < ALERT_COOLDOWN:
        return

    try:
        filename = "movement.jpg"
        cv2.imwrite(filename, frame)

        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendPhoto"
        with open(filename, "rb") as photo:
            files = {"photo": photo}
            data = {"chat_id": TELEGRAM_CHAT_ID, "caption": message}
            requests.post(url, files=files, data=data)

        last_alert_time = now
        print("[ALERT] Sent to Telegram:", message)
    except Exception as e:
        print("[ERROR] Failed to send Telegram alert:", e)


# ---------------- Setup ---------------- #
os.makedirs("visitors/in", exist_ok=True)
os.makedirs("visitors/out", exist_ok=True)

LOG_FILE = "visitor_log.csv"
if not os.path.exists(LOG_FILE):
    with open(LOG_FILE, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Timestamp", "Action", "Total IN", "Total OUT"])


def in_out():
    cap = cv2.VideoCapture(0)
    
    # Get frame dimensions
    ret, test_frame = cap.read()
    if not ret:
        print("Error: Cannot access camera")
        return
    
    frame_height, frame_width = test_frame.shape[:2]
    
    # Initialize background subtractor
    back_sub = cv2.createBackgroundSubtractorMOG2(
        history=500, varThreshold=50, detectShadows=True
    )
    
    # Counters
    people_in = 0
    people_out = 0
    
    # Tracking variables based on SIZE (coming closer vs going away)
    motion_detected = False
    previous_area = 0
    area_history = []
    max_history = 10
    
    motion_start_time = 0
    motion_end_time = 0
    STABLE_TIME = 0.8  # Need 0.8 seconds of stable size change to confirm
    
    tracking_state = None  # 'APPROACHING' or 'LEAVING'
    
    print(f"Camera initialized: {frame_width}x{frame_height}")
    print("Detection Logic:")
    print("  Person size INCREASING = Coming to camera (IN)")
    print("  Person size DECREASING = Going from camera (OUT)")

    while True:
        ret, frame = cap.read()
        if not ret:
            continue

        frame = cv2.flip(frame, 1)
        current_time = time.time()
        
        # Apply background subtraction
        fg_mask = back_sub.apply(frame)
        
        # Remove shadows
        _, fg_mask = cv2.threshold(fg_mask, 200, 255, cv2.THRESH_BINARY)
        
        # Noise reduction
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        fg_mask = cv2.morphologyEx(fg_mask, cv2.MORPH_OPEN, kernel)
        fg_mask = cv2.morphologyEx(fg_mask, cv2.MORPH_CLOSE, kernel)
        
        # Find contours
        contours, _ = cv2.findContours(fg_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        current_area = 0
        person_detected = False
        
        if contours:
            # Filter valid contours (person size)
            valid_contours = [c for c in contours if cv2.contourArea(c) > 2000]
            
            if valid_contours:
                largest_contour = max(valid_contours, key=cv2.contourArea)
                current_area = cv2.contourArea(largest_contour)
                
                x, y, w, h = cv2.boundingRect(largest_contour)
                
                # Draw detection
                cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 3)
                cv2.putText(frame, f"Area: {int(current_area)}", (x, y - 10), 
                           cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
                
                person_detected = True
                
                # Add to history
                area_history.append(current_area)
                if len(area_history) > max_history:
                    area_history.pop(0)
                
                # Analyze trend only if we have enough data
                if len(area_history) >= 5:
                    # Compare first half vs second half of history
                    first_half_avg = sum(area_history[:len(area_history)//2]) / (len(area_history)//2)
                    second_half_avg = sum(area_history[len(area_history)//2:]) / (len(area_history) - len(area_history)//2)
                    
                    area_change = second_half_avg - first_half_avg
                    
                    # Significant size increase = Person approaching (coming IN)
                    if area_change > 3000:
                        if tracking_state != 'APPROACHING':
                            tracking_state = 'APPROACHING'
                            motion_start_time = current_time
                            print(f"[DETECT] Person APPROACHING (size increasing)")
                        
                        cv2.putText(frame, "APPROACHING >>", (10, 60), 
                                   cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 255), 3)
                        
                        # Check if been approaching long enough
                        if current_time - motion_start_time >= STABLE_TIME:
                            people_in += 1
                            filename = f"visitors/in/{datetime.now().strftime('%Y-%m-%d-%H-%M-%S')}.jpg"
                            cv2.imwrite(filename, frame)
                            
                            hour = datetime.now().hour
                            if hour >= 23 or hour < 6:
                                msg = f"🚨 Intruder Alert! Unauthorized entry at {datetime.now().strftime('%H:%M:%S')}"
                            else:
                                msg = f"🚶 Person Entered (IN)\nTotal IN: {people_in}, OUT: {people_out}"
                            
                            send_telegram_alert(frame, msg)
                            
                            with open(LOG_FILE, "a", newline="") as f:
                                writer = csv.writer(f)
                                writer.writerow([datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 
                                               "IN", people_in, people_out])
                            
                            print(f"✓✓✓ ENTERED! Person came TO camera. Total IN: {people_in}")
                            
                            # Reset
                            tracking_state = None
                            area_history = []
                            time.sleep(2)  # Longer cooldown
                    
                    # Significant size decrease = Person leaving (going OUT)
                    elif area_change < -3000:
                        if tracking_state != 'LEAVING':
                            tracking_state = 'LEAVING'
                            motion_start_time = current_time
                            print(f"[DETECT] Person LEAVING (size decreasing)")
                        
                        cv2.putText(frame, "<< LEAVING", (frame_width - 200, 60), 
                                   cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 0, 255), 3)
                        
                        # Check if been leaving long enough
                        if current_time - motion_start_time >= STABLE_TIME:
                            people_out += 1
                            filename = f"visitors/out/{datetime.now().strftime('%Y-%m-%d-%H-%M-%S')}.jpg"
                            cv2.imwrite(filename, frame)
                            
                            msg = f"🚶 Person Exited (OUT)\nTotal IN: {people_in}, OUT: {people_out}"
                            send_telegram_alert(frame, msg)
                            
                            with open(LOG_FILE, "a", newline="") as f:
                                writer = csv.writer(f)
                                writer.writerow([datetime.now().strftime('%Y-%m-%d %H:%M:%S'), 
                                               "OUT", people_in, people_out])
                            
                            print(f"✓✓✓ EXITED! Person went FROM camera. Total OUT: {people_out}")
                            
                            # Reset
                            tracking_state = None
                            area_history = []
                            time.sleep(2)  # Longer cooldown
        
        # Reset if no person detected
        if not person_detected:
            if len(area_history) > 0:
                area_history = []
                tracking_state = None
        
        # Display tracking state
        if tracking_state:
            time_tracking = current_time - motion_start_time
            cv2.putText(frame, f"Tracking: {time_tracking:.1f}s", (10, 100), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 0), 2)
        
        # Show area trend
        if len(area_history) >= 2:
            trend = "↑ GROWING" if area_history[-1] > area_history[0] else "↓ SHRINKING"
            cv2.putText(frame, f"Size: {trend}", (10, 130), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        
        # Show counts
        cv2.putText(frame, f"IN: {people_in}  OUT: {people_out}", (10, frame_height - 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 255, 255), 3)
        
        # Display
        cv2.imshow("In-Out Detection", frame)
        cv2.imshow("Motion Mask", fg_mask)
        
        if cv2.waitKey(1) == 27:  # ESC to exit
            break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    in_out()