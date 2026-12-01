import importlib.util
import subprocess
import sys

# Map the import name to the pip package name
REQUIRED_PACKAGES = {
    "folium": "folium",
    "flask": "Flask",
    "branca": "branca",
    "openpyxl": "openpyxl",
    "pandas": "pandas",
    "geopandas": "geopandas",
}

def check_and_install():
    missing = []

    for import_name, pip_name in REQUIRED_PACKAGES.items():
        if importlib.util.find_spec(import_name) is None:
            missing.append(pip_name)

    if not missing:
        print("All required libraries are already installed.")
        return

    print(f"Missing libraries detected: {', '.join(missing)}")
    print("Installing missing libraries...")

    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", *missing])
        print("Installation complete!")
    except subprocess.CalledProcessError as e:
        print(f"Error installing libraries: {e}")
        sys.exit(1)

if __name__ == "__main__":
    check_and_install()
