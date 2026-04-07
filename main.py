import tkinter as tk
import tkinter.font as font
from tkinter import ttk
from in_out import in_out
from noise import run_noise_detection
from record import record_auto
from PIL import Image, ImageTk
from find_motion import find_motion
from identify import maincall
from fire_detection import detect_fire
import threading

# Create main window
window = tk.Tk()
window.title("Smart CCTV - Intelligent Surveillance")
window.iconphoto(False, tk.PhotoImage(file='mn.png'))
window.geometry('1200x800')
window.minsize(1000, 700)  # Set minimum window size

# Store original background image
original_bg_image = None
bg_photo = None
bg_label = None

# Load and set background image
try:
    original_bg_image = Image.open('icons/background.png')
    bg_photo = ImageTk.PhotoImage(original_bg_image.resize((1200, 800), Image.LANCZOS))
    
    # Create background label
    bg_label = tk.Label(window, image=bg_photo)
    bg_label.image = bg_photo  # Keep reference
    bg_label.place(x=0, y=0, relwidth=1, relheight=1)
    
    BG_COLOR = '#3d4f5c'  # Dark blue-gray from background
except:
    # Fallback to gradient background if image not found
    window.configure(bg='#f0f2f5')
    BG_COLOR = '#f0f2f5'

# Function to handle window resize
def on_window_resize(event):
    if original_bg_image and bg_label and event.widget == window:
        # Resize background image
        new_width = event.width
        new_height = event.height
        resized_bg = original_bg_image.resize((new_width, new_height), Image.LANCZOS)
        new_bg_photo = ImageTk.PhotoImage(resized_bg)
        bg_label.configure(image=new_bg_photo)
        bg_label.image = new_bg_photo

# Bind resize event
window.bind('<Configure>', on_window_resize)

# Tooltip class for hover information
class ToolTip:
    def __init__(self, widget, text, detailed_info):
        self.widget = widget
        self.text = text
        self.detailed_info = detailed_info
        self.tooltip_window = None
        self.show_timer = None
        
    def show_tooltip(self, event=None):
        if self.tooltip_window:
            return
        
        # Get widget position - position to the right side
        x = self.widget.winfo_rootx() + self.widget.winfo_width() + 15
        y = self.widget.winfo_rooty()
        
        # Create tooltip window
        self.tooltip_window = tk.Toplevel(self.widget)
        self.tooltip_window.wm_overrideredirect(True)
        self.tooltip_window.wm_geometry(f"+{x}+{y}")
        
        # Create tooltip frame with shadow effect
        shadow_frame = tk.Frame(self.tooltip_window, bg='#888', bd=0)
        shadow_frame.pack(fill='both', expand=True)
        
        tooltip_frame = tk.Frame(shadow_frame, bg='white', relief='flat', bd=2,
                                highlightbackground='#333', highlightthickness=1)
        tooltip_frame.pack(fill='both', expand=True, padx=2, pady=2)
        
        # Title
        title_font = font.Font(size=12, weight='bold', family='Segoe UI')
        title_label = tk.Label(tooltip_frame, text=self.text, font=title_font,
                              bg='white', fg='#333', anchor='w')
        title_label.pack(fill='x', padx=15, pady=(12, 5))
        
        # Separator
        separator = tk.Frame(tooltip_frame, bg='#e0e0e0', height=1)
        separator.pack(fill='x', padx=15, pady=5)
        
        # Detailed information
        info_font = font.Font(size=10, family='Segoe UI')
        info_label = tk.Label(tooltip_frame, text=self.detailed_info, font=info_font,
                             bg='white', fg='#666', justify='left', anchor='w',
                             wraplength=350)
        info_label.pack(fill='both', padx=15, pady=(5, 12))
        
    def hide_tooltip(self, event=None):
        if self.show_timer:
            self.widget.after_cancel(self.show_timer)
            self.show_timer = None
        
        if self.tooltip_window:
            self.tooltip_window.destroy()
            self.tooltip_window = None
    
    def schedule_show(self, event=None):
        self.show_timer = self.widget.after(300, self.show_tooltip)

# Custom styles
style = ttk.Style()
style.theme_use('clam')

# Main container with padding
main_container = tk.Frame(window, bg=BG_COLOR)
main_container.place(x=0, y=0, relwidth=1, relheight=1)

# ========== HEADER SECTION ==========
header_frame = tk.Frame(main_container, bg='white', relief='flat', bd=0, height=140)
header_frame.pack(fill='x', pady=(30, 20), padx=30)
header_frame.pack_propagate(False)  # Maintain fixed height

# Add shadow effect to header
header_shadow = tk.Frame(main_container, bg='#e0e0e0', height=2)
header_shadow.place(in_=header_frame, rely=1.0, relwidth=1.0)

# Logo and title section
logo_section = tk.Frame(header_frame, bg='white')
logo_section.place(relx=0.5, rely=0.5, anchor='center')

# App icon/logo - Fixed size that fits within header
icon_img = Image.open('icons/main logo.png')
icon_img = icon_img.resize((350, 400), Image.LANCZOS)  # Fixed size: width=450, height=110
icon = ImageTk.PhotoImage(icon_img)
label_icon = tk.Label(logo_section, image=icon, bg='white')
label_icon.image = icon  # Keep reference
label_icon.pack()

# ========== BUTTON GRID SECTION ==========
button_container = tk.Frame(main_container, bg=BG_COLOR)
button_container.pack(expand=True, padx=30)

# Load and resize icons
def load_icon(path, size=(50, 50)):
    img = Image.open(path)
    img = img.resize(size, Image.LANCZOS)
    return ImageTk.PhotoImage(img)

btn1_image = load_icon('icons/lamp.png')
btn2_image = load_icon('icons/security-camera.png')
btn3_image = load_icon('icons/rectangle-of-cutted-line-geometrical-shape.png')
btn4_image = load_icon('icons/incognito.png')
btn5_image = load_icon('icons/recording.png')
btn6_image = load_icon('icons/recording.png')
btn7_image = load_icon('icons/exit.png', (40, 40))

# Modern card-style button class with tooltip
class ModernButton(tk.Frame):
    def __init__(self, parent, text, color, command, icon, row, col, description="", tooltip_info=""):
        super().__init__(parent, bg='white', relief='flat', bd=0)
        
        self.color = color
        self.command = command
        self.is_hovered = False
        
        # Main button frame
        self.btn_frame = tk.Frame(self, bg='white', cursor='hand2')
        self.btn_frame.pack(fill='both', expand=True, padx=3, pady=3)
        
        # Color accent bar at top
        accent = tk.Frame(self.btn_frame, bg=color, height=5)
        accent.pack(fill='x')
        
        # Content area
        content = tk.Frame(self.btn_frame, bg='white')
        content.pack(fill='both', expand=True, padx=20, pady=20)
        
        # Icon
        icon_label = tk.Label(content, image=icon, bg='white')
        icon_label.image = icon  # Keep reference
        icon_label.pack(pady=(10, 15))
        
        # Title
        title_font = font.Font(size=18, weight='bold', family='Segoe UI')
        title_label = tk.Label(content, text=text, font=title_font, 
                              fg='#333', bg='white')
        title_label.pack()
        
        # Description
        if description:
            desc_font = font.Font(size=10, family='Segoe UI')
            desc_label = tk.Label(content, text=description, font=desc_font,
                                 fg='#666', bg='white', wraplength=180)
            desc_label.pack(pady=(5, 10))
        
        # Status indicator
        self.status_dot = tk.Canvas(self.btn_frame, width=12, height=12, 
                                   bg='white', highlightthickness=0)
        self.status_dot.place(x=15, y=15)
        self.status_dot.create_oval(2, 2, 10, 10, fill='#e0e0e0', outline='')
        
        # Create tooltip
        if tooltip_info:
            self.tooltip = ToolTip(self, text, tooltip_info)
        
        # Bind hover and click events
        for widget in [self, self.btn_frame, content, icon_label, title_label]:
            widget.bind('<Enter>', self.on_enter)
            widget.bind('<Leave>', self.on_leave)
            widget.bind('<Button-1>', self.on_click)
        
        # Shadow effect
        self.configure(relief='flat', bd=1, highlightbackground='#e0e0e0', 
                      highlightthickness=1)
        
        # Grid placement
        self.grid(row=row, column=col, padx=15, pady=15, sticky='nsew')
        self.configure(width=250, height=220)
        self.grid_propagate(False)
    
    def on_enter(self, e):
        self.configure(highlightbackground=self.color, highlightthickness=2)
        self.is_hovered = True
        if hasattr(self, 'tooltip'):
            self.tooltip.schedule_show()
    
    def on_leave(self, e):
        self.configure(highlightbackground='#e0e0e0', highlightthickness=1)
        self.is_hovered = False
        if hasattr(self, 'tooltip'):
            self.tooltip.hide_tooltip()
    
    def on_click(self, e):
        # Hide tooltip on click
        if hasattr(self, 'tooltip'):
            self.tooltip.hide_tooltip()
        
        # Visual feedback
        self.btn_frame.configure(bg='#f5f5f5')
        self.after(100, lambda: self.btn_frame.configure(bg='white'))
        
        # Activate status indicator
        self.status_dot.delete('all')
        self.status_dot.create_oval(2, 2, 10, 10, fill='#4caf50', outline='')
        
        # Execute command
        if self.command:
            self.command()

# Create button grid
buttons_grid = tk.Frame(button_container, bg=BG_COLOR)
buttons_grid.pack()

# Configure grid weights for responsiveness
for i in range(3):
    buttons_grid.grid_columnconfigure(i, weight=1)
for i in range(3):
    buttons_grid.grid_rowconfigure(i, weight=1)

# Create buttons with descriptions and detailed tooltips
btn1 = ModernButton(buttons_grid, "Monitor", "#ffd700",
                   lambda: threading.Thread(target=find_motion, daemon=True).start(),
                   btn1_image, 0, 0, "Monitor",
                        "Real-time surveillance and motion tracking.\n\n"
                        "• Activates live camera monitoring\n"
                        "• Detects and tracks motion in real time\n"
                        "• Highlights moving objects with bounding boxes\n"
                        "• Can trigger alerts or recordings on motion\n"
                        "• Supports continuous 24/7 surveillance mode"
)

btn2 = ModernButton(buttons_grid, "Identify", "#ff5252",
                   maincall, btn6_image, 0, 1, "Identify",
                        "Facial recognition and intruder detection.\n\n"
                        "• Scans faces in the camera view\n"
                        "• Matches against stored database\n"
                        "• Identifies known individuals\n"
                        "• Alerts when unknown/intruder detected\n"
                        "• Useful for access control and security")

btn3 = ModernButton(buttons_grid, "Fire Alert", "#ff4500",
                   detect_fire, btn3_image, 0, 2, "Fire Detection",
                   "Intelligent fire detection system.\n\n"
                   "• Detects fire using color analysis\n"
                   "• Monitors red/orange/yellow flames\n"
                   "• Sends instant Telegram alerts\n"
                   "• Saves fire evidence with timestamps\n"
                   "• Requires 5 frames to confirm fire (reduces false alarms)")

btn4 = ModernButton(buttons_grid, "Noise", "#2196f3",
                   run_noise_detection, btn2_image, 1, 0, "Noise",
                    "Sound-based security detection system.\n\n"
                        "• Monitors surrounding environment sounds\n"
                        "• Detects unusual or loud noises\n"
                        "• Triggers alerts on suspicious audio activity\n"
                        "• Helps identify break-ins or dangerous events")

btn5 = ModernButton(buttons_grid, "In Out", "#9c27b0",
                   in_out, btn4_image, 1, 1, "In Out",
                        "Entry and exit tracking system.\n\n"
                        "• Monitors people entering and leaving\n"
                        "• Keeps count of total entries and exits\n"
                        "• Helps detect unusual crowd movement\n"
                        "• Useful for security and attendance tracking")

btn6 = ModernButton(buttons_grid, "Record", "#f44336",
                   record_auto, btn5_image, 1, 2, "Record",
                    "Automatic video recording system.\n\n"
                        "• Captures and saves live footage\n"
                        "• Adds timestamp to every frame\n"
                        "• Stores recordings for future review\n"
                        "• Can be triggered manually or by events")

# ========== EXIT BUTTON ==========
exit_frame = tk.Frame(button_container, bg=BG_COLOR)
exit_frame.pack(pady=(30, 0))

exit_btn = tk.Button(exit_frame, text="  Exit System", image=btn7_image, 
                    compound='left', command=window.quit,
                    font=font.Font(size=14, weight='bold', family='Segoe UI'),
                    fg='white', bg='#f44336', activebackground='#d32f2f',
                    relief='flat', bd=0, padx=30, pady=15, cursor='hand2')
exit_btn.image = btn7_image  # Keep reference
exit_btn.pack()

# Tooltip for exit button
exit_tooltip = ToolTip(exit_btn, "Exit System",
                      "Closes the Smart CCTV application.\n\n"
                      "• Stops all active monitoring\n"
                      "• Saves current settings\n"
                      "• Closes camera connections\n"
                      "• Exits the program safely")

# Hover effect for exit button
def exit_hover(e):
    exit_btn.configure(bg='#d32f2f')
    exit_tooltip.schedule_show()

def exit_leave(e):
    exit_btn.configure(bg='#f44336')
    exit_tooltip.hide_tooltip()

exit_btn.bind('<Enter>', exit_hover)
exit_btn.bind('<Leave>', exit_leave)

# ========== FOOTER ==========
footer = tk.Label(main_container, text="© 2025 Smart CCTV System | Version 2.0 | Hover over buttons for details",
                 font=font.Font(size=9, family='Segoe UI'), fg='#ccc', bg=BG_COLOR)
footer.pack(side='bottom', pady=(20, 30))

# Center window on screen
window.update_idletasks()
width = window.winfo_width()
height = window.winfo_height()
x = (window.winfo_screenwidth() // 2) - (width // 2)
y = (window.winfo_screenheight() // 2) - (height // 2)
window.geometry(f'{width}x{height}+{x}+{y}')

window.mainloop()