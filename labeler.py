import os
import csv
import glob
from datetime import datetime
import threading
import tkinter as tk
from tkinter import filedialog
from PIL import Image, ImageTk
import json

DATA_DIR = os.path.join('data', 'images', 'raw_uploads')
LOG_FILE = os.path.join('data', 'images', 'upload_log.json')

CSV_FILE = 'breaker_dataset.csv'
FIELDNAMES = ['filename', 'timestamp', 'country', 'panel_age', 'has_iga', 'iga_amp', 'has_ovp', 'has_rcd_si', 'mcb_values', 'num_mcbs', 'comments']

def get_country_from_log(filename, log_path=LOG_FILE):
    if not os.path.exists(log_path):
        return 'Unknown'
        
    try:
        with open(log_path, 'r', encoding='utf-8') as f:
            logs = json.load(f)
            
            # Search for the entry that matches our current filename
            for entry in logs:
                if entry.get('saved_filename') == filename:
                    return entry.get('country', 'Unknown')
                    
    except (json.JSONDecodeError, FileNotFoundError):
        pass
        
    return 'Unknown'

def get_unlabeled_images(data_dir):
    labeled_files = set()
    if os.path.exists(CSV_FILE):
        with open(CSV_FILE, mode='r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                labeled_files.add(row['filename'])
                
    all_images = []
    # Add different standard image extensions
    for ext in ('*.jpg', '*.jpeg', '*.png', '*.JPG', '*.JPEG', '*.PNG'):
        all_images.extend(glob.glob(os.path.join(data_dir, ext)))
        
    unlabeled = [img for img in all_images if os.path.basename(img) not in labeled_files]
    return sorted(unlabeled)

def save_annotation(data, filename):
    file_exists = os.path.exists(CSV_FILE)
    
    # Check if a country was provided explicitly by the user, otherwise try JSON log
    country = data.get('country', '')
    if not country or country == 'Unknown':
        country = get_country_from_log(filename)
        
        # Optional fallback exactly as you had it before, just in case! 
        if country == 'Unknown':
            parts = filename.split('_')
            country = parts[0] if len(parts) > 1 else 'Unknown'
    
    mcb_values = data.get('mcb_values', '').strip()
    if mcb_values:
        # Number of MCBs by splitting commas and filtering out empty strings
        num_mcbs = len([x for x in mcb_values.split(',') if x.strip()])
    else:
        num_mcbs = 0
        
    row = {
        'filename': filename,
        'timestamp': datetime.now().isoformat(timespec='seconds'),
        'country': country,
        'panel_age': data.get('panel_age', ''),
        'has_iga': data.get('has_iga', ''),
        'iga_amp': data.get('iga_amp', ''),
        'has_ovp': data.get('has_ovp', ''),
        'has_rcd_si': data.get('has_rcd_si', ''),
        'mcb_values': mcb_values,
        'num_mcbs': num_mcbs,
        'comments': data.get('comments', '')
    }
    
    with open(CSV_FILE, mode='a', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
        if not file_exists:
            writer.writeheader()
        writer.writerow(row)

class LabelerApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Breaker Labeler Image Viewer")
        self.root.geometry("800x800")
        
        # Bring window to front so dialog is visible
        self.root.attributes('-topmost', True)
        
        self.data_dir = filedialog.askdirectory(
            initialdir=r"Z:\project_breaker\raw_uploads",
            title="Select Image Folder"
        )
        self.root.attributes('-topmost', False)
        
        if not self.data_dir:
            print("No folder selected. Exiting...")
            os._exit(0)
            
        # Handle the user closing the window via the 'X' button
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        
        self.label = tk.Label(self.root)
        self.label.pack(expand=True, fill="both")
        
        self.unlabeled_images = get_unlabeled_images(self.data_dir)
        self.photo = None
        
        # We start the CLI loop in a daemon thread so it runs alongside the UI
        self.cli_thread = threading.Thread(target=self.cli_loop, daemon=True)
        
    def on_close(self):
        print("\n[GUI Closed] Exiting safely...")
        os._exit(0)
        
    def show_image(self, path):
        try:
            img = Image.open(path)
            # Resize image to fit inside 800x800 bounding box, maintaining aspect ratio
            img.thumbnail((800, 800))
            self.photo = ImageTk.PhotoImage(img)
            self.label.config(image=self.photo)
        except Exception as e:
            print(f"\n[Error] Could not load image {path}: {e}")
            
    def cli_loop(self):
        if not self.unlabeled_images:
            print(f"No unlabeled images found in '{self.data_dir}'.")
            print("Please add images to continue.")
            self.root.after(0, self.root.destroy)
            return
            
        print(f"Found {len(self.unlabeled_images)} unlabeled image(s).")
        
        for img_path in self.unlabeled_images:
            filename = os.path.basename(img_path)
            
            # Request the main thread to update the image
            self.root.after(0, self.show_image, img_path)
            
            print(f"\n{'='*50}")
            print(f"Current Image: {filename}")
            print(f"{'='*50}")
            
            action = input("Press 's' to skip, 'q' to save and quit, or ENTER to label: ").strip().lower()
            
            if action == 'q':
                print("Quitting safely...")
                self.root.after(0, self.root.destroy)
                return
            elif action == 's':
                print(f"Skipping {filename}...")
                continue
                
            try:
                # Try to get the dynamic log path matching the selected data_dir
                log_path = os.path.join(os.path.dirname(self.data_dir), 'upload_log.json')
                if not os.path.exists(log_path):
                    log_path = LOG_FILE
                    
                guessed_country = get_country_from_log(filename, log_path)
                if guessed_country == 'Unknown':
                    parts = filename.split('_')
                    guessed_country = parts[0] if len(parts) > 1 else 'Unknown'

                # Data entry
                print("\n--- Enter Data (Leave blank if unknown) ---")
                
                print(f"Detected Country: {guessed_country}")
                c_in = input(f"Select Country (e.g. ES, PT, FR) [Press ENTER for {guessed_country}]: ").strip()
                country = c_in if c_in else guessed_country

                has_iga = input("IGA Check - has_iga (0/1): ").strip()
                iga_amp = input("IGA Check - iga_amp (integer, e.g., 25, 40): ").strip()
                has_ovp = input("Protection - has_ovp (0/1): ").strip()
                has_rcd_si = input("Protection - has_rcd_si (0/1): ").strip()
                mcb_values = input("Breaker Array - mcb_values (amperages separated by commas, e.g., '10,16,16,20'): ").strip()
                comments = input("Expert Note - comments: ").strip()
                
                print("\nOptions for panel_age:")
                print("1: < 5 años")
                print("2: 5-10 años")
                print("3: 10-15 años")
                print("4: 15 años")
                age_idx = input("Select panel age (1-4) [Leave blank if unknown]: ").strip()
                panel_age = ""
                if age_idx == '1': panel_age = "< 5 años"
                elif age_idx == '2': panel_age = "5-10 años"
                elif age_idx == '3': panel_age = "10-15 años"
                elif age_idx == '4': panel_age = "15 años"
                
                data = {
                    'country': country,
                    'panel_age': panel_age,
                    'has_iga': has_iga,
                    'iga_amp': iga_amp,
                    'has_ovp': has_ovp,
                    'has_rcd_si': has_rcd_si,
                    'mcb_values': mcb_values,
                    'comments': comments
                }
                
                save_annotation(data, filename)
                print(f"[Success] Saved data for {filename}.")
                
            except Exception as e:
                print(f"[Error] Failed to save data: {e}")
                
        print("\nAll available images have been processed!")
        self.root.after(0, self.root.destroy)

    def run(self):
        self.cli_thread.start()
        # Start the Tkinter event loop on the main thread
        self.root.mainloop()

if __name__ == '__main__':
    app = LabelerApp()
    app.run()
