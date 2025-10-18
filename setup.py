from setuptools import setup
import os

APP = ["app.py"]
# если файл шрифта присутствует — добавляем, иначе пустой список
font_file = "SpaceMono-Regular.ttf"
DATA_FILES = [font_file] if os.path.exists(font_file) else []

OPTIONS = {
    "argv_emulation": True,

    "iconfile": "icon.icns",
    "plist": {
        "CFBundleName": "Point of View",
        "CFBundleShortVersionString": "1.0",
        "CFBundleIdentifier": "david.murashka@stud.esdc.lt",
        "NSMicrophoneUsageDescription": "Приложение использует микрофон для записи заметок",
    },
    "packages": ["PyQt6", "soundcard", "macos_vibrancy"],
}

setup(
    app=APP,
    data_files=DATA_FILES,
    options={"py2app": OPTIONS},
    setup_requires=["py2app"],
)