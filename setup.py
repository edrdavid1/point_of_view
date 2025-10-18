from setuptools import setup

APP = ["app.py"]
DATA_FILES = []  # добавьте сюда пути к .svg, шрифтам, ресурсам
OPTIONS = {
    "argv_emulation": True,
    "iconfile": "AppIcon.icns",  # если есть
    "plist": {
        "CFBundleName": "Point of View",
        "CFBundleShortVersionString": "1.0",
        "CFBundleIdentifier": "com.yourcompany.pointofview",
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