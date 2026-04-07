import cv2
import time
import requests
import numpy as np
from spot_diff import spot_diff

# Telegram credentials
TELEGRAM_BOT_TOKEN = "7912232674:AAExxDwNSh2SzuNisND5F9ROPavpODOerfU"
TELEGRAM_CHAT_ID = "2094376277"

def send_telegram_alert(message, image=None):
    """Send alert message and optional image to Telegram"""
    try:
        url_msg = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
        requests.post(url_msg, data={"chat_id": TELEGRAM_CHAT_ID, "text": message})

        if image is not None:
            url_photo = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendPhoto"
            _, img_encoded = cv2.imencode(".jpg", image)
            requests.post(
                url_photo,
                data={"chat_id": TELEGRAM_CHAT_ID},
                files={"photo": ("evidence.jpg", img_encoded.tobytes())}
            )
        print("✅ Telegram alert sent successfully!")
    except Exception as e:
        print(f"❌ Error sending Telegram alert: {e}")


def detect_humans_simple(frame):
    """Simplified human detection using HOG"""
    try:
        hog = cv2.HOGDescriptor()
        hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())
        
        # Detect on smaller frame for speed
        small_frame = cv2.resize(frame, (0, 0), fx=0.4, fy=0.4)
        
        # Simple detection with default parameters
        boxes, weights = hog.detectMultiScale(small_frame, winStride=(8, 8))
        
        # Scale boxes back to original size
        scaled_boxes = []
        for i, (x, y, w, h) in enumerate(boxes):
            if weights[i] > 0.3:  # Lower threshold for better detection
                scaled_boxes.append((int(x*2.5), int(y*2.5), int(w*2.5), int(h*2.5)))
        
        return scaled_boxes
    except:
        return []


def create_background_subtractor():
    """Create background subtractor for motion detection"""
    return cv2.createBackgroundSubtractorMOG2(
        history=500,
        varThreshold=16,
        detectShadows=True
    )


def get_motion_regions(frame, bg_subtractor, min_area=800):
    """Detect motion regions using background subtraction"""
    # Apply background subtractor
    fg_mask = bg_subtractor.apply(frame)
    
    # Remove shadows (value 127 in mask)
    _, fg_mask = cv2.threshold(fg_mask, 200, 255, cv2.THRESH_BINARY)
    
    # Clean up noise
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    fg_mask = cv2.morphologyEx(fg_mask, cv2.MORPH_OPEN, kernel, iterations=2)
    fg_mask = cv2.morphologyEx(fg_mask, cv2.MORPH_CLOSE, kernel, iterations=2)
    
    # Find contours
    contours, _ = cv2.findContours(fg_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    # Filter by area
    valid_contours = [c for c in contours if cv2.contourArea(c) > min_area]
    
    return valid_contours, fg_mask


def is_human_region(box, human_boxes, overlap_threshold=0.3):
    """Check if a box overlaps significantly with any human box"""
    x1, y1, w1, h1 = box
    
    for (hx, hy, hw, hh) in human_boxes:
        # Calculate intersection
        x_left = max(x1, hx)
        y_top = max(y1, hy)
        x_right = min(x1 + w1, hx + hw)
        y_bottom = min(y1 + h1, hy + hh)
        
        if x_right > x_left and y_bottom > y_top:
            intersection_area = (x_right - x_left) * (y_bottom - y_top)
            box_area = w1 * h1
            
            # If overlap is significant, it's likely human motion
            if intersection_area / box_area > overlap_threshold:
                return True
    
    return False


def find_motion():
    """Enhanced theft detection with improved accuracy"""
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("❌ Cannot open webcam")
        return

    # Camera settings
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    cap.set(cv2.CAP_PROP_FPS, 30)

    print("⏳ Initializing theft detection system...")
    print("📹 Warming up camera (5 seconds)...")
    
    # Create background subtractor
    bg_subtractor = create_background_subtractor()
    
    # Warm up the camera and background model
    for i in range(150):
        ret, frame = cap.read()
        if ret:
            bg_subtractor.apply(frame)
        if i % 30 == 0:
            print(f"   {i//30 + 1}/5...")
    
    time.sleep(1)
    
    # Capture reference frame
    print("📸 Capturing reference frame...")
    reference_frames = []
    for _ in range(30):
        ret, frame = cap.read()
        if ret:
            reference_frames.append(frame)
        time.sleep(0.033)
    
    reference_frame = np.median(reference_frames, axis=0).astype(np.uint8)
    
    print("✅ System ready! Monitoring started...")
    print("ℹ️  Press 'q' to quit, 'r' to reset reference frame")
    print("ℹ️  System detects when objects are removed\n")

    # State variables
    motion_active = False
    motion_start_time = None
    stable_count = 0
    last_human_check = 0
    current_human_boxes = []
    
    # Thresholds
    STABLE_FRAMES_NEEDED = 30  # 1 second at 30fps
    MIN_MOTION_DURATION = 1.0  # seconds
    HUMAN_CHECK_INTERVAL = 10  # Check every 10 frames
    OBJECT_AREA_MIN = 600

    frame_count = 0

    while True:
        ret, current_frame = cap.read()
        if not ret:
            print("❌ Failed to capture frame")
            break

        frame_count += 1
        
        # Detect humans periodically
        if frame_count - last_human_check >= HUMAN_CHECK_INTERVAL:
            current_human_boxes = detect_humans_simple(current_frame)
            last_human_check = frame_count
        
        # Get motion regions
        motion_contours, motion_mask = get_motion_regions(
            current_frame, 
            bg_subtractor, 
            min_area=OBJECT_AREA_MIN
        )
        
        # Filter out human motion - keep only object motion
        object_contours = []
        for contour in motion_contours:
            x, y, w, h = cv2.boundingRect(contour)
            
            # Skip if this motion overlaps with human
            if not is_human_region((x, y, w, h), current_human_boxes):
                object_contours.append(contour)
        
        # Calculate total object motion area
        total_object_area = sum(cv2.contourArea(c) for c in object_contours)
        
        # Create display frame
        display_frame = current_frame.copy()
        
        # Draw human boxes (BLUE)
        for (hx, hy, hw, hh) in current_human_boxes:
            cv2.rectangle(display_frame, (hx, hy), (hx+hw, hy+hh), (255, 150, 0), 2)
            cv2.putText(display_frame, "HUMAN", (hx, hy-10),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 150, 0), 2)
        
        # Draw object motion (GREEN for active, RED for detected)
        for contour in object_contours:
            x, y, w, h = cv2.boundingRect(contour)
            color = (0, 255, 0) if motion_active else (0, 165, 255)
            cv2.rectangle(display_frame, (x, y), (x+w, y+h), color, 2)
            cv2.putText(display_frame, "OBJECT", (x, y-10),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)
        
        current_time = time.time()
        
        # Motion detection state machine
        if total_object_area > OBJECT_AREA_MIN:
            # Object motion detected
            if not motion_active:
                motion_active = True
                motion_start_time = current_time
                stable_count = 0
                print(f"🔍 Object motion detected! Area: {int(total_object_area)}px²")
            else:
                # Motion continuing
                stable_count = 0
        else:
            # No object motion
            if motion_active:
                stable_count += 1
                
                # Check if stable long enough
                if stable_count >= STABLE_FRAMES_NEEDED:
                    motion_duration = current_time - motion_start_time
                    
                    if motion_duration >= MIN_MOTION_DURATION:
                        print(f"⏸️  Motion stopped after {motion_duration:.1f}s. Checking for theft...")
                        
                        # Wait a bit more for stability
                        time.sleep(0.5)
                        
                        # Capture stable frames
                        stable_frames = []
                        for _ in range(10):
                            ret, frame = cap.read()
                            if ret:
                                stable_frames.append(frame)
                            time.sleep(0.033)
                        
                        if stable_frames:
                            final_frame = np.median(stable_frames, axis=0).astype(np.uint8)
                            
                            # Check for theft using spot_diff
                            try:
                                print("🔍 Analyzing scene for stolen objects...")
                                stolen = spot_diff(reference_frame, final_frame, return_frame=False)
                                
                                if stolen:
                                    print("🚨 THEFT DETECTED!")
                                    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
                                    
                                    # Create comparison image
                                    h1, w1 = reference_frame.shape[:2]
                                    h2, w2 = final_frame.shape[:2]
                                    h = max(h1, h2)
                                    
                                    comparison = np.zeros((h, w1+w2+20, 3), dtype=np.uint8)
                                    comparison[:h1, :w1] = reference_frame
                                    comparison[:h2, w1+20:] = final_frame
                                    
                                    # Labels
                                    cv2.putText(comparison, "BEFORE", (20, 40),
                                               cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
                                    cv2.putText(comparison, "AFTER - THEFT!", (w1+40, 40),
                                               cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
                                    
                                    # Send alert
                                    send_telegram_alert(
                                        f"🚨 THEFT ALERT!\n\n"
                                        f"⏰ Time: {timestamp}\n"
                                        f"📍 Location: Monitored Area\n"
                                        f"⚠️ Object REMOVED from scene!\n"
                                        f"⏱️ Motion duration: {motion_duration:.1f}s",
                                        image=comparison
                                    )
                                    
                                    # Update reference
                                    reference_frame = final_frame.copy()
                                    print("✅ Alert sent! Reference updated.\n")
                                
                                else:
                                    print("✅ No theft detected.\n")
                            
                            except Exception as e:
                                print(f"❌ Error during analysis: {e}")
                    
                    # Reset state
                    motion_active = False
                    stable_count = 0
        
        # Status display
        if motion_active:
            if stable_count > 0:
                status = f"STABILIZING {stable_count}/{STABLE_FRAMES_NEEDED}"
                color = (0, 255, 255)
            else:
                status = "OBJECT MOTION"
                color = (0, 255, 0)
        else:
            status = "MONITORING"
            color = (0, 200, 0)
        
        # Draw status overlay
        overlay = display_frame.copy()
        cv2.rectangle(overlay, (0, 0), (display_frame.shape[1], 100), (0, 0, 0), -1)
        cv2.addWeighted(overlay, 0.5, display_frame, 0.5, 0, display_frame)
        
        cv2.putText(display_frame, f"Status: {status}", (10, 30),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
        cv2.putText(display_frame, f"Objects: {len(object_contours)} | Humans: {len(current_human_boxes)}", 
                   (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        cv2.putText(display_frame, f"Object Motion: {int(total_object_area)}px²", 
                   (10, 85), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        
        # Show windows
        cv2.imshow("Theft Detection System", display_frame)
        
        # Show motion mask for debugging
        motion_display = cv2.cvtColor(motion_mask, cv2.COLOR_GRAY2BGR)
        cv2.putText(motion_display, "Motion Mask (Objects Only)", (10, 30),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        cv2.imshow("Motion Detection", motion_display)
        
        # Handle keys
        key = cv2.waitKey(1) & 0xFF
        if key == ord('q'):
            print("\n⏹️  Stopped by user")
            break
        elif key == ord('r'):
            print("🔄 Resetting reference...")
            reference_frames = []
            for _ in range(30):
                ret, frame = cap.read()
                if ret:
                    reference_frames.append(frame)
                time.sleep(0.033)
            reference_frame = np.median(reference_frames, axis=0).astype(np.uint8)
            print("✅ Reference reset!\n")

    cap.release()
    cv2.destroyAllWindows()
    print("👋 System shutdown")


if __name__ == "__main__":
    find_motion()