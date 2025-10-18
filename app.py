import sys
import threading
import queue
import os
import json
from datetime import datetime
from typing import List, Tuple
from pathlib import Path

from PyQt6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QPushButton,
    QComboBox,
    QTextEdit,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QSplitter,
    QFrame,
    QMessageBox,
    QMenu,
    QInputDialog,
)
from PyQt6.QtCore import QTimer, Qt, QByteArray, QSize
from PyQt6.QtGui import QFont, QColor, QFontDatabase, QPainter, QPalette, QAction, QPixmap, QIcon
from PyQt6.QtSvg import QSvgRenderer

from audio_capture import AudioCapture
from transcriber import TranscriberWorker
from notes import NotesManager
import soundcard as sc
from macos_vibrancy import apply_vibrancy_safe


class LoadingSpinner(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._angle = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._rotate)
        self.setFixedSize(20, 20)
        self.hide()
        
    def _rotate(self):
        self._angle = (self._angle + 30) % 360
        self.update()
        
    def paintEvent(self, event):
        if not self.isVisible():
            return
            
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.translate(self.width() / 2, self.height() / 2)
        painter.rotate(self._angle)
        
        # Get the current text color from parent's palette
        parent = self.parent()
        if parent:
            color = parent.palette().color(QPalette.ColorRole.WindowText)
        else:
            color = QColor("#000000" if not getattr(self.window(), 'is_dark_theme', False) else "#ffffff")
            
        painter.setPen(Qt.PenStyle.NoPen)
        for i in range(12):
            if i < 8:  # Only draw 8 segments for cleaner look
                painter.setBrush(color)
                painter.drawRect(6, -2, 4, 4)
            painter.rotate(45)
            
    def start(self):
        self._angle = 0
        self._timer.start(50)
        self.show()
        
    def stop(self):
        self._timer.stop()
        self.hide()


class EditableLabel(QLabel):
    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        
    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.edit()
            
    def edit(self):
        text, ok = QInputDialog.getText(self, "Edit Title", "Note title:", text=self.text())
        if ok and text.strip():
            self.setText(text.strip())
            return True
        return False


class NoteTextEdit(QTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.main_window = parent
        
    def mouseDoubleClickEvent(self, event):
        if self.main_window and not self.main_window.is_editing and not self.main_window.is_recording:
            self.main_window._toggle_edit_mode()
        else:
            super().mouseDoubleClickEvent(event)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Point of View")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self.audio_queue: "queue.Queue" = queue.Queue(maxsize=8)
        self.transcript_queue: "queue.Queue[Tuple[str, str]]" = queue.Queue()

        self.notes_manager = NotesManager()
        self.audio_capture: AudioCapture | None = None
        self.transcriber: TranscriberWorker | None = None

        # Initialize notes from saved file
        self.notes: List[dict] = self._load_notes()
        self.current_note_index: int = -1
        self.is_recording: bool = False
        self.is_dark_theme: bool = False
        self.is_processing: bool = False
        self.is_editing: bool = False

        # SVG icons for theme toggle
        self.sun_svg = """<svg width="16" height="16" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg">
        <path d="M7 3V0H9V3H7Z" fill="currentColor"/>
        <path d="M9 13V16H7V13H9Z" fill="currentColor"/>
        <path d="M11 8C11 9.65685 9.65685 11 8 11C6.34315 11 5 9.65685 5 8C5 6.34315 6.34315 5 8 5C9.65685 5 11 6.34315 11 8Z" fill="currentColor"/>
        <path d="M0 9H3V7H0V9Z" fill="currentColor"/>
        <path d="M16 7H13V9H16V7Z" fill="currentColor"/>
        <path d="M3.75735 5.17157L1.63603 3.05025L3.05025 1.63603L5.17157 3.75735L3.75735 5.17157Z" fill="currentColor"/>
        <path d="M12.2426 10.8284L14.364 12.9497L12.9497 14.364L10.8284 12.2426L12.2426 10.8284Z" fill="currentColor"/>
        <path d="M3.05025 14.364L5.17157 12.2426L3.75735 10.8284L1.63603 12.9498L3.05025 14.364Z" fill="currentColor"/>
        <path d="M12.9497 1.63604L10.8284 3.75736L12.2426 5.17158L14.364 3.05026L12.9497 1.63604Z" fill="currentColor"/>
        </svg>"""

        self.moon_svg = """<svg width="16" height="16" viewBox="0 0 16 16" fill="none" xmlns="http://www.w3.org/2000/svg">
        <path d="M0 8.00002C0 4.75562 1.93132 1.9623 4.70701 0.707031L5.65436 1.65438C5.2352 2.51383 5 3.47946 5 4.50002C5 8.08987 7.91015 11 11.5 11C12.5206 11 13.4862 10.7648 14.3456 10.3457L15.293 11.293C14.0377 14.0687 11.2444 16 8 16C3.58172 16 0 12.4183 0 8.00002Z" fill="currentColor"/>
        <path d="M11.5 7.00003L9 4.50003L11.5 2.00003L14 4.50003L11.5 7.00003Z" fill="currentColor"/>
        </svg>"""

        self._build_ui()

        self.timer = QTimer(self)
        self.timer.setInterval(200)
        self.timer.timeout.connect(self._drain_transcripts)

    def _get_app_data_path(self) -> Path:
        """Get the application data directory in ~/Library/Application Support/"""
        home = Path.home()
        app_support = home / "Library" / "Application Support" / "Point of View"
        app_support.mkdir(parents=True, exist_ok=True)
        return app_support

    def _get_notes_file_path(self) -> Path:
        """Get the path to the notes data file"""
        return self._get_app_data_path() / "notes.json"

    def _load_notes(self) -> List[dict]:
        """Load notes from the application data file"""
        notes_file = self._get_notes_file_path()
        try:
            if notes_file.exists():
                with open(notes_file, 'r', encoding='utf-8') as f:
                    notes_data = json.load(f)
                    # Ensure we have the correct structure
                    if isinstance(notes_data, list):
                        return notes_data
            # Return empty list if file doesn't exist or has invalid format
            return []
        except Exception as e:
            print(f"Error loading notes: {e}")
            return []

    def _save_notes(self) -> None:
        """Save notes to the application data file"""
        try:
            notes_file = self._get_notes_file_path()
            with open(notes_file, 'w', encoding='utf-8') as f:
                json.dump(self.notes, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"Error saving notes: {e}")

    def closeEvent(self, event):
        """Override close event to save notes before closing"""
        self._save_notes()
        event.accept()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        # Apply macOS vibrancy once window is visible
        try:
            apply_vibrancy_safe()
        except Exception:
            pass

    def _build_ui(self) -> None:
        # Load custom font
        font_id = QFontDatabase.addApplicationFont("SpaceMono-Regular.ttf")
        if font_id != -1:
            font_families = QFontDatabase.applicationFontFamilies(font_id)
            if font_families:
                app_font = QFont(font_families[0], 13)
            else:
                app_font = QFont("Helvetica Neue", 13)
        else:
            app_font = QFont("Helvetica Neue", 13)
        
        QApplication.instance().setFont(app_font)

        central = QWidget()
        root = QVBoxLayout()
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Top toolbar
        self.toolbar_frame = QFrame()
        self.toolbar_frame.setObjectName("toolbar")
        self.toolbar_frame.setFixedHeight(60)
        toolbar_l = QHBoxLayout()
        toolbar_l.setContentsMargins(25, 10, 25, 10)

        # AI Model selection with label
        model_label = QLabel("Model:")
        model_label.setObjectName("toolbarLabel")
        toolbar_l.addWidget(model_label)

        self.model_box = QComboBox()
        self.model_box.setObjectName("toolbarCombo")
        self.model_box.addItems(["tiny", "small"]) 
        toolbar_l.addWidget(self.model_box)

        # Microphone selection with label
        mic_label = QLabel("Microphone:")
        mic_label.setObjectName("toolbarLabel")
        toolbar_l.addWidget(mic_label)

        self.device_box = QComboBox()
        self.device_box.setObjectName("toolbarCombo")
        self._populate_devices()
        toolbar_l.addWidget(self.device_box)

        toolbar_l.addStretch(1)

        # Processing indicator
        self.processing_label = QLabel("Processing audio...")
        self.processing_label.setObjectName("processingLabel")
        self.processing_label.hide()
        toolbar_l.addWidget(self.processing_label)
        
        # Loading spinner
        self.loading_spinner = LoadingSpinner(self.toolbar_frame)
        toolbar_l.addWidget(self.loading_spinner)

        # Theme toggle button with SVG icons
        self.theme_btn = QPushButton()
        self.theme_btn.setObjectName("themeButton")
        self.theme_btn.setFixedSize(40, 36)
        toolbar_l.addWidget(self.theme_btn)

        # Start/Stop toggle button
        self.toggle_btn = QPushButton("Start")
        self.toggle_btn.setObjectName("toggleButton")
        toolbar_l.addWidget(self.toggle_btn)

        # Recording indicator (red dot)
        self.recording_indicator = QLabel("●")
        self.recording_indicator.setObjectName("recordingIndicator")
        self.recording_indicator.hide()
        toolbar_l.addWidget(self.recording_indicator)

        self.toolbar_frame.setLayout(toolbar_l)

        # Main content area
        main_splitter = QSplitter(Qt.Orientation.Horizontal)
        main_splitter.setObjectName("mainSplitter")

        # Left sidebar
        self.sidebar_frame = QFrame()
        self.sidebar_frame.setObjectName("sidebar")
        self.sidebar_frame.setFixedWidth(250)
        side_l = QVBoxLayout()
        side_l.setContentsMargins(20, 20, 20, 20)

        # Sidebar title and new note button
        sidebar_header = QHBoxLayout()
        sidebar_title = QLabel("Notes")
        sidebar_title.setObjectName("sidebarTitle")
        sidebar_header.addWidget(sidebar_title)
        
        sidebar_header.addStretch(1)
        
        # New note button
        self.new_note_btn = QPushButton("+")
        self.new_note_btn.setObjectName("newNoteButton")
        self.new_note_btn.setFixedSize(30, 30)
        sidebar_header.addWidget(self.new_note_btn)
        
        side_l.addLayout(sidebar_header)

        # Notes list
        self.notes_list = QListWidget()
        self.notes_list.setObjectName("notesList")
        self.notes_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.notes_list.customContextMenuRequested.connect(self._show_note_context_menu)
        side_l.addWidget(self.notes_list)
        self.sidebar_frame.setLayout(side_l)
        main_splitter.addWidget(self.sidebar_frame)

        # Right content area
        self.viewer_frame = QFrame()
        self.viewer_frame.setObjectName("viewer")
        view_l = QVBoxLayout()
        view_l.setContentsMargins(30, 30, 30, 30)

        # Note title with edit button
        title_layout = QHBoxLayout()
        self.note_title = EditableLabel("")
        self.note_title.setObjectName("noteTitle")
        title_layout.addWidget(self.note_title)
        
        title_layout.addStretch(1)
        
        # Note action buttons
        self.edit_btn = QPushButton("Edit")
        self.edit_btn.setObjectName("editButton")
        self.edit_btn.setFixedSize(80, 32)
        title_layout.addWidget(self.edit_btn)
        
        self.delete_btn = QPushButton("Delete")
        self.delete_btn.setObjectName("deleteButton")
        self.delete_btn.setFixedSize(80, 32)
        title_layout.addWidget(self.delete_btn)
        
        view_l.addLayout(title_layout)

        # Note content with double-click edit support
        self.text_area = NoteTextEdit(self)
        self.text_area.setObjectName("noteContent")
        self.text_area.setReadOnly(True)
        view_l.addWidget(self.text_area)
        
        # Save/Cancel buttons (hidden by default)
        self.save_cancel_layout = QHBoxLayout()
        self.save_btn = QPushButton("Save")
        self.save_btn.setObjectName("saveButton")
        self.save_btn.setFixedSize(80, 32)
        self.save_btn.hide()
        
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setObjectName("cancelButton")
        self.cancel_btn.setFixedSize(80, 32)
        self.cancel_btn.hide()
        
        self.save_cancel_layout.addStretch(1)
        self.save_cancel_layout.addWidget(self.save_btn)
        self.save_cancel_layout.addWidget(self.cancel_btn)
        view_l.addLayout(self.save_cancel_layout)
        
        self.viewer_frame.setLayout(view_l)
        main_splitter.addWidget(self.viewer_frame)

        # Set splitter sizes
        main_splitter.setSizes([250, 750])

        root.addWidget(self.toolbar_frame)
        root.addWidget(main_splitter, 1)

        central.setLayout(root)
        self.setCentralWidget(central)

        # Connect signals
        self.theme_btn.clicked.connect(self.toggle_theme)
        self.toggle_btn.clicked.connect(self.on_toggle)
        self.notes_list.currentRowChanged.connect(self._on_select_note)
        self.new_note_btn.clicked.connect(self._create_new_note)
        self.edit_btn.clicked.connect(self._toggle_edit_mode)
        self.delete_btn.clicked.connect(self._delete_current_note)
        self.save_btn.clicked.connect(self._save_note)
        self.cancel_btn.clicked.connect(self._cancel_edit)

        # Load initial state
        self._refresh_notes_list()
        self._apply_styles()
        self._update_theme_icon()

    def _create_svg_icon(self, svg_data: str, size: int = 20, color: str = "#000000") -> QIcon:
        """Create a QIcon from SVG data with specified color"""
        # Create a pixmap with high DPI support
        scale_factor = 2  # For high DPI displays
        pixmap_size = size * scale_factor
        
        pixmap = QPixmap(pixmap_size, pixmap_size)
        pixmap.fill(Qt.GlobalColor.transparent)
        
        # Create SVG renderer
        renderer = QSvgRenderer(QByteArray(svg_data.encode('utf-8')))
        
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        
        # Render SVG
        renderer.render(painter)
        painter.end()
        
        # Scale down for crisp rendering on high DPI
        scaled_pixmap = pixmap.scaled(size, size, 
                                    Qt.AspectRatioMode.KeepAspectRatio, 
                                    Qt.TransformationMode.SmoothTransformation)
        
        return QIcon(scaled_pixmap)

    def _update_theme_icon(self):
        """Update theme button icon based on current theme"""
        icon_color = "#ffffff" if self.is_dark_theme else "#000000"
        icon_size = 20
        
        if self.is_dark_theme:
            # Show sun icon for dark theme (to switch to light)
            icon = self._create_svg_icon(self.sun_svg, icon_size, icon_color)
        else:
            # Show moon icon for light theme (to switch to dark)
            icon = self._create_svg_icon(self.moon_svg, icon_size, icon_color)
        
        self.theme_btn.setIcon(icon)
        self.theme_btn.setIconSize(QSize(icon_size, icon_size))

    def _show_note_context_menu(self, position):
        """Show context menu for note in the list"""
        if self.is_recording or self.is_processing:
            return
            
        item = self.notes_list.itemAt(position)
        if item:
            menu = QMenu(self)
            
            delete_action = QAction("Delete Note", self)
            delete_action.triggered.connect(lambda: self._delete_note_by_index(self.notes_list.row(item)))
            
            rename_action = QAction("Rename Note", self)
            rename_action.triggered.connect(lambda: self._rename_note_by_index(self.notes_list.row(item)))
            
            menu.addAction(rename_action)
            menu.addAction(delete_action)
            menu.exec(self.notes_list.mapToGlobal(position))

    def _rename_note_by_index(self, index):
        """Rename a note by its index in the list"""
        if 0 <= index < len(self.notes):
            current_title = self.notes[index]["title"]
            new_title, ok = QInputDialog.getText(self, "Rename Note", "New note title:", text=current_title)
            if ok and new_title.strip():
                self.notes[index]["title"] = new_title.strip()
                self._refresh_notes_list()
                if index == self.current_note_index:
                    self.note_title.setText(new_title.strip())
                self._save_notes()  # Save after renaming

    def _delete_note_by_index(self, index):
        """Delete a note by its index in the list"""
        if 0 <= index < len(self.notes):
            reply = QMessageBox.question(
                self, 
                "Delete Note", 
                f"Are you sure you want to delete '{self.notes[index]['title']}'?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            
            if reply == QMessageBox.StandardButton.Yes:
                # If we're deleting the current note, clear the viewer
                if index == self.current_note_index:
                    self.text_area.clear()
                    self.note_title.setText("")
                    self.current_note_index = -1
                
                # Remove the note
                del self.notes[index]
                self._refresh_notes_list()
                self._save_notes()  # Save after deletion
                
                # Select the next available note if any
                if self.notes:
                    new_index = min(index, len(self.notes) - 1)
                    self.notes_list.setCurrentRow(new_index)
                else:
                    self.current_note_index = -1

    def _refresh_notes_list(self):
        """Refresh the notes list widget"""
        self.notes_list.clear()
        for note in self.notes:
            self.notes_list.addItem(QListWidgetItem(note["title"]))

    def _toggle_edit_mode(self):
        """Toggle edit mode for the current note"""
        if self.current_note_index < 0 or self.is_recording:
            return
            
        if not self.is_editing:
            # Enter edit mode
            self.is_editing = True
            self.text_area.setReadOnly(False)
            self.edit_btn.hide()
            self.delete_btn.hide()
            self.save_btn.show()
            self.cancel_btn.show()
            self.note_title.setCursor(Qt.CursorShape.IBeamCursor)
        else:
            # Exit edit mode
            self._save_note()

    def _save_note(self):
        """Save the current note"""
        if self.current_note_index >= 0:
            self.notes[self.current_note_index]["content"] = self.text_area.toPlainText()
            
            # Update title if it was changed
            new_title = self.note_title.text()
            if new_title != self.notes[self.current_note_index]["title"]:
                self.notes[self.current_note_index]["title"] = new_title
                self._refresh_notes_list()
            
            self._exit_edit_mode()
            self._save_notes()  # Save after editing

    def _cancel_edit(self):
        """Cancel editing and revert changes"""
        if self.current_note_index >= 0:
            # Restore original content
            self.text_area.setPlainText(self.notes[self.current_note_index]["content"])
            # Restore original title
            self.note_title.setText(self.notes[self.current_note_index]["title"])
            
        self._exit_edit_mode()

    def _exit_edit_mode(self):
        """Exit edit mode"""
        self.is_editing = False
        self.text_area.setReadOnly(True)
        self.edit_btn.show()
        self.delete_btn.show()
        self.save_btn.hide()
        self.cancel_btn.hide()
        self.note_title.setCursor(Qt.CursorShape.PointingHandCursor)

    def _delete_current_note(self):
        """Delete the currently selected note"""
        if self.current_note_index >= 0 and not self.is_recording:
            self._delete_note_by_index(self.current_note_index)

    def _create_new_note(self):
        """Create a new empty note"""
        if self.is_recording:
            return
            
        title = datetime.now().strftime("Note %Y-%m-%d %H:%M")
        self.notes.append({"title": title, "content": ""})
        self._refresh_notes_list()
        self.current_note_index = len(self.notes) - 1
        self.notes_list.setCurrentRow(self.current_note_index)
        self.text_area.clear()
        self.note_title.setText(title)
        self._save_notes()  # Save after creating new note

    def toggle_theme(self) -> None:
        self.is_dark_theme = not self.is_dark_theme
        self._apply_styles()
        self._update_theme_icon()

    def _apply_styles(self) -> None:
        if self.is_dark_theme:
            self._apply_dark_theme()
        else:
            self._apply_light_theme()

    def _apply_dark_theme(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow { 
                background: #000000; 
            }
            
            /* Dark toolbar */
            QFrame#toolbar { 
                background: #000000; 
                border: none;
                border-bottom: 1px solid #ffffff;
            }
            
            QLabel#toolbarLabel {
                color: #ffffff;
                font-size: 14px;
                font-weight: bold;
                margin-right: 8px;
                font-family: "Space Mono", monospace;
            }
            
            QLabel#processingLabel {
                color: #8C00FF;
                font-size: 14px;
                font-weight: bold;
                margin-right: 8px;
                font-family: "Space Mono", monospace;
            }
            
            QComboBox#toolbarCombo {
                background: #000000;
                color: #ffffff;
                border: 1px solid #ffffff;
                padding: 6px 12px;
                min-width: 120px;
                font-family: "Space Mono", monospace;
            }
            
            QComboBox#toolbarCombo::drop-down {
                border: none;
                width: 0px;
            }
            
            QComboBox#toolbarCombo::down-arrow {
                image: none;
                width: 0px;
                height: 0px;
                border: none;
            }
            
            QComboBox#toolbarCombo:hover {
                background: #444444;
            }
            
            QPushButton#themeButton {
                background: #000000;
                color: #ffffff;
                border: 1px solid #ffffff;
                font-size: 16px;
                font-family: "Space Mono", monospace;
            }
            
            QPushButton#themeButton:hover {
                background: #333333;
            }
            
            QPushButton#toggleButton {
                background: #8C00FF;
                color: white;
                border: none;
                padding: 8px 20px;
                font-size: 14px;
                font-weight: bold;
                min-width: 100px;
                font-family: "Space Mono", monospace;
            }
            
            QPushButton#toggleButton:hover {
                background: #7A00E0;
            }
            
            QPushButton#toggleButton[recording="true"] {
                background: #e74c3c;
            }
            
            QPushButton#toggleButton[recording="true"]:hover {
                background: #c0392b;
            }
            
            QPushButton#newNoteButton {
                background: #8C00FF;
                color: white;
                border: none;
                font-size: 16px;
                font-weight: bold;
                font-family: "Space Mono", monospace;
            }
            
            QPushButton#newNoteButton:hover {
                background: #7A00E0;
            }
            
            QPushButton#editButton {
                background: #8C00FF;
                color: white;
                border: none;
                font-size: 12px;
                font-weight: bold;
                font-family: "Space Mono", monospace;
            }
            
            QPushButton#editButton:hover {
                background: #7A00E0;
            }
            
            QPushButton#deleteButton {
                background: #e74c3c;
                color: white;
                border: none;
                font-size: 12px;
                font-weight: bold;
                font-family: "Space Mono", monospace;
            }
            
            QPushButton#deleteButton:hover {
                background: #c0392b;
            }
            
            QPushButton#saveButton {
                background: #27ae60;
                color: white;
                border: none;
                font-size: 12px;
                font-weight: bold;
                font-family: "Space Mono", monospace;
            }
            
            QPushButton#saveButton:hover {
                background: #219653;
            }
            
            QPushButton#cancelButton {
                background: #95a5a6;
                color: white;
                border: none;
                font-size: 12px;
                font-weight: bold;
                font-family: "Space Mono", monospace;
            }
            
            QPushButton#cancelButton:hover {
                background: #7f8c8d;
            }
            
            QLabel#recordingIndicator {
                color: #e74c3c;
                font-size: 20px;
                margin-left: 10px;
            }
            
            /* Dark sidebar */
            QFrame#sidebar { 
                background: #000000; 
                border-right: 1px solid #ffffff;
            }
            
            QLabel#sidebarTitle {
                color: #ffffff;
                font-size: 20px;
                font-weight: bold;
                margin-bottom: 10px;
                font-family: "Space Mono", monospace;
            }
            
            QListWidget#notesList { 
                border: none; 
                background: transparent;
                outline: none;
            }
            
            QListWidget#notesList::item { 
                padding: 12px 16px; 
                margin: 4px 0px;
                color: #ffffff;
                background: transparent;
                font-family: "Space Mono", monospace;
            }
            
            QListWidget#notesList::item:hover { 
                background: #333333; 
            }
            
            QListWidget#notesList::item:selected { 
                background: #ffffff; 
                color: #000000;
            }
            
            /* Dark content area */
            QFrame#viewer { 
                background: #000000; 
            }
            
            QLabel#noteTitle {
                color: #ffffff;
                font-size: 24px;
                font-weight: bold;
                margin-bottom: 10px;
                font-family: "Space Mono", monospace;
            }
            
            QTextEdit#noteContent { 
                border: none; 
                font-size: 14px; 
                line-height: 1.6; 
                color: #ffffff;
                background: transparent;
                font-family: "Space Mono", monospace;
            }
            
            QTextEdit#noteContent:focus {
                border: 1px solid #8C00FF;
            }
            
            /* Custom scrollbars without arrows */
            QScrollBar:vertical { 
                width: 8px; 
                background: transparent; 
            }
            
            QScrollBar::handle:vertical { 
                background: #ffffff; 
                border-radius: 4px;
            }
            
            QScrollBar::handle:vertical:hover { 
                background: #cccccc; 
            }
            
            QScrollBar::up-arrow:vertical, QScrollBar::down-arrow:vertical {
                border: none;
                background: none;
                color: none;
            }
            
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                border: none;
                background: none;
            }
            
            QScrollBar:horizontal { 
                height: 8px; 
                background: transparent; 
            }
            
            QScrollBar::handle:horizontal { 
                background: #ffffff; 
                border-radius: 4px;
            }
            
            QScrollBar::handle:horizontal:hover { 
                background: #cccccc; 
            }
            
            QScrollBar::left-arrow:horizontal, QScrollBar::right-arrow:horizontal {
                border: none;
                background: none;
                color: none;
            }
            
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
                border: none;
                background: none;
            }
            
            QSplitter::handle {
                background: #ffffff;
                width: 1px;
            }
            """
        )

    def _apply_light_theme(self) -> None:
        self.setStyleSheet(
            """
            QMainWindow { 
                background: #ffffff; 
            }
            
            /* Light toolbar */
            QFrame#toolbar { 
                background: #ffffff; 
                border: none;
                border-bottom: 1px solid #000000;
            }
            
            QLabel#toolbarLabel {
                color: #000000;
                font-size: 14px;
                font-weight: bold;
                margin-right: 8px;
                font-family: "Space Mono", monospace;
            }
            
            QLabel#processingLabel {
                color: #8C00FF;
                font-size: 14px;
                font-weight: bold;
                margin-right: 8px;
                font-family: "Space Mono", monospace;
            }
            
            QComboBox#toolbarCombo {
                background: #ffffff;
                color: #000000;
                border: 1px solid #000000;
                padding: 6px 12px;
                min-width: 120px;
                font-family: "Space Mono", monospace;
            }
            
            QComboBox#toolbarCombo::drop-down {
                border: none;
                width: 0px;
            }
            
            QComboBox#toolbarCombo::down-arrow {
                image: none;
                width: 0px;
                height: 0px;
                border: none;
            }
            
            QComboBox#toolbarCombo:hover {
                background: #e0e0e0;
            }
            
            QPushButton#themeButton {
                background: #ffffff;
                color: #000000;
                border: 1px solid #000000;
                font-size: 16px;
                font-family: "Space Mono", monospace;
            }
            
            QPushButton#themeButton:hover {
                background: #f0f0f0;
            }
            
            QPushButton#toggleButton {
                background: #8C00FF;
                color: white;
                border: none;
                padding: 8px 20px;
                font-size: 14px;
                font-weight: bold;
                min-width: 100px;
                font-family: "Space Mono", monospace;
            }
            
            QPushButton#toggleButton:hover {
                background: #7A00E0;
            }
            
            QPushButton#toggleButton[recording="true"] {
                background: #e74c3c;
            }
            
            QPushButton#toggleButton[recording="true"]:hover {
                background: #c0392b;
            }
            
            QPushButton#newNoteButton {
                background: #8C00FF;
                color: white;
                border: none;
                font-size: 16px;
                font-weight: bold;
                font-family: "Space Mono", monospace;
            }
            
            QPushButton#newNoteButton:hover {
                background: #7A00E0;
            }
            
            QPushButton#editButton {
                background: #8C00FF;
                color: white;
                border: none;
                font-size: 12px;
                font-weight: bold;
                font-family: "Space Mono", monospace;
            }
            
            QPushButton#editButton:hover {
                background: #7A00E0;
            }
            
            QPushButton#deleteButton {
                background: #e74c3c;
                color: white;
                border: none;
                font-size: 12px;
                font-weight: bold;
                font-family: "Space Mono", monospace;
            }
            
            QPushButton#deleteButton:hover {
                background: #c0392b;
            }
            
            QPushButton#saveButton {
                background: #27ae60;
                color: white;
                border: none;
                font-size: 12px;
                font-weight: bold;
                font-family: "Space Mono", monospace;
            }
            
            QPushButton#saveButton:hover {
                background: #219653;
            }
            
            QPushButton#cancelButton {
                background: #95a5a6;
                color: white;
                border: none;
                font-size: 12px;
                font-weight: bold;
                font-family: "Space Mono", monospace;
            }
            
            QPushButton#cancelButton:hover {
                background: #7f8c8d;
            }
            
            QLabel#recordingIndicator {
                color: #e74c3c;
                font-size: 20px;
                margin-left: 10px;
            }
            
            /* Light sidebar */
            QFrame#sidebar { 
                background: #ffffff; 
                border-right: 1px solid #000000;
            }
            
            QLabel#sidebarTitle {
                color: #000000;
                font-size: 20px;
                font-weight: bold;
                margin-bottom: 10px;
                font-family: "Space Mono", monospace;
            }
            
            QListWidget#notesList { 
                border: none; 
                background: transparent;
                outline: none;
            }
            
            QListWidget#notesList::item { 
                padding: 12px 16px; 
                margin: 4px 0px;
                color: #000000;
                background: transparent;
                font-family: "Space Mono", monospace;
            }
            
            QListWidget#notesList::item:hover { 
                background: #f0f0f0; 
            }
            
            QListWidget#notesList::item:selected { 
                background: #000000; 
                color: #ffffff;
            }
            
            /* Light content area */
            QFrame#viewer { 
                background: #ffffff; 
            }
            
            QLabel#noteTitle {
                color: #000000;
                font-size: 24px;
                font-weight: bold;
                margin-bottom: 10px;
                font-family: "Space Mono", monospace;
            }
            
            QTextEdit#noteContent { 
                border: none; 
                font-size: 14px; 
                line-height: 1.6; 
                color: #000000;
                background: transparent;
                font-family: "Space Mono", monospace;
            }
            
            QTextEdit#noteContent:focus {
                border: 1px solid #8C00FF;
            }
            
            /* Custom scrollbars without arrows */
            QScrollBar:vertical { 
                width: 8px; 
                background: transparent; 
            }
            
            QScrollBar::handle:vertical { 
                background: #000000; 
                border-radius: 4px;
            }
            
            QScrollBar::handle:vertical:hover { 
                background: #333333; 
            }
            
            QScrollBar::up-arrow:vertical, QScrollBar::down-arrow:vertical {
                border: none;
                background: none;
                color: none;
            }
            
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                border: none;
                background: none;
            }
            
            QScrollBar:horizontal { 
                height: 8px; 
                background: transparent; 
            }
            
            QScrollBar::handle:horizontal { 
                background: #000000; 
                border-radius: 4px;
            }
            
            QScrollBar::handle:horizontal:hover { 
                background: #333333; 
            }
            
            QScrollBar::left-arrow:horizontal, QScrollBar::right-arrow:horizontal {
                border: none;
                background: none;
                color: none;
            }
            
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
                border: none;
                background: none;
            }
            
            QSplitter::handle {
                background: #000000;
                width: 1px;
            }
            """
        )

    def _populate_devices(self) -> None:
        self.device_box.clear()
        device_names = [mic.name for mic in sc.all_microphones()]
        # Prefer BlackHole if present
        preferred_index = 0
        for i, n in enumerate(device_names):
            self.device_box.addItem(n)
            if "BlackHole" in n and preferred_index == 0:
                preferred_index = i
        self.device_box.setCurrentIndex(preferred_index)

    def on_toggle(self) -> None:
        if not self.is_recording:
            # Start recording
            model_size = self.model_box.currentText()
            device_name = self.device_box.currentText()
            
            self.toggle_btn.setText("Stop")
            self.toggle_btn.setProperty("recording", "true")
            self.toggle_btn.style().unpolish(self.toggle_btn)
            self.toggle_btn.style().polish(self.toggle_btn)
            self.recording_indicator.show()
            self.is_recording = True

            # Disable note switching and editing during recording
            self.notes_list.setEnabled(False)
            self.new_note_btn.setEnabled(False)
            self.edit_btn.setEnabled(False)
            self.delete_btn.setEnabled(False)

            # Prepare new note and reset session buffers
            self._create_new_note()
            self._clear_queue(self.audio_queue)
            self._clear_queue(self.transcript_queue)
            self.notes_manager.clear()

            self.audio_capture = AudioCapture(self.audio_queue, samplerate=16000, seconds_per_block=5.0, device_name=device_name)
            self.transcriber = TranscriberWorker(self.audio_queue, self.transcript_queue, model_size=model_size)

            self.audio_capture.start()
            self.transcriber.start()
            self.timer.start()
        else:
            # Stop recording - show processing indicator immediately
            self.toggle_btn.setText("Processing...")
            self.toggle_btn.setEnabled(False)  # Disable button during processing
            
            # Show processing indicator
            self.processing_label.show()
            self.loading_spinner.start()
            self.is_processing = True
            
            # Stop recording indicators
            self.recording_indicator.hide()
            self.is_recording = False

            # Use a timer to simulate processing delay and ensure UI updates
            QTimer.singleShot(100, self._finalize_stop)

    def _finalize_stop(self):
        """Finalize the stop process after UI has updated"""
        # Stop audio capture and transcriber
        if self.audio_capture:
            self.audio_capture.stop()
            self.audio_capture = None
            
        if self.transcriber:
            self.transcriber.stop()
            self.transcriber = None

        self.timer.stop()
        
        # Drain any remaining transcripts before getting combined text
        self._drain_transcripts()
        
        # Apply batch processing
        compiled = self.notes_manager.combined_text()
        if 0 <= self.current_note_index < len(self.notes):
            self.notes[self.current_note_index]["content"] = compiled
            self._save_notes()  # Save after recording stops
        
        # Update UI after a short delay to show processing
        QTimer.singleShot(500, lambda: self._complete_stop(compiled))

    def _complete_stop(self, compiled_text):
        """Complete the stop process and update UI"""
        self.text_area.clear()
        self.text_area.setPlainText(compiled_text)
        
        # Hide processing indicator and reset button
        self.processing_label.hide()
        self.loading_spinner.stop()
        self.toggle_btn.setText("Start")
        self.toggle_btn.setProperty("recording", "false")
        self.toggle_btn.style().unpolish(self.toggle_btn)
        self.toggle_btn.style().polish(self.toggle_btn)
        self.toggle_btn.setEnabled(True)
        self.is_processing = False

        # Re-enable note switching and editing after recording
        self.notes_list.setEnabled(True)
        self.new_note_btn.setEnabled(True)
        self.edit_btn.setEnabled(True)
        self.delete_btn.setEnabled(True)

    def _on_select_note(self, row: int) -> None:
        # Prevent note switching during recording
        if self.is_recording or self.is_processing:
            # Block the selection change
            self.notes_list.blockSignals(True)
            self.notes_list.setCurrentRow(self.current_note_index)
            self.notes_list.blockSignals(False)
            return
            
        # If we're editing, ask to save changes
        if self.is_editing and self.current_note_index >= 0:
            reply = QMessageBox.question(
                self, 
                "Unsaved Changes", 
                "You have unsaved changes. Save before switching notes?",
                QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel
            )
            
            if reply == QMessageBox.StandardButton.Save:
                self._save_note()
            elif reply == QMessageBox.StandardButton.Cancel:
                # Block the selection change
                self.notes_list.blockSignals(True)
                self.notes_list.setCurrentRow(self.current_note_index)
                self.notes_list.blockSignals(False)
                return
        
        self.current_note_index = row
        if row < 0 or row >= len(self.notes):
            self.text_area.clear()
            self.note_title.setText("")
            return
        
        note = self.notes[row]
        self.note_title.setText(note["title"])
        self.text_area.setPlainText(note["content"])
        
        # Make sure we're not in edit mode when switching notes
        if self.is_editing:
            self._exit_edit_mode()

    def _append_to_current_note(self, text: str) -> None:
        if 0 <= self.current_note_index < len(self.notes):
            cur = self.notes[self.current_note_index]
            if cur["content"]:
                cur["content"] += " " + text.strip()
            else:
                cur["content"] = text.strip()

    def _drain_transcripts(self) -> None:
        while True:
            try:
                timestamp_str, text = self.transcript_queue.get_nowait()
            except queue.Empty:
                break
            self.notes_manager.add(timestamp_str, text)
            self._append_to_current_note(text)

    @staticmethod
    def _clear_queue(q: "queue.Queue") -> None:
        try:
            while True:
                q.get_nowait()
        except queue.Empty:
            return


def main() -> None:
    app = QApplication(sys.argv)
    window = MainWindow()
    window.resize(1000, 600)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()