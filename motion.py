import cv2
import time
import requests
import numpy as np
import os
import tarfile
from io import BytesIO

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

def download_file(url, filename):
    """Download a file if it doesn't exist"""
    if not os.path.exists(filename):
        print(f"Downloading {filename} from {url}...")
        try:
            r = requests.get(url, timeout=30)
            r.raise_for_status()
            with open(filename, 'wb') as f:
                f.write(r.content)
            print(f"✅ Downloaded {filename}")
        except Exception as e:
            print(f"❌ Error downloading {filename}: {e}")

def download_and_extract_model():
    """Download and extract the SSD MobileNet model if not present"""
    model_dir = "ssd_mobilenet_v2_coco_2018_03_29"
    pb_file = os.path.join(model_dir, "frozen_inference_graph.pb")
    if os.path.exists(pb_file):
        return pb_file
    
    url = f"http://download.tensorflow.org/models/object_detection/{model_dir}.tar.gz"
    print(f"Downloading and extracting model from {url}...")
    try:
        r = requests.get(url, timeout=60)
        r.raise_for_status()
        with tarfile.open(fileobj=BytesIO(r.content), mode="r:gz") as t:
            t.extractall()
        print("✅ Model downloaded and extracted")
    except Exception as e:
        print(f"❌ Error downloading/extracting model: {e}")
    return pb_file

def detect_humans(frame):
    """Detect human presence using SSD MobileNet DNN"""
    # Global model
    global dnn_model
    if 'dnn_model' not in globals():
        print("⚠️ DNN model not loaded, falling back to no detection")
        return []
    
    try:
        h, w = frame.shape[:2]
        # Create blob
        blob = cv2.dnn.blobFromImage(frame, size=(300, 300), mean=(104, 117, 123), swapRB=True, crop=False)
        dnn_model.setInput(blob)
        output = dnn_model.forward()
        
        boxes = []
        confidences = []
        for detection in output[0, 0, :, :]:
            confidence = detection[2]
            class_id = int(detection[1])
            if class_id == 1 and confidence > 0.3:  # Lowered threshold for better detection
                x1 = int(detection[3] * w)
                y1 = int(detection[4] * h)
                x2 = int(detection[5] * w)
                y2 = int(detection[6] * h)
                boxes.append([x1, y1, x2 - x1, y2 - y1])
                confidences.append(float(confidence))
        
        final_boxes = []
        if len(boxes) > 0:
            indices = cv2.dnn.NMSBoxes(boxes, confidences, 0.5, 0.4)
            if len(indices) > 0:
                final_boxes = [boxes[i] for i in indices.flatten()]
        
        return final_boxes
    except Exception as e:
        print(f"❌ Error in detect_humans: {e}")
        return []

def create_human_mask(frame_shape, human_boxes, padding=50):
    """Create a mask that excludes human regions"""
    mask = np.ones((frame_shape[0], frame_shape[1]), dtype=np.uint8) * 255
    
    for box in human_boxes:
        if len(box) == 4:
            x, y, w, h = box
            # Expand box to cover movement area around human
            x1 = max(0, int(x) - padding)
            y1 = max(0, int(y) - padding)
            x2 = min(mask.shape[1], int(x + w) + padding)
            y2 = min(mask.shape[0], int(y + h) + padding)
            cv2.rectangle(mask, (x1, y1), (x2, y2), 0, -1)
    
    return mask

def get_structural_diff(frame1, frame2, human_mask=None):
    """Advanced difference detection focusing on structural changes"""
    try:
        # Ensure same shape
        if frame1.shape != frame2.shape:
            print("⚠️ Frame shapes mismatch, resizing")
            frame2 = cv2.resize(frame2, (frame1.shape[1], frame1.shape[0]))
        
        # Convert to grayscale
        gray1 = cv2.cvtColor(frame1, cv2.COLOR_BGR2GRAY)
        gray2 = cv2.cvtColor(frame2, cv2.COLOR_BGR2GRAY)
        
        # Apply bilateral filter to preserve edges while reducing noise
        gray1 = cv2.bilateralFilter(gray1, 9, 75, 75)
        gray2 = cv2.bilateralFilter(gray2, 9, 75, 75)
        
        # Calculate absolute difference
        diff = cv2.absdiff(gray1, gray2)
        
        # Adaptive thresholding for better object detection
        thresh = cv2.adaptiveThreshold(
            diff, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, 
            cv2.THRESH_BINARY, 11, 2
        )
        
        # Additional binary threshold for strong differences
        _, binary_thresh = cv2.threshold(diff, 25, 255, cv2.THRESH_BINARY)
        
        # Combine both thresholds
        thresh = cv2.bitwise_or(thresh, binary_thresh)
        
        # Morphological operations to clean up noise
        kernel_small = np.ones((3, 3), np.uint8)
        kernel_large = np.ones((7, 7), np.uint8)
        
        # Remove small noise
        thresh = cv2.morphologyEx(thresh, cv2.MORPH_OPEN, kernel_small, iterations=2)
        # Close gaps in objects
        thresh = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel_large, iterations=2)
        # Dilate to connect nearby regions
        thresh = cv2.dilate(thresh, kernel_large, iterations=1)
        
        # Apply human mask if provided
        if human_mask is not None and human_mask.shape == thresh.shape:
            thresh = cv2.bitwise_and(thresh, human_mask)
        
        return thresh
    except Exception as e:
        print(f"❌ Error in get_structural_diff: {e}")
        return np.zeros((frame1.shape[0], frame1.shape[1]), dtype=np.uint8)

def analyze_object_changes(thresh, min_area=800):
    """Analyze differences to detect object-level changes"""
    try:
        contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        # Filter contours by area and shape
        valid_contours = []
        for contour in contours:
            area = cv2.contourArea(contour)
            if area < min_area:
                continue
            
            # Filter out very elongated contours (likely motion blur or shadows)
            x, y, w, h = cv2.boundingRect(contour)
            aspect_ratio = max(w, h) / min(w, h) if min(w, h) > 0 else 0
            if aspect_ratio > 5:  # Too elongated
                continue
            
            # Check if contour is compact enough (not scattered noise)
            perimeter = cv2.arcLength(contour, True)
            if perimeter == 0:
                continue
            circularity = 4 * np.pi * area / (perimeter * perimeter)
            if circularity < 0.1:  # Too irregular
                continue
            
            valid_contours.append(contour)
        
        total_area = sum([cv2.contourArea(c) for c in valid_contours])
        return valid_contours, total_area
    except Exception as e:
        print(f"❌ Error in analyze_object_changes: {e}")
        return [], 0

def check_object_removal(reference_frame, final_frame, human_mask=None):
    """Check specifically for object removal (out of camera)"""
    try:
        print("🔍 Analyzing for object removal...")
        
        # Get diff mask
        diff_mask = get_structural_diff(reference_frame, final_frame, human_mask)
        
        # Analyze changes
        contours, total_diff_area = analyze_object_changes(diff_mask, min_area=500)  # Lower min_area for removal check
        
        if len(contours) == 0:
            print("ℹ️ No significant changes found")
            return False, 0
        
        # Grayscale for signed diff
        gray1 = cv2.cvtColor(reference_frame, cv2.COLOR_BGR2GRAY)
        gray2 = cv2.cvtColor(final_frame, cv2.COLOR_BGR2GRAY)
        signed_diff = gray1.astype(np.int16) - gray2.astype(np.int16)
        
        removal_area = 0
        print(f"📊 Total diff area: {total_diff_area}px²")
        for i, contour in enumerate(contours):
            contour_mask = np.zeros(gray1.shape, dtype=np.uint8)
            cv2.drawContours(contour_mask, [contour], -1, 255, -1)
            masked_indices = contour_mask > 0
            masked_diff = signed_diff[masked_indices]
            if len(masked_diff) > 0:
                mean_signed = np.mean(masked_diff)
                contour_area = cv2.contourArea(contour)
                print(f"Contour {i+1}: Area={contour_area}px², Mean signed diff={mean_signed:.1f}")
                # Positive signed diff indicates removal (reference brighter than current)
                if mean_signed > 15:  # Adjusted threshold for removal
                    removal_area += contour_area
                    print(f"   → Potential removal detected in this contour")
        
        print(f"📊 Total removal area: {removal_area}px²")
        is_theft = removal_area > 1500  # Adjusted threshold for theft detection
        return is_theft, removal_area
    except Exception as e:
        print(f"❌ Error in check_object_removal: {e}")
        return False, 0

def find_motion():
    """Enhanced theft detection with improved accuracy for object removal"""
    # Download and load DNN model for better human detection
    pbtxt_file = "ssd_mobilenet_v2_coco_2018_03_29.pbtxt"
    download_file("https://raw.githubusercontent.com/opencv/opencv_extra/master/testdata/dnn/ssd_mobilenet_v2_coco_2018_03_29.pbtxt", pbtxt_file)
    pb_file = download_and_extract_model()
    if pb_file and os.path.exists(pb_file):
        global dnn_model
        try:
            dnn_model = cv2.dnn.readNet(model=pb_file, config=pbtxt_file, framework='TensorFlow')
            print("✅ Loaded DNN model for improved human detection")
        except Exception as e:
            print(f"❌ Error loading DNN model: {e}")
            dnn_model = None
    else:
        print("⚠️ Model files not available, human detection disabled")
        dnn_model = None

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("❌ Cannot open webcam")
        return

    # Set camera properties
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
    cap.set(cv2.CAP_PROP_AUTOFOCUS, 0)  # Disable autofocus for stability
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # Reduce buffer for real-time processing

    print("⏳ Initializing enhanced theft detection system...")
    print("📹 Calibrating camera (3 seconds)...")
    time.sleep(3)

    # Capture baseline with multiple frames for stability
    print("📸 Capturing stable baseline...")
    baseline_frames = []
    for _ in range(10):
        ret, frame = cap.read()
        if ret:
            baseline_frames.append(frame)
        time.sleep(0.1)
    
    if not baseline_frames:
        print("❌ Error capturing baseline frames")
        cap.release()
        return
    
    # Use median frame as reference (more stable than single frame)
    reference_frame = np.median(baseline_frames, axis=0).astype(np.uint8)
    
    print("✅ Baseline established. Monitoring started...")
    print("ℹ️  System will detect when objects are removed from scene (out of camera)")
    print("ℹ️  Human movements are automatically filtered out")
    print("ℹ️  Press ESC to exit\n")

    # State variables
    motion_detected = False
    motion_start_time = None
    stable_frames_count = 0
    last_motion_frame = None
    
    # Configuration
    MOTION_AREA_THRESHOLD = 800  # Lowered for sensitivity to smaller objects
    STABLE_FRAMES_REQUIRED = 10  # Reduced for faster response
    MIN_MOTION_DURATION = 0.5  # Shorter min duration
    HUMAN_CHECK_INTERVAL = 5  # Balance between accuracy and performance
    
    frame_count = 0
    last_human_boxes = []

    while True:
        ret, current_frame = cap.read()
        if not ret:
            print("❌ Failed to read frame")
            break

        frame_count += 1
        
        # Periodic human detection
        if frame_count % HUMAN_CHECK_INTERVAL == 0:
            last_human_boxes = detect_humans(current_frame)
        
        # Create human exclusion mask
        human_mask = create_human_mask(
            current_frame.shape, 
            last_human_boxes, 
            padding=50
        )
        
        # Get structural differences (excluding human regions)
        diff_mask = get_structural_diff(
            reference_frame, 
            current_frame, 
            human_mask
        )
        
        # Analyze object-level changes
        contours, total_area = analyze_object_changes(
            diff_mask, 
            min_area=MOTION_AREA_THRESHOLD
        )
        
        # Create display frame
        display_frame = current_frame.copy()
        
        # Draw human detections (blue boxes)
        for box in last_human_boxes:
            if len(box) == 4:
                x, y, w, h = box
                cv2.rectangle(display_frame, (int(x), int(y)), (int(x + w), int(y + h)), (255, 150, 0), 2)
                cv2.putText(display_frame, "HUMAN", (int(x), int(y)-10),
                           cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 150, 0), 2)
        
        # Draw object changes (red boxes)
        for contour in contours:
            x, y, w, h = cv2.boundingRect(contour)
            cv2.rectangle(display_frame, (x, y), (x+w, y+h), (0, 0, 255), 2)
            area = cv2.contourArea(contour)
            cv2.putText(display_frame, f"OBJ:{int(area)}", (x, y-10),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)
        
        current_time = time.time()
        status = "MONITORING"
        status_color = (0, 255, 0)
        
        # Motion detection state machine
        if total_area > MOTION_AREA_THRESHOLD:
            if not motion_detected:
                motion_detected = True
                motion_start_time = current_time
                print(f"🔍 Object movement detected! Area: {int(total_area)}px²")
            
            last_motion_frame = current_frame.copy()
            stable_frames_count = 0
            status = "MOTION DETECTED"
            status_color = (0, 165, 255)
            
        else:
            # No significant motion
            if motion_detected:
                motion_duration = current_time - motion_start_time
                
                if motion_duration >= MIN_MOTION_DURATION:
                    stable_frames_count += 1
                    status = f"STABILIZING... {stable_frames_count}/{STABLE_FRAMES_REQUIRED}"
                    status_color = (0, 255, 255)
                    
                    # Check if scene is stable enough
                    if stable_frames_count >= STABLE_FRAMES_REQUIRED:
                        print(f"🔍 Scene stabilized after {motion_duration:.1f}s. Checking for object removal...")
                        
                        # Wait a bit more for complete stability
                        time.sleep(0.5)
                        
                        # Capture final stable frame
                        stable_frames = []
                        for _ in range(5):
                            ret, frame = cap.read()
                            if ret and frame.shape == reference_frame.shape:
                                stable_frames.append(frame)
                            time.sleep(0.05)  # Faster sampling
                        
                        if stable_frames:
                            try:
                                final_frame = np.median(stable_frames, axis=0).astype(np.uint8)
                                
                                # Detect humans in final frame for accurate masking
                                final_human_boxes = detect_humans(final_frame)
                                final_human_mask = create_human_mask(final_frame.shape, final_human_boxes, padding=50)
                                
                                # Check for removal
                                stolen, removal_area = check_object_removal(reference_frame, final_frame, final_human_mask)
                                
                                if stolen:
                                    print("🚨 THEFT DETECTED! Object removed from camera view!")
                                    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
                                    
                                    # Create before/after comparison
                                    h1, w1 = reference_frame.shape[:2]
                                    h2, w2 = final_frame.shape[:2]
                                    h = max(h1, h2)
                                    w = max(w1, w2)
                                    
                                    comparison = np.zeros((h, w1 + w2 + 20, 3), dtype=np.uint8)
                                    comparison[:h1, :w1] = cv2.resize(reference_frame, (w1, h1))
                                    comparison[:h2, w1 + 20:w1 + 20 + w2] = cv2.resize(final_frame, (w2, h2))
                                    
                                    # Add divider line
                                    cv2.line(comparison, (w1 + 10, 0), (w1 + 10, h), (255, 255, 255), 2)
                                    
                                    # Add labels
                                    cv2.putText(comparison, "BEFORE", (20, 40),
                                               cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 255, 0), 3)
                                    cv2.putText(comparison, "AFTER - OBJECT REMOVED!", (w1 + 40, 40),
                                               cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 255), 3)
                                    
                                    # Send alert
                                    send_telegram_alert(
                                        f"🚨 THEFT ALERT!\n\n"
                                        f"⏰ Time: {timestamp}\n"
                                        f"📍 Location: Monitored Area\n"
                                        f"⚠️ Object has been REMOVED from camera view!\n"
                                        f"🔍 Motion duration: {motion_duration:.1f}s\n"
                                        f"📊 Removal area: {int(removal_area)}px²",
                                        image=comparison
                                    )
                                    
                                    # Update reference to new state (object is gone)
                                    reference_frame = final_frame.copy()
                                    print("✅ Alert sent! Reference frame updated to new scene state.\n")
                                    print("📹 Monitoring resumed...\n")
                                else:
                                    print(f"✅ No theft detected. Removal area too small: {removal_area}px²\n")
                            
                            except Exception as e:
                                print(f"❌ Error during theft analysis: {e}")
                                import traceback
                                traceback.print_exc()
                        
                        # Reset state regardless
                        motion_detected = False
                        stable_frames_count = 0
                        last_motion_frame = None
                        status = "MONITORING"
                        status_color = (0, 255, 0)
                
                else:
                    # Motion too brief, ignore
                    if motion_duration < MIN_MOTION_DURATION:
                        print(f"⚠️ Motion too brief ({motion_duration:.1f}s), ignoring...")
                    motion_detected = False
                    stable_frames_count = 0
                    status = "MONITORING"
                    status_color = (0, 255, 0)
        
        # Display status overlay
        overlay = display_frame.copy()
        cv2.rectangle(overlay, (0, 0), (500, 120), (0, 0, 0), -1)
        cv2.addWeighted(overlay, 0.6, display_frame, 0.4, 0, display_frame)
        
        cv2.putText(display_frame, f"Status: {status}", (10, 30),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.7, status_color, 2)
        cv2.putText(display_frame, f"Motion Area: {int(total_area)}px²", (10, 60),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        cv2.putText(display_frame, f"Objects: {len(contours)} | Humans: {len(last_human_boxes)}", 
                   (10, 90), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        
        # Show feeds
        cv2.imshow("Theft Detection System - Object Removal Monitor", display_frame)
        cv2.imshow("Change Detection (Objects Only)", diff_mask)
        
        key = cv2.waitKey(1) & 0xFF
        if key == 27:  # ESC
            print("\n⏹️ Monitoring stopped by user")
            break
        elif key == ord('r'):  # Press 'r' to reset reference
            print("🔄 Resetting reference frame...")
            baseline_frames = []
            for _ in range(10):
                ret, frame = cap.read()
                if ret and frame.shape == reference_frame.shape:
                    baseline_frames.append(frame)
                time.sleep(0.1)
            if baseline_frames:
                reference_frame = np.median(baseline_frames, axis=0).astype(np.uint8)
                print("✅ Reference frame reset!\n")

    cap.release()
    cv2.destroyAllWindows()
    print("👋 System shutdown complete")

if __name__ == "__main__":
    find_motion()