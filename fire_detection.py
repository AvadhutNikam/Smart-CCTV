import cv2
import numpy as np
import requests
import time
from datetime import datetime
import os

# ---------------- Telegram Config ---------------- #
TELEGRAM_BOT_TOKEN = "7912232674:AAExxDwNSh2SzuNisND5F9ROPavpODOerfU"
TELEGRAM_CHAT_ID = "2094376277"

# Cooldown settings (seconds)
ALERT_COOLDOWN = 10
last_alert_time = 0

# ---------------- Setup ---------------- #
os.makedirs("fire_alerts", exist_ok=True)

def send_telegram_alert(frame, message="🔥 FIRE DETECTED!"):
    """Send fire alert to Telegram"""
    global last_alert_time

    # Check cooldown
    if time.time() - last_alert_time < ALERT_COOLDOWN:
        return

    try:
        timestamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
        filename = f"fire_alerts/fire_{timestamp}.jpg"
        cv2.imwrite(filename, frame)

        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendPhoto"
        with open(filename, "rb") as photo:
            files = {"photo": photo}
            data = {"chat_id": TELEGRAM_CHAT_ID, "caption": message}
            requests.post(url, files=files, data=data)

        last_alert_time = time.time()
        print(f"[ALERT] Fire alert sent to Telegram at {timestamp}")
    except Exception as e:
        print("[ERROR] Failed to send alert:", e)


def detect_fire_color(frame):
    """
    Detect fire based on color (HSV color space)
    Fire typically appears in orange/red/yellow colors with high brightness
    """
    # Convert to HSV color space
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    
    # Define tighter color ranges for fire detection with higher brightness threshold
    # Range 1: Red-Orange (increased min V to 150 for brighter areas)
    lower_red1 = np.array([0, 120, 150])
    upper_red1 = np.array([10, 255, 255])
    
    # Range 2: Orange-Yellow
    lower_red2 = np.array([10, 120, 150])
    upper_red2 = np.array([25, 255, 255])
    
    # Range 3: Deep Red
    lower_red3 = np.array([170, 120, 150])
    upper_red3 = np.array([180, 255, 255])
    
    # Create masks for each range
    mask1 = cv2.inRange(hsv, lower_red1, upper_red1)
    mask2 = cv2.inRange(hsv, lower_red2, upper_red2)
    mask3 = cv2.inRange(hsv, lower_red3, upper_red3)
    
    # Combine all masks
    fire_mask = cv2.bitwise_or(mask1, mask2)
    fire_mask = cv2.bitwise_or(fire_mask, mask3)
    
    # Remove noise with morphology
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    fire_mask = cv2.morphologyEx(fire_mask, cv2.MORPH_OPEN, kernel)
    fire_mask = cv2.morphologyEx(fire_mask, cv2.MORPH_CLOSE, kernel)
    
    # Apply stronger Gaussian blur to reduce false positives
    fire_mask = cv2.GaussianBlur(fire_mask, (9, 9), 0)
    
    return fire_mask


def detect_fire():
    """Main fire detection function with improved accuracy"""
    cap = cv2.VideoCapture(0)
    
    if not cap.isOpened():
        print("[ERROR] Cannot access camera")
        return
    
    # Initialize background subtractor for motion detection (to distinguish fire from static red objects)
    back_sub = cv2.createBackgroundSubtractorKNN(
        history=100, 
        dist2Threshold=400.0,  # Adjusted for sensitivity
        detectShadows=False
    )
    
    print("[INFO] Fire Detection System Started")
    print("[INFO] Press ESC to exit")
    print("=" * 50)
    
    fire_detected_frames = 0
    FIRE_THRESHOLD = 8  # Increased to 8 consecutive frames for better confirmation
    
    prev_fire_area = 0  # To check for area variation (flickering)
    
    while True:
        ret, frame = cap.read()
        if not ret:
            continue
        
        frame = cv2.flip(frame, 1)
        
        # Get motion mask
        fg_mask = back_sub.apply(frame)
        # Threshold motion mask (focus on strong foreground)
        _, fg_mask = cv2.threshold(fg_mask, 200, 255, cv2.THRESH_BINARY)
        
        # Get fire color mask
        fire_color_mask = detect_fire_color(frame)
        
        # Combine: fire must be in moving areas (flickering flames)
        fire_mask = cv2.bitwise_and(fire_color_mask, fg_mask)
        
        # Additional dilation for connecting fire regions
        kernel_dilate = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
        fire_mask = cv2.dilate(fire_mask, kernel_dilate, iterations=2)
        
        # Find contours in fire mask
        contours, _ = cv2.findContours(fire_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        fire_detected = False
        total_fire_area = 0
        
        if contours:
            # Filter contours by area (increased min area to 800 to ignore small noise)
            valid_contours = [c for c in contours if cv2.contourArea(c) > 800]
            
            if valid_contours:
                fire_detected = True
                
                for contour in valid_contours:
                    area = cv2.contourArea(contour)
                    total_fire_area += area
                    
                    # Draw bounding box around fire region
                    x, y, w, h = cv2.boundingRect(contour)
                    cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 0, 255), 2)
                    
                    # Draw contour
                    cv2.drawContours(frame, [contour], -1, (0, 255, 255), 2)
                    
                    # Add area label
                    cv2.putText(frame, f"Area: {int(area)}", (x, y - 10),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)
        
        # Fire confirmation logic with flickering check
        if fire_detected:
            # Check for area variation (flicker): fire area changes over time
            area_variation = abs(total_fire_area - prev_fire_area) / max(1, prev_fire_area) > 0.1  # >10% change
            prev_fire_area = total_fire_area
            
            if area_variation:
                fire_detected_frames += 1
                
                # Draw warning
                cv2.putText(frame, "🔥 FIRE DETECTED!", (10, 50),
                           cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 255), 3)
                cv2.putText(frame, f"Confidence: {fire_detected_frames}/{FIRE_THRESHOLD}", (10, 90),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 165, 255), 2)
                cv2.putText(frame, f"Total Area: {int(total_fire_area)}", (10, 120),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 165, 255), 2)
                
                # Send alert if confirmed
                if fire_detected_frames >= FIRE_THRESHOLD:
                    timestamp = datetime.now().strftime('%H:%M:%S')
                    message = (f"🔥🚨 FIRE ALERT! 🚨🔥\n\n"
                              f"Time: {timestamp}\n"
                              f"Fire Area: {int(total_fire_area)} pixels\n"
                              f"Status: CONFIRMED")
                    
                    send_telegram_alert(frame, message)
                    
                    # Reset counter after alert
                    fire_detected_frames = 0
            else:
                fire_detected_frames = max(0, fire_detected_frames - 1)  # Decrease if no flicker
        else:
            fire_detected_frames = 0
            prev_fire_area = 0
            cv2.putText(frame, "NO FIRE", (10, 50),
                       cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 255, 0), 3)
        
        # Show fire mask in corner
        fire_mask_colored = cv2.cvtColor(fire_mask, cv2.COLOR_GRAY2BGR)
        small_mask = cv2.resize(fire_mask_colored, (200, 150))
        frame[10:160, frame.shape[1]-210:frame.shape[1]-10] = small_mask
        cv2.rectangle(frame, (frame.shape[1]-210, 10), (frame.shape[1]-10, 160), (255, 255, 255), 2)
        cv2.putText(frame, "Fire Mask", (frame.shape[1]-200, 30),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        
        # Display timestamp
        current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        cv2.putText(frame, current_time, (10, frame.shape[0] - 20),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        
        # Show frame
        cv2.imshow("Fire Detection System", frame)
        cv2.imshow("Fire Mask (Full)", fire_mask)
        cv2.imshow("Motion Mask", fg_mask)
        
        # Exit on ESC
        if cv2.waitKey(1) == 27:
            break
    
    cap.release()
    cv2.destroyAllWindows()
    print("[INFO] Fire Detection System Stopped")


if __name__ == "__main__":
    detect_fire()