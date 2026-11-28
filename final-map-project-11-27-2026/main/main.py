import pandas as pd, folium , AddresToCordinates, subprocess, threading, tempfile
from app import projectdata
from tkinter import filedialog
import sys
from pathlib import Path

FOLDER = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
URL = "http://127.0.0.1:5000/home"

def ObtainFilePath():
    print("Please select an Excel file.")
    # Open the windows file selector
    file_path = filedialog.askopenfilename(
        title="Select a File",
        filetypes=[("Excel Files", "*.xlsx")] #filter for Excel files
    )

def retriveFileInfo(InfoArray, File):# Obtains the Information from an exel file and puts it in the InfoArray array in the format "Student id" : [10001,10002,...].... so that InfoArray[Student ID][0] outputs 100001    
    for col in File.columns:
        InfoArray[str(col)] = File[col].tolist()
    
    return InfoArray

def setLowercase(Info):
    for x in range(len(Info)):
        for y in range(len(Info[x])):
            Info[x][y] = Info[x][y].lower()
    return Info

def main():
    FilePath = FOLDER / "TestData.csv"  # Test Data
    #FilePath = "TestData.csv"  # test
    File = pd.read_csv(FilePath)
    Info = retriveFileInfo(InfoArray={}, File=File)
    start = [39.8485887, -75.370312]

    threading.Timer(1.5, open_window).start()   # opens the window once the server is up
    projectdata(start, Info)                    # keep this as the last line


import tempfile

def open_window():
    temp_profile = Path(tempfile.gettempdir()) / "MyFlaskAppEdgeProfile"
    subprocess.Popen(
        f'start msedge --app={URL} --window-size=1280,800 --user-data-dir="{temp_profile}"',
        shell=True
    )

if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()
        input("\nPress Enter to close...")
