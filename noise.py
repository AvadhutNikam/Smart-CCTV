import sounddevice as sd
import numpy as np
import threading
import requests
import time
from scipy import stats  # For better noise stats

# Telegram credentials
TELEGRAM_BOT_TOKEN = "7912232674:AAExxDwNSh2SzuNISND5F9ROPavpODOerfU"
TELEGRAM_CHAT_ID = "2094376277"

# Audio parameters
RECORD_DURATION = 1.0  # seconds per recording (shorter for faster response)
FS = 44100    # sampling rate
BASELINE_DURATION = 3.0  # seconds for initial baseline noise
SENSITIVITY = 3.0  # Multiplier for dynamic threshold (e.g., baseline * sensitivity)
ALERT_COOLDOWN = 30  # seconds between alerts to avoid spam

# Global variables for state
baseline_rms = None
last_alert_time = 0

def send_telegram_alert(msg):
    """Send alert message to Telegram"""
    global last_alert_time
    current_time = time.time()
    if current_time - last_alert_time < ALERT_COOLDOWN:
        return False  # Skip if cooldown active
    
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    data = {"chat_id": TELEGRAM_CHAT_ID, "text": msg}
    try:
        response = requests.post(url, data=data)
        if response.status_code == 200:
            last_alert_time = current_time
            print(f"Alert sent: {msg}")
            return True
        else:
            print(f"Failed to send alert: HTTP {response.status_code}")
            return False
    except Exception as e:
        print("Error sending Telegram message:", e)
        return False

def compute_rms(audio):
    """Compute Root Mean Square for audio signal (better for sustained loudness)"""
    return np.sqrt(np.mean(audio ** 2))

def calibrate_baseline():
    """Record baseline noise and compute dynamic threshold"""
    global baseline_rms
    print(f"Calibrating baseline noise (recording {BASELINE_DURATION}s of silence)...")
    try:
        baseline_audio = sd.rec(int(BASELINE_DURATION * FS), samplerate=FS, channels=1)
        sd.wait()
        baseline_audio = baseline_audio.flatten()
        
        # Compute RMS and use it as baseline
        baseline_rms = compute_rms(baseline_audio)
        
        # Optional: use median for more robustness against outliers
        # baseline_rms = np.median([compute_rms(baseline_audio[i:i+int(0.5*FS)]) for i in range(0, len(baseline_audio), int(0.5*FS))])
        
        threshold = baseline_rms * SENSITIVITY
        print(f"Baseline RMS: {baseline_rms:.4f}, Dynamic Threshold: {threshold:.4f}")
        return threshold
    except Exception as e:
        print("Error calibrating baseline:", e)
        # Fallback to fixed threshold
        baseline_rms = 0.01
        return 0.3  # Original fixed threshold

def detect_sound(threshold):
    """Record audio and detect dangerous/loud sound using RMS"""
    global baseline_rms
    try:
        audio = sd.rec(int(RECORD_DURATION * FS), samplerate=FS, channels=1)
        sd.wait()
        audio = audio.flatten()
        
        rms = compute_rms(audio)
        max_amp = np.max(np.abs(audio))  # Keep max amp as secondary check
        
        print(f"RMS: {rms:.4f}, Max Amp: {max_amp:.2f}, Threshold: {threshold:.4f}")
        
        # Trigger if RMS exceeds threshold (primary) or max amp is very high
        if rms > threshold or max_amp > 0.8:  # High max amp for sudden peaks like gunshots
            alert_msg = (f"⚠️ ALERT: Dangerous sound detected!\n"
                        f"RMS: {rms:.4f}, Max Amp: {max_amp:.2f}\n"
                        f"Baseline: {baseline_rms:.4f}")
            send_telegram_alert(alert_msg)
            return True
        else:
            print("No dangerous sound detected.")
            return False
    except Exception as e:
        print("Error capturing audio:", e)
        return False

def continuous_detection():
    """Run continuous noise detection with calibration"""
    # Initial calibration
    threshold = calibrate_baseline()
    
    print("Starting continuous noise detection...")
    print("Press Ctrl+C to stop")
    
    try:
        while True:
            detect_sound(threshold)
            time.sleep(RECORD_DURATION + 0.5)  # Small gap between recordings
    except KeyboardInterrupt:
        print("Stopping noise detection...")

def run_noise_detection(single_shot=False):
    """Threadable function: single shot or continuous"""
    if single_shot:
        threshold = calibrate_baseline() if baseline_rms is None else baseline_rms * SENSITIVITY
        detect_sound(threshold)
    else:
        threading.Thread(target=continuous_detection, daemon=True).start()

if __name__ == "__main__":
    # For single shot: run_noise_detection(single_shot=True)
    # For continuous: 
    run_noise_detection(single_shot=False)