import cv2
import os
import numpy as np
import tkinter as tk
import tkinter.font as font
import threading
import json
from tkinter import simpledialog, messagebox

DATASET_DIR = "persons"
MODEL_FILE = "model.yml"
CASCADE_FILE = "haarcascade_frontalface_default.xml"
LABELS_FILE = "labels.json"

# Ensure persons folder exists
os.makedirs(DATASET_DIR, exist_ok=True)


# ---------------- Utility: Load/Save Labels ---------------- #
def load_labels():
    if os.path.exists(LABELS_FILE):
        with open(LABELS_FILE, "r") as f:
            return json.load(f)
    return {}


def save_labels(labels):
    with open(LABELS_FILE, "w") as f:
        json.dump(labels, f, indent=2)


def get_next_user_id():
    """Get the next available user ID"""
    labels = load_labels()
    if not labels:
        return 1
    return max([int(k) for k in labels.keys()]) + 1


# ---------------- Data Collection ---------------- #
def collect_data_thread(name, user_id):
    count = 1
    cap = cv2.VideoCapture(0)
    cascade = cv2.CascadeClassifier(CASCADE_FILE)

    # Save mapping name ↔ ID
    labels = load_labels()
    labels[str(user_id)] = name
    save_labels(labels)

    print(f"\n[INFO] Collecting samples for '{name}' (ID: {user_id})")
    print("[INFO] Please move your face slowly in different angles.")
    print("[INFO] Try different expressions and lighting conditions.")
    print("[INFO] Press ESC to stop early or wait for 150 samples.\n")

    samples_collected = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            continue

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        # Enhanced face detection
        faces = cascade.detectMultiScale(
            gray, 
            scaleFactor=1.3,
            minNeighbors=5,
            minSize=(100, 100)
        )

        for x, y, w, h in faces:
            # Extract and preprocess ROI
            roi = gray[y:y + h, x:x + w]
            
            # Apply histogram equalization
            roi = cv2.equalizeHist(roi)
            
            # Resize to consistent size
            roi = cv2.resize(roi, (200, 200))

            # Save with user_id in filename
            filename = f"{DATASET_DIR}/{name}_{user_id}_{count}.jpg"
            cv2.imwrite(filename, roi)
            count += 1
            samples_collected += 1

            cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 2)
            cv2.putText(frame, f"{name} - Samples: {samples_collected}/150", 
                       (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            cv2.putText(frame, "Press ESC to finish", 
                       (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

        cv2.imshow("Collecting Data", frame)

        if cv2.waitKey(1) == 27 or samples_collected >= 150:
            break

    cap.release()
    cv2.destroyAllWindows()
    print(f"[INFO] Collected {samples_collected} samples for '{name}'")
    
    # Retrain model with all collected data
    train()
    messagebox.showinfo("Success", f"Successfully added {name} with {samples_collected} samples!")


def collect_data():
    """Collect data for a new person"""
    name = simpledialog.askstring("Add New Person", "Enter name of person:")
    
    if not name:
        return
    
    # Check if name already exists
    labels = load_labels()
    existing_names = list(labels.values())
    
    if name in existing_names:
        response = messagebox.askyesno(
            "Name Exists", 
            f"'{name}' already exists. Do you want to add more samples for this person?"
        )
        if response:
            # Find existing ID for this name
            user_id = [int(k) for k, v in labels.items() if v == name][0]
        else:
            return
    else:
        # Get next available ID
        user_id = get_next_user_id()
    
    print(f"[INFO] Assigning ID {user_id} to {name}")

    thread = threading.Thread(target=collect_data_thread, args=(name, user_id))
    thread.start()


# ---------------- Training ---------------- #
def train():
    print("\n[INFO] Training model with all collected data...")

    # Create recognizer with optimized parameters
    recog = cv2.face.LBPHFaceRecognizer_create(
        radius=2,
        neighbors=8,
        grid_x=8,
        grid_y=8
    )
    
    faces = []
    ids = []
    labels = load_labels()

    if not os.path.exists(DATASET_DIR) or not os.listdir(DATASET_DIR):
        print("[WARN] No data found for training!")
        return

    # Load all images from dataset
    for file in os.listdir(DATASET_DIR):
        if not file.endswith('.jpg'):
            continue
            
        path = os.path.join(DATASET_DIR, file)
        img = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
        
        if img is None:
            continue

        try:
            # Parse filename: name_id_count.jpg
            parts = file.replace('.jpg', '').split('_')
            if len(parts) >= 2:
                user_id = int(parts[1])
            else:
                # Old format compatibility
                user_id = int(file.split("-")[2].split(".")[0])
            
            # Apply histogram equalization
            img = cv2.equalizeHist(img)
            
            faces.append(img)
            ids.append(user_id)
        except Exception as e:
            print(f"[WARN] Skipping file {file}: {e}")
            continue

    if len(faces) == 0:
        print("[ERROR] No valid training data found!")
        messagebox.showerror("Error", "No training data found. Please add members first.")
        return

    # Train the model
    recog.train(faces, np.array(ids))
    recog.save(MODEL_FILE)
    
    unique_ids = len(set(ids))
    print(f"[INFO] Training complete!")
    print(f"[INFO] Trained with {len(faces)} samples from {unique_ids} person(s)")
    print(f"[INFO] Registered persons: {', '.join(labels.values())}\n")


# ---------------- Recognition ---------------- #
def identify_thread():
    if not os.path.exists(MODEL_FILE):
        print("[ERROR] Model not found. Please add members first.")
        messagebox.showwarning("Warning", "No trained model found!\nPlease add members first using 'Add Member' button.")
        return

    # Load labels
    labels = load_labels()
    if not labels:
        print("[ERROR] No labels found!")
        messagebox.showerror("Error", "No registered persons found!")
        return

    print(f"\n[INFO] Loaded {len(labels)} registered person(s):")
    for user_id, name in labels.items():
        print(f"  - ID {user_id}: {name}")

    # Create recognizer with same parameters
    recog = cv2.face.LBPHFaceRecognizer_create(
        radius=2,
        neighbors=8,
        grid_x=8,
        grid_y=8
    )
    recog.read(MODEL_FILE)
    
    cascade = cv2.CascadeClassifier(CASCADE_FILE)
    cap = cv2.VideoCapture(0)

    # Recognition tracking
    face_history = {}
    HISTORY_SIZE = 10
    CONFIDENCE_THRESHOLD = 85

    print("[INFO] Starting face recognition...")
    print("[INFO] Press ESC to stop.\n")

    frame_count = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            continue

        frame_count += 1
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        # Detect faces
        faces = cascade.detectMultiScale(
            gray, 
            scaleFactor=1.2,
            minNeighbors=5,
            minSize=(100, 100)
        )

        current_faces = []

        for i, (x, y, w, h) in enumerate(faces):
            # Extract and preprocess ROI
            roi = gray[y:y + h, x:x + w]
            roi = cv2.equalizeHist(roi)
            roi = cv2.resize(roi, (200, 200))

            # Predict
            label, confidence = recog.predict(roi)
            
            # Track face position
            face_id = f"face_{i}"
            current_faces.append(face_id)
            
            if face_id not in face_history:
                face_history[face_id] = []
            
            face_history[face_id].append({
                'label': label,
                'confidence': confidence,
                'pos': (x, y)
            })
            
            if len(face_history[face_id]) > HISTORY_SIZE:
                face_history[face_id].pop(0)

            # Analyze history for stable prediction
            if len(face_history[face_id]) >= 3:
                recent = face_history[face_id][-5:]
                avg_confidence = np.mean([r['confidence'] for r in recent])
                labels_in_recent = [r['label'] for r in recent]
                most_common = max(set(labels_in_recent), key=labels_in_recent.count)
                
                final_label = most_common
                final_confidence = avg_confidence
            else:
                final_label = label
                final_confidence = confidence

            # Display result
            if final_confidence < CONFIDENCE_THRESHOLD:
                name = labels.get(str(final_label), "Unknown")
                display_text = f"{name} ({int(final_confidence)})"
                color = (0, 255, 0)
            else:
                name = "Unknown"
                display_text = f"Unknown ({int(final_confidence)})"
                color = (0, 0, 255)

            # Draw rectangle and text
            cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)
            cv2.putText(frame, display_text, (x, y - 10), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)

        # Clean up history for faces no longer detected
        face_history = {k: face_history[k] for k in current_faces if k in face_history}

        # Display info
        info_text = f"Registered: {len(labels)} person(s) | Detected: {len(faces)} face(s)"
        cv2.putText(frame, info_text, (10, frame.shape[0] - 10),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

        cv2.imshow("Face Recognition - Press ESC to stop", frame)
        
        if cv2.waitKey(1) == 27:
            break

    cap.release()
    cv2.destroyAllWindows()
    print("[INFO] Recognition stopped.\n")


def identify():
    thread = threading.Thread(target=identify_thread)
    thread.start()


# ---------------- Retrain Function ---------------- #
def retrain_model():
    """Retrain the model with all existing data"""
    response = messagebox.askyesno(
        "Retrain Model", 
        "This will retrain the model with all collected samples.\nContinue?"
    )
    if response:
        thread = threading.Thread(target=train)
        thread.start()


# ---------------- View Registered Persons ---------------- #
def view_persons():
    """Display all registered persons"""
    labels = load_labels()
    if not labels:
        messagebox.showinfo("No Persons", "No persons registered yet!")
        return
    
    persons_list = "\n".join([f"ID {uid}: {name}" for uid, name in labels.items()])
    messagebox.showinfo("Registered Persons", f"Total: {len(labels)} person(s)\n\n{persons_list}")


# ---------------- GUI ---------------- #
def maincall():
    root = tk.Tk()
    root.geometry("600x300")
    root.title("Smart CCTV - Face Recognition System")
    root.configure(bg='#2c3e50')

    # Title
    label = tk.Label(root, text="Face Recognition System", 
                    bg='#2c3e50', fg='white')
    label_font = font.Font(size=20, weight='bold')
    label['font'] = label_font
    label.pack(pady=20)

    btn_font = font.Font(size=12)

    # Button frame
    btn_frame = tk.Frame(root, bg='#2c3e50')
    btn_frame.pack(pady=10)

    # Add Member button
    button1 = tk.Button(btn_frame, text="➕ Add Member",
                        command=collect_data, height=2, width=18,
                        bg='#27ae60', fg='white', font=btn_font)
    button1.grid(row=0, column=0, padx=10, pady=5)

    # Start Recognition button
    button2 = tk.Button(btn_frame, text="🎥 Start Recognition",
                        command=identify, height=2, width=18,
                        bg='#3498db', fg='white', font=btn_font)
    button2.grid(row=0, column=1, padx=10, pady=5)

    # View Persons button
    button3 = tk.Button(btn_frame, text="👥 View Persons",
                        command=view_persons, height=2, width=18,
                        bg='#9b59b6', fg='white', font=btn_font)
    button3.grid(row=1, column=0, padx=10, pady=5)

    # Retrain Model button
    button4 = tk.Button(btn_frame, text="🔄 Retrain Model",
                        command=retrain_model, height=2, width=18,
                        bg='#e67e22', fg='white', font=btn_font)
    button4.grid(row=1, column=1, padx=10, pady=5)

    # Status label
    status = tk.Label(root, text="Ready", bg='#2c3e50', fg='#ecf0f1')
    status_font = font.Font(size=10)
    status['font'] = status_font
    status.pack(pady=10)

    root.mainloop()


if __name__ == "__main__":
    maincall()