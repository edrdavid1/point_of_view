# Point of View

Локальное приложение для записи аудио и автоматической транскрипции с минималистичным интерфейсом на PyQt6.

Ключевые возможности
- Запись аудио с микрофона и отправка фрагментов в транскрайбер.
- Управление заметками: создание, переименование, удаление, редактирование.
- Светлая/тёмная тема с ретина-совместимыми SVG-иконками.
- Поддержка macOS-визуальных эффектов (vibrancy).

Требования
- macOS (рекомендуется для сборки .app)
- Python 3.10+
- Зависимости (пример):
  - PyQt6
  - soundcard
  - macos_vibrancy
  - другие модули в requirements.txt

Установка (локально)
1. Создать виртуальное окружение и активировать:
   python3 -m venv venv
   source venv/bin/activate
2. Установить зависимости:
   python3 -m pip install -r requirements.txt
3. Запустить приложение:
   python3 app.py

Рекомендации по разработке и чистке кода
- Перед автоматическими изменениями создайте ветку:
  git checkout -b cleanup/auto
- Удаление неиспользуемого кода:
  pip install ruff autoflake vulture
  autoflake --in-place --remove-unused-variables --remove-all-unused-imports -r .
  ruff check . --fix
  vulture .
  Проверяйте изменения вручную и тестируйте приложение после правок.

Сборка .app для macOS (py2app)
1. Установите py2app:
   python3 -m pip install py2app
2. Пример setup.py уже можно положить в корень (см. документацию выше).
3. Сборка:
   python3 setup.py py2app
4. Не забудьте добавить NSMicrophoneUsageDescription в Info.plist для запроса микрофона.

Генерация иконок
- Используйте AppIcon.co или realfavicongenerator.net для набора иконок.
- Локально можно создать .icns:
  mkdir AppIcon.iconset
  sips -z 1024 1024 icon.png --out AppIcon.iconset/icon_512x512@2x.png
  iconutil -c icns AppIcon.iconset -o AppIcon.icns
  rm -r AppIcon.iconset

Как я могу помочь дальше
- Просканировать репозиторий и подготовить PR с удалением неиспользуемого кода (требуется разрешение).
- Сгенерировать requirements.txt и setup.py для py2app / spec для PyInstaller.
- Создать README.md в репозитории (могу добавить сам).

Авторство и лицензия
Добавьте файл LICENSE или укажите лицензию в README перед публикацией.

