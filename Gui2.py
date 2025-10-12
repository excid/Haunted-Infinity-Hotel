import io
import sys
from contextlib import redirect_stdout
from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLineEdit, QTextEdit, QGroupBox, QFormLayout
)
from HilbertHotel import HilbertHotelLazy

class OutputRedirector:
    def __enter__(self):
        self.buffer = io.StringIO()
        self._stdout = sys.stdout
        sys.stdout = self.buffer
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        sys.stdout = self._stdout

    def get_output(self):
        return self.buffer.getvalue().strip()

class HotelApp(QWidget):
    def __init__(self):
        super().__init__()
        self.hotel = HilbertHotelLazy()
        self.setWindowTitle("Hilbert Hotel (Full Qt Edition)")
        self.resize(700, 650)

        main_layout = QVBoxLayout()

        # --- Section 1: Add / Add Manual ---
        add_group = QGroupBox("Add Guests / Manual Room")
        add_layout = QFormLayout()
        self.add_input = QLineEdit()
        self.add_input.setPlaceholderText("e.g. guest/bus/plane... or 10/100")
        add_btn = QPushButton("➕ Add")
        add_btn.clicked.connect(self.add_entity)

        self.manual_input = QLineEdit()
        self.manual_input.setPlaceholderText("Room number (integer)")
        manual_btn = QPushButton("🏠 Add Manual Room")
        manual_btn.clicked.connect(self.add_manual)

        add_layout.addRow("Add Type:", self.add_input)
        add_layout.addRow(add_btn)
        add_layout.addRow("Manual Room:", self.manual_input)
        add_layout.addRow(manual_btn)
        add_group.setLayout(add_layout)

        # --- Section 2: Find Guest / Room ---
        find_group = QGroupBox("Find Guest / Room")
        find_layout = QHBoxLayout()
        self.guest_input = QLineEdit()
        self.guest_input.setPlaceholderText("Guest ID")
        guest_btn = QPushButton("🔍 Find Guest")
        guest_btn.clicked.connect(self.find_guest)

        self.room_input = QLineEdit()
        self.room_input.setPlaceholderText("Room Number")
        room_btn = QPushButton("🏨 Find Room")
        room_btn.clicked.connect(self.find_room)

        find_layout.addWidget(self.guest_input)
        find_layout.addWidget(guest_btn)
        find_layout.addWidget(self.room_input)
        find_layout.addWidget(room_btn)
        find_group.setLayout(find_layout)

        # --- Section 3: Hierarchy ---
        hier_group = QGroupBox("Find by Hierarchy")
        hier_layout = QFormLayout()
        self.addid_input = QLineEdit()
        self.addid_input.setPlaceholderText("Add ID (integer)")
        self.address_input = QLineEdit()
        self.address_input.setPlaceholderText("Address path (e.g. g_idx/b_idx/p_idx)")
        hier_btn = QPushButton("📚 Search Hierarchy")
        hier_btn.clicked.connect(self.find_hier)
        hier_layout.addRow("Add ID:", self.addid_input)
        hier_layout.addRow("Address:", self.address_input)
        hier_layout.addRow(hier_btn)
        hier_group.setLayout(hier_layout)

        # --- Section 4: Delete / Get Address ---
        del_group = QGroupBox("Delete or Get Address")
        del_layout = QHBoxLayout()
        self.delete_input = QLineEdit()
        self.delete_input.setPlaceholderText("Guest ID or Room Number")
        del_btn = QPushButton("❌ Delete")
        del_btn.clicked.connect(self.delete_guest)

        self.getaddr_input = QLineEdit()
        self.getaddr_input.setPlaceholderText("Guest ID")
        getaddr_btn = QPushButton("📫 Get Address")
        getaddr_btn.clicked.connect(self.get_address)

        del_layout.addWidget(self.delete_input)
        del_layout.addWidget(del_btn)
        del_layout.addWidget(self.getaddr_input)
        del_layout.addWidget(getaddr_btn)
        del_group.setLayout(del_layout)

        # --- Section 5: Save / Memory / Timing / Exit ---
        extra_group = QGroupBox("System Commands")
        extra_layout = QHBoxLayout()
        self.save_input = QLineEdit()
        self.save_input.setPlaceholderText("Filename (e.g. save1.txt)")
        save_btn = QPushButton("💾 Save to File")
        save_btn.clicked.connect(self.save_to_file)

        mem_btn = QPushButton("🧠 Memory Used")
        mem_btn.clicked.connect(self.memory_used)

        timing_btn = QPushButton("⏱ Show Timings")
        timing_btn.clicked.connect(self.show_timings)

        exit_btn = QPushButton("🚪 Exit")
        exit_btn.clicked.connect(self.close)

        extra_layout.addWidget(self.save_input)
        extra_layout.addWidget(save_btn)
        extra_layout.addWidget(mem_btn)
        extra_layout.addWidget(timing_btn)
        extra_layout.addWidget(exit_btn)
        extra_group.setLayout(extra_layout)

        # --- Section 6: Snapshot ---
        snap_btn = QPushButton("📸 Snapshot (Show Current Hotel State)")
        snap_btn.clicked.connect(self.snapshot)

        # --- Section 7: Output Log ---
        output_group = QGroupBox("Hotel Log")
        output_layout = QVBoxLayout()
        self.output = QTextEdit()
        self.output.setReadOnly(True)
        output_layout.addWidget(self.output)
        output_group.setLayout(output_layout)

        # Combine all sections
        main_layout.addWidget(add_group)
        main_layout.addWidget(find_group)
        main_layout.addWidget(hier_group)
        main_layout.addWidget(del_group)
        main_layout.addWidget(extra_group)
        main_layout.addWidget(snap_btn)
        main_layout.addWidget(output_group)
        self.setLayout(main_layout)

    # --- Helper ---
    def show_output(self, func, *args, **kwargs):
        with OutputRedirector() as out:
            result = func(*args, **kwargs)
        printed = out.get_output()
        if printed:
            self.output.append(printed)
        return result

    # --- Functional Methods ---
    def add_entity(self):
        arg = self.add_input.text().strip()
        if not arg:
            self.output.append("⚠️ Please enter something to add.")
            return
        self.show_output(self.hotel.add, arg)
        self.add_input.clear()

    def add_manual(self):
        try:
            room = int(self.manual_input.text())
            self.show_output(self.hotel.add_manual, room)
            self.manual_input.clear()
        except ValueError:
            self.output.append("⚠️ Invalid room number.")

    def find_guest(self):
        try:
            gid = int(self.guest_input.text())
            room = self.show_output(self.hotel.search_by_guest, gid)
            if room:
                self.output.append(f"🛏️ Guest {gid} → Room {room}")
            else:
                self.output.append("❌ Guest not found.")
        except ValueError:
            self.output.append("⚠️ Invalid guest ID input.")

    def find_room(self):
        try:
            room = int(self.room_input.text())
            gid = self.show_output(self.hotel.search_by_room, room)
            if gid:
                self.output.append(f"🏨 Room {room} → Guest {gid}")
            else:
                self.output.append("❌ No guest in this room.")
        except ValueError:
            self.output.append("⚠️ Invalid room number input.")

    def find_hier(self):
        try:
            add_id = int(self.addid_input.text())
            addr = self.address_input.text()
            res = self.show_output(self.hotel.search_by_hierarchy, add_id, addr)
            if res:
                self.output.append(f"📘 Hierarchy search result: {res}")
            else:
                self.output.append("❌ Not found.")
        except ValueError:
            self.output.append("⚠️ Add ID must be integer.")

    def delete_guest(self):
        val = self.delete_input.text().strip()
        if not val:
            self.output.append("⚠️ Enter guest ID or room number to delete.")
            return
        self.show_output(self.hotel.delete_guest, val)
        self.delete_input.clear()

    def get_address(self):
        try:
            gid = int(self.getaddr_input.text())
            result = self.show_output(self.hotel.get_guest_address, gid)
            if result:
                add_id, address = result
                self.output.append(f"📫 Guest {gid} → Add ID: {add_id}, Address: {address}")
            else:
                self.output.append(f"❌ Guest {gid} not found.")
        except ValueError:
            self.output.append("⚠️ Invalid guest ID input.")

    def snapshot(self):
        result = self.show_output(self.hotel.snapshot)
        if result:
            self.output.append("📸 Snapshot:\n" + str(result))

    def save_to_file(self):
        filename = self.save_input.text().strip()
        if not filename:
            self.output.append("⚠️ Please enter a filename.")
            return
        self.show_output(self.hotel.save_to_file, filename)
        self.output.append(f"💾 Saved to {filename}")

    def memory_used(self):
        result = self.show_output(self.hotel.memory_used)
        self.output.append(f"🧠 Memory Used: {result}")

    def show_timings(self):
        self.show_output(self.hotel.show_last_timings)

if __name__ == "__main__":
    app = QApplication([])
    window = HotelApp()
    window.show()
    app.exec_()