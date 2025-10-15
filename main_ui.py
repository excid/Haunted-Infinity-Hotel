# Save this file as main_animator.py
# pip install PyQt5
import sys
import io
from contextlib import redirect_stdout
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QPushButton,
    QLineEdit, QTextEdit, QGroupBox, QFormLayout, QSplitter,
    QStatusBar, QTabWidget, QLabel
)
from PyQt5.QtGui import QIcon, QFont
from PyQt5.QtCore import Qt

from main import HilbertHotelLazy
from HotelVisualizerWidget import HotelVisualizerWidget

class AnimatedHotelApp(QMainWindow):
    # ... (โค้ดส่วนอื่น ๆ เหมือนเดิมทั้งหมด) ...
    # คัดลอกโค้ดส่วน __init__ และฟังก์ชันอื่น ๆ ทั้งหมดมาวางที่นี่
    def __init__(self):
        super().__init__()
        self.hotel = HilbertHotelLazy()

        self.setWindowTitle("Hilbert Hotel Animator")
        self.resize(1400, 900)
        self.setWindowIcon(QIcon.fromTheme("applications-office"))

        central_widget = QWidget()
        main_layout = QVBoxLayout(central_widget)
        self.setCentralWidget(central_widget)

        main_splitter = QSplitter(Qt.Horizontal)

        self.control_tabs = QTabWidget()
        self._create_add_delete_tab()
        self._create_find_tab()
        self._create_system_tab()

        right_panel = QSplitter(Qt.Vertical)
        self.visualizer = HotelVisualizerWidget(self.hotel)

        log_box = QGroupBox("Action Log")
        log_layout = QVBoxLayout()
        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        log_layout.addWidget(self.log_output)
        log_box.setLayout(log_layout)

        right_panel.addWidget(self.visualizer)
        right_panel.addWidget(log_box)
        right_panel.setSizes([600, 400])

        main_splitter.addWidget(self.control_tabs)
        main_splitter.addWidget(right_panel)
        main_splitter.setSizes([450, 950])

        main_layout.addWidget(main_splitter)
        self.setStatusBar(QStatusBar(self))
        self.visualizer.update_display()

    def _create_add_delete_tab(self):
        tab = QWidget()
        layout = QFormLayout(tab)
        layout.setSpacing(10)

        self.add_input = QLineEdit(); self.add_input.setPlaceholderText("e.g., 10/10/10/10/....")
        add_btn = QPushButton("➕ Add Guests & Animate")

        self.add_manual_input = QLineEdit(); self.add_manual_input.setPlaceholderText("e.g., 155")
        add_manual_btn = QPushButton("🏠 Add Manual Guest & Animate")

        self.delete_input = QLineEdit(); self.delete_input.setPlaceholderText("e.g., G123 or 25")
        delete_btn = QPushButton("❌ Delete Guest & Animate")

        layout.addRow("Add Hierarchy:", self.add_input)
        layout.addRow(add_btn)
        layout.addRow("Add Manual to Room:", self.add_manual_input)
        layout.addRow(add_manual_btn)
        layout.addRow("Delete (Guest ID or Room):", self.delete_input)
        layout.addRow(delete_btn)

        add_btn.clicked.connect(self.run_add)
        add_manual_btn.clicked.connect(self.run_add_manual)
        delete_btn.clicked.connect(self.run_delete)

        self.control_tabs.addTab(tab, "Add / Delete")

    def _create_find_tab(self):
        tab = QWidget()
        layout = QFormLayout(tab)
        layout.setSpacing(10)

        self.find_guest_input = QLineEdit(); self.find_guest_input.setPlaceholderText("e.g., 42")
        find_guest_btn = QPushButton("🔍 Find Guest & Highlight")

        self.find_room_input = QLineEdit(); self.find_room_input.setPlaceholderText("e.g., 101")
        find_room_btn = QPushButton("🏨 Find Room & Highlight")

        self.find_hier_add_id_input = QLineEdit(); self.find_hier_add_id_input.setPlaceholderText("Add ID (e.g., 1)")
        self.find_hier_addr_input = QLineEdit(); self.find_hier_addr_input.setPlaceholderText("Address (e.g., 1/3/2)")
        find_hier_btn = QPushButton("📚 Find by Hierarchy & Highlight")

        self.get_addr_input = QLineEdit(); self.get_addr_input.setPlaceholderText("e.g., 42")
        get_addr_btn = QPushButton("📫 Get Guest Address & Animate")

        layout.addRow("Find by Guest ID:", self.find_guest_input)
        layout.addRow(find_guest_btn)
        layout.addRow("Find by Room #:", self.find_room_input)
        layout.addRow(find_room_btn)
        layout.addRow("Find Hier (Add ID):", self.find_hier_add_id_input)
        layout.addRow("Find Hier (Address):", self.find_hier_addr_input)
        layout.addRow(find_hier_btn)
        layout.addRow("Get Address for Guest ID:", self.get_addr_input)
        layout.addRow(get_addr_btn)

        find_guest_btn.clicked.connect(self.run_find_guest)
        find_room_btn.clicked.connect(self.run_find_room)
        find_hier_btn.clicked.connect(self.run_find_hier)
        get_addr_btn.clicked.connect(self.run_get_address)

        self.control_tabs.addTab(tab, "Find")

    def _create_system_tab(self):
        tab = QWidget()
        layout = QFormLayout(tab)
        layout.setSpacing(10)

        snapshot_btn = QPushButton("📸 Animate Full Snapshot")
        self.save_input = QLineEdit(); self.save_input.setText("hotel_snapshot.txt")
        save_btn = QPushButton("💾 Save to File (No Animation)")
        mem_btn = QPushButton("🧠 Memory Usage (Log Only)")
        timings_btn = QPushButton("⏱ Show Timings (Log Only)")

        layout.addRow(snapshot_btn)
        layout.addRow("Save Filename:", self.save_input)
        layout.addRow(save_btn)
        layout.addRow(mem_btn)
        layout.addRow(timings_btn)

        snapshot_btn.clicked.connect(self.run_snapshot)
        save_btn.clicked.connect(self.run_save)
        mem_btn.clicked.connect(self.run_mem)
        timings_btn.clicked.connect(self.run_timings)

        self.control_tabs.addTab(tab, "System")

    def run_add(self):
        hierarchy_str = self.add_input.text().strip()
        if not hierarchy_str:
            self.statusBar().showMessage("⚠️ Hierarchy input cannot be empty.", 3000)
            return
        log_text = self.visualizer.animate_add(hierarchy_str)
        if log_text: self.log_output.append(log_text.strip())
        self.statusBar().showMessage("🎬 Add animation started.", 3000)

    def run_add_manual(self):
        try:
            room_str = self.add_manual_input.text().strip()
            if not room_str:
                self.statusBar().showMessage("⚠️ Room number cannot be empty.", 3000)
                return
            room = int(room_str)
            log_text, success = self.visualizer.animate_add_manual(room)
            if log_text: self.log_output.append(log_text.strip())
            if success:
                self.statusBar().showMessage(f"🎬 Manual add to room {room} animation started.", 3000)
            else:
                self.statusBar().showMessage(f"❌ Failed to add guest to room {room}.", 3000)
        except ValueError:
            self.statusBar().showMessage("⚠️ Room must be an integer.", 3000)

    def run_delete(self):
        identifier = self.delete_input.text().strip()
        if not identifier:
            self.statusBar().showMessage("⚠️ Delete input cannot be empty.", 3000)
            return
        log_text = self.visualizer.animate_delete(identifier)
        if log_text: self.log_output.append(log_text.strip())
        self.statusBar().showMessage("🎬 Delete animation started.", 3000)

    def run_find_guest(self):
        try:
            gid_str = self.find_guest_input.text().strip()
            if not gid_str: return
            gid = int(gid_str)
            with io.StringIO() as buf, redirect_stdout(buf):
                room = self.hotel.search_by_guest(gid)
                self.log_output.append(buf.getvalue().strip())
            if room:
                self.log_output.append(f"✅ Found G{gid} in Room {room}. Highlighting...")
                self.visualizer.animate_highlight_room(room)
            else:
                self.log_output.append(f"❌ Guest G{gid} not found.")
        except ValueError:
            self.statusBar().showMessage("⚠️ Guest ID must be an integer.", 3000)

    def run_find_room(self):
        try:
            room_str = self.find_room_input.text().strip()
            if not room_str: return
            room = int(room_str)
            with io.StringIO() as buf, redirect_stdout(buf):
                guest = self.hotel.search_by_room(room)
                self.log_output.append(buf.getvalue().strip())
            if guest:
                self.log_output.append(f"✅ Found {guest} in Room {room}. Highlighting...")
                self.visualizer.animate_highlight_room(room)
            else:
                self.log_output.append(f"❌ Room {room} is empty.")
        except ValueError:
            self.statusBar().showMessage("⚠️ Room must be an integer.", 3000)

    def run_find_hier(self):
        try:
            add_id_str = self.find_hier_add_id_input.text().strip()
            address = self.find_hier_addr_input.text().strip()
            if not add_id_str or not address: return
            add_id = int(add_id_str)
            with io.StringIO() as buf, redirect_stdout(buf):
                result = self.hotel.search_by_hierarchy(add_id, address)
                self.log_output.append(buf.getvalue().strip())
            if result:
                guest, room = result
                self.log_output.append(f"✅ Found {guest} in Room {room}. Highlighting...")
                self.visualizer.animate_highlight_room(room)
            else:
                self.log_output.append(f"❌ Hierarchy address not found.")
        except ValueError:
            self.statusBar().showMessage("⚠️ Add ID must be an integer.", 3000)

    def run_get_address(self):
        try:
            gid = int(self.get_addr_input.text())
            with io.StringIO() as buf, redirect_stdout(buf):
                result = self.hotel.get_guest_address(gid)
                self.log_output.append(buf.getvalue().strip())
                if result: self.log_output.append(f"✅ Address for G{gid}: Add ID {result[0]}, Address {result[1]}")
                else: self.log_output.append(f"❌ Guest G{gid} not found.")
        except ValueError:
            self.statusBar().showMessage("⚠️ Guest ID must be an integer.", 3000)

    def run_snapshot(self):
        self.statusBar().showMessage("🎬 Assembling snapshot animation...", 2000)
        self.visualizer.animate_snapshot()
        self.log_output.append("⏱ snapshot: (animation started)")

    def run_save(self):
        filename = self.save_input.text().strip()
        if not filename:
            self.statusBar().showMessage("⚠️ Filename cannot be empty.", 3000)
            return
        with io.StringIO() as buf, redirect_stdout(buf):
            self.hotel.save_to_file(filename)
            self.log_output.append(buf.getvalue().strip())

    def run_mem(self):
        with io.StringIO() as buf, redirect_stdout(buf):
            size = self.hotel.memory_used()
            print(f"🧠 Memory used by hotel data structures: {size} bytes")
            self.log_output.append(buf.getvalue().strip())

    def run_timings(self):
        with io.StringIO() as buf, redirect_stdout(buf):
            self.hotel.show_last_timings()
            self.log_output.append(buf.getvalue().strip())

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyleSheet("""
        QMainWindow, QWidget {
            background-color: #f0f0f0;
            color: #212121;
            font-family: 'Segoe UI', Arial, sans-serif;
        }
        /* --- จุดแก้ไข: ปรับเส้นขอบให้หนาขึ้น --- */
        QGroupBox {
            border: 2px solid #b0b0b0; /* หนา 2px และสีเข้มขึ้น */
            border-radius: 8px;
            margin-top: 12px;
            font-size: 13pt;
            font-weight: bold;
        }
        QGroupBox::title {
            subcontrol-origin: margin;
            subcontrol-position: top center;
            padding: 0 10px;
            color: #005a9e;
        }
        QTabWidget::pane {
            border: 1px solid #cccccc;
            border-radius: 5px;
        }
        QTabBar::tab {
            color: #424242;
            background-color: #e0e0e0;
            padding: 10px 20px;
            font-size: 11pt;
            border-top-left-radius: 6px;
            border-top-right-radius: 6px;
            border: 1px solid #cccccc;
            border-bottom: none;
        }
        QTabBar::tab:selected {
            color: #000000;
            background-color: #f0f0f0;
            font-weight: bold;
            border-bottom: 1px solid #f0f0f0;
        }
        QLabel {
            font-size: 11pt;
            padding-top: 5px;
            color: #333333;
        }
        QLineEdit, QTextEdit {
            background-color: #ffffff;
            border: 1px solid #bdbdbd;
            border-radius: 5px;
            padding: 8px;
            color: #212121;
            font-size: 11pt;
        }
        QTextEdit {
            font-family: Consolas, "Courier New", monospace;
            background-color: #f5f5f5;
        }
        QPushButton {
            background-color: #007bff;
            color: #ffffff;
            border: none;
            border-radius: 5px;
            padding: 10px;
            font-weight: bold;
            font-size: 11pt;
        }
        QPushButton:hover {
            background-color: #0056b3;
        }
        QPushButton:pressed {
            background-color: #004085;
        }
        QStatusBar {
            color: #555555;
            font-size: 10pt;
        }
    """)
    window = AnimatedHotelApp()
    window.show()
    sys.exit(app.exec_())