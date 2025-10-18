# Point of View

Локальное macOS-приложение для записи аудио и транскрипции (PyQt6).

Ключевые файлы
- app.py — основной GUI.
- audio_capture.py, transcriber.py, notes.py — локальные модули.
- setup.py — конфигурация py2app.
- build_mac.sh — скрипт для сборки (py2app / pyinstaller).
- scripts/run_vulture.py — скан мёртвого кода (исключает .venv).

Подготовка и пуш (рекомендуемая последовательность)
1. Создать ветку и сделать резервную фиксацию:
   git init           # только если репо ещё не инициализировано
   git checkout -b cleanup/prep
   git add .
   git commit -m "chore: baseline before cleanup"

2. Удалить виртуальное окружение из индекса (если попало в git):
   git rm -r --cached .venv || true
   echo ".venv/" >> .gitignore

3. Установить зависимости локально:
   ./build_mac.sh prereqs   # или вручную: python3 -m venv .venv; source .venv/bin/activate; pip install -r requirements.txt

Очистка кода (рекомендации)
- Удалить неиспользуемые импорты:
  source .venv/bin/activate
  pip install -r requirements-dev.txt
  autoflake --in-place --remove-all-unused-imports --remove-unused-variables -r --exclude ".venv" .

- Прогнать автофиксы:
  ruff check . --fix

- Запустить Vulture и вручную проверить результат:
  python3 scripts/run_vulture.py

Сборка .app (macOS)
- Подготовьте AppIcon.icns (см. README старой версии или AppIcon.co).
- Собрать через py2app:
  source .venv/bin/activate
  python3 setup.py py2app
- Альтернатива PyInstaller:
  ./build_mac.sh pyinstaller

Примечания
- Не добавляйте .venv в репозиторий.
- Проверьте Info.plist (NSMicrophoneUsageDescription) перед релизом.
- Тестируйте GUI вручную после любых автоматических изменений.

Если хотите, сделаю:
- 1) применю autoflake + ruff и покажу diff; или
- 2) подготовлю коммит/PR с файлами выше и очисткой .venv из индекса.

Выберите: "1" — применяй автоочистку и покажи diff, "2" — создай коммит и ветку с изменениями, "нет" — остановиться.

