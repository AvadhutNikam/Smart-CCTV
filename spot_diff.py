import cv2
import numpy as np
from skimage.metrics import structural_similarity
from datetime import datetime
import os

# Ensure folder exists for evidence images
if not os.path.exists("stolen"):
    os.makedirs("stolen")


def preprocess_frame(frame):
    """Preprocess frame for better comparison"""
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    # Use bilateral filter to preserve edges while reducing noise
    blurred = cv2.bilateralFilter(gray, 9, 75, 75)
    return blurred


def detect_missing_regions(before, after):
    """
    Detect regions that exist in 'before' but are missing in 'after'
    This indicates object removal/theft
    """
    # Find edges in both frames
    edges_before = cv2.Canny(before, 50, 150)
    edges_after = cv2.Canny(after, 50, 150)
    
    # Dilate edges to make them more prominent
    kernel = np.ones((3, 3), np.uint8)
    edges_before = cv2.dilate(edges_before, kernel, iterations=2)
    edges_after = cv2.dilate(edges_after, kernel, iterations=2)
    
    # Find regions that had edges before but don't have them now
    missing_edges = cv2.bitwise_and(edges_before, cv2.bitwise_not(edges_after))
    
    return missing_edges


def detect_intensity_drop(before, after):
    """
    Detect regions where intensity significantly dropped
    (dark areas where objects used to be)
    """
    # Calculate difference (before - after)
    # Positive values mean the before image was brighter (object was there)
    diff = cv2.subtract(before, after)
    
    # Threshold to find significant drops
    _, intensity_drop = cv2.threshold(diff, 30, 255, cv2.THRESH_BINARY)
    
    return intensity_drop


def spot_diff(frame1, frame2, return_frame=False, min_area=500, ssim_threshold=0.95):
    """
    Enhanced theft detection - specifically detects when objects are REMOVED
    
    Args:
        frame1: Reference frame (before)
        frame2: Current frame (after)
        return_frame: If True, returns annotated frame
        min_area: Minimum contour area to consider as theft (default 500)
        ssim_threshold: SSIM threshold - lower means more different (default 0.95)
    
    Returns:
        If return_frame=True: (stolen_detected, annotated_frame)
        If return_frame=False: 1 if theft detected, 0 otherwise
    """
    
    # Preprocess frames
    g1 = preprocess_frame(frame1)
    g2 = preprocess_frame(frame2)
    
    # Method 1: Structural Similarity (SSIM)
    # Lower score means more difference
    ssim_score, ssim_diff = structural_similarity(g1, g2, full=True)
    ssim_diff = (1 - ssim_diff) * 255  # Invert so differences are bright
    ssim_diff = ssim_diff.astype("uint8")
    
    # Method 2: Detect missing edges (objects removed)
    missing_edges = detect_missing_regions(g1, g2)
    
    # Method 3: Detect intensity drops (where objects used to be)
    intensity_drop = detect_intensity_drop(g1, g2)
    
    # Method 4: Simple absolute difference
    abs_diff = cv2.absdiff(g1, g2)
    _, abs_diff_thresh = cv2.threshold(abs_diff, 35, 255, cv2.THRESH_BINARY)
    
    # Combine all methods - focus on REMOVAL detection
    # Weight missing edges heavily as they indicate object boundaries disappeared
    combined = cv2.addWeighted(missing_edges, 0.4, intensity_drop, 0.3, 0)
    combined = cv2.add(combined, cv2.multiply(abs_diff_thresh, 0.2))
    combined = cv2.add(combined, cv2.multiply(ssim_diff, 0.1))
    
    # Morphological operations to clean up and connect regions
    kernel_small = np.ones((3, 3), np.uint8)
    kernel_large = np.ones((7, 7), np.uint8)
    
    # Remove small noise
    combined = cv2.morphologyEx(combined, cv2.MORPH_OPEN, kernel_small, iterations=2)
    # Connect nearby regions
    combined = cv2.morphologyEx(combined, cv2.MORPH_CLOSE, kernel_large, iterations=2)
    # Dilate to make regions more prominent
    combined = cv2.dilate(combined, kernel_large, iterations=1)
    
    # Threshold the combined result
    _, thresh = cv2.threshold(combined, 50, 255, cv2.THRESH_BINARY)
    
    # Find contours of missing objects
    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    # Filter contours by area and shape
    valid_contours = []
    for contour in contours:
        area = cv2.contourArea(contour)
        
        # Must be larger than minimum area
        if area < min_area:
            continue
        
        # Filter out very thin/elongated shapes (likely noise or shadows)
        x, y, w, h = cv2.boundingRect(contour)
        aspect_ratio = max(w, h) / (min(w, h) + 1e-5)
        if aspect_ratio > 8:  # Too elongated
            continue
        
        # Check shape compactness
        perimeter = cv2.arcLength(contour, True)
        if perimeter > 0:
            circularity = 4 * np.pi * area / (perimeter * perimeter)
            if circularity < 0.05:  # Too scattered
                continue
        
        valid_contours.append(contour)
    
    # Calculate total change area
    total_change_area = sum(cv2.contourArea(c) for c in valid_contours)
    
    # Check SSIM score - lower means more different
    significant_difference = ssim_score < ssim_threshold
    
    # Determine if theft occurred
    theft_detected = False
    
    if valid_contours and significant_difference:
        # Additional check: ensure the change is substantial
        frame_area = frame1.shape[0] * frame1.shape[1]
        change_percentage = (total_change_area / frame_area) * 100
        
        # Theft if change is between 0.5% and 40% of frame
        # (too small = noise, too large = scene change/lighting)
        if 0.5 <= change_percentage <= 40:
            theft_detected = True
            
            print(f"🚨 THEFT DETECTED!")
            print(f"   SSIM Score: {ssim_score:.4f} (lower = more different)")
            print(f"   Changed Area: {int(total_change_area)}px² ({change_percentage:.2f}% of frame)")
            print(f"   Objects Missing: {len(valid_contours)}")
    
    # Create annotated frame if theft detected
    annotated_frame = None
    if theft_detected:
        annotated_frame = frame1.copy()
        
        # Draw bounding boxes around missing objects
        for i, contour in enumerate(valid_contours):
            x, y, w, h = cv2.boundingRect(contour)
            area = cv2.contourArea(contour)
            
            # Draw red rectangle
            cv2.rectangle(annotated_frame, (x, y), (x+w, y+h), (0, 0, 255), 3)
            
            # Add label
            label = f"MISSING #{i+1}"
            cv2.putText(annotated_frame, label, (x, y-10),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
            
            # Draw contour
            cv2.drawContours(annotated_frame, [contour], -1, (0, 255, 255), 2)
        
        # Add theft alert header
        cv2.rectangle(annotated_frame, (0, 0), (annotated_frame.shape[1], 60), (0, 0, 0), -1)
        cv2.putText(annotated_frame, "THEFT DETECTED!", (10, 40),
                   cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 255), 3)
        
        # Save evidence
        timestamp = datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
        filename = f"stolen/theft_{timestamp}.jpg"
        
        # Create comparison image (before | after | detection)
        h = max(frame1.shape[0], frame2.shape[0])
        w1, w2 = frame1.shape[1], frame2.shape[1]
        
        comparison = np.zeros((h, w1*2 + 20, 3), dtype=np.uint8)
        comparison[:frame1.shape[0], :w1] = frame1
        comparison[:frame2.shape[0], w1+20:] = annotated_frame
        
        # Add labels
        cv2.putText(comparison, "BEFORE", (20, 30),
                   cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
        cv2.putText(comparison, "AFTER - OBJECT MISSING", (w1+40, 30),
                   cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 0, 255), 2)
        
        # Add metrics
        metrics_text = [
            f"SSIM: {ssim_score:.3f}",
            f"Changed: {change_percentage:.1f}%",
            f"Missing Objects: {len(valid_contours)}"
        ]
        y_offset = h - 100
        for i, text in enumerate(metrics_text):
            cv2.putText(comparison, text, (20, y_offset + i*30),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
        
        cv2.imwrite(filename, comparison)
        print(f"✅ Evidence saved: {filename}\n")
    else:
        if valid_contours:
            print(f"ℹ️  Changes detected but not classified as theft")
            print(f"   SSIM: {ssim_score:.4f}, Contours: {len(valid_contours)}")
        else:
            print(f"✅ No significant changes detected (SSIM: {ssim_score:.4f})")
    
    # Return results
    if return_frame:
        return theft_detected, annotated_frame
    else:
        return 1 if theft_detected else 0


def test_spot_diff(image1_path, image2_path):
    """Test function to check theft detection on two images"""
    frame1 = cv2.imread(image1_path)
    frame2 = cv2.imread(image2_path)
    
    if frame1 is None or frame2 is None:
        print("❌ Error loading images")
        return
    
    # Resize if needed to match dimensions
    if frame1.shape != frame2.shape:
        frame2 = cv2.resize(frame2, (frame1.shape[1], frame1.shape[0]))
    
    stolen, annotated = spot_diff(frame1, frame2, return_frame=True)
    
    if stolen and annotated is not None:
        cv2.imshow("Theft Detection Result", annotated)
        cv2.waitKey(0)
        cv2.destroyAllWindows()
    
    return stolen


if __name__ == "__main__":
    # Example usage
    print("Theft Detection Module - spot_diff.py")
    print("=" * 50)
    print("This module detects when objects are REMOVED from a scene")
    print("Usage: stolen = spot_diff(before_frame, after_frame)")
    print("=" * 50)