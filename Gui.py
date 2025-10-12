from PyQt5.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLineEdit, QTextEdit, QLabel, QGroupBox, QFormLayout
)
from draft2 import HilbertHotelLazy


class HotelApp(QWidget):
    def __init__(self):
        super().__init__()
        self.hotel = HilbertHotelLazy()
        self.setWindowTitle("Hilbert Hotel (Qt Edition)")
        self.resize(500, 400)

        # Main layout
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(15, 15, 15, 15)
        main_layout.setSpacing(12)

        # Section 1: Add Guests
        add_group = QGroupBox("Add Guests by Channel")
        add_layout = QFormLayout()
        self.channel_input = QLineEdit()
        self.channel_input.setPlaceholderText("Enter channel number")
        self.count_input = QLineEdit()
        self.count_input.setPlaceholderText("Enter guest count")
        add_btn = QPushButton("➕ Add Channel")
        add_btn.clicked.connect(self.add_channel)

        add_layout.addRow("Channel:", self.channel_input)
        add_layout.addRow("Count:", self.count_input)
        add_layout.addRow(add_btn)
        add_group.setLayout(add_layout)

        # Section 2: Find Guest
        search_group = QGroupBox("Search Guest")
        search_layout = QFormLayout()
        self.guest_input = QLineEdit()
        self.guest_input.setPlaceholderText("Enter guest ID")
        guest_btn = QPushButton("🔍 Find Guest")
        guest_btn.clicked.connect(self.find_guest)

        search_layout.addRow("Guest ID:", self.guest_input)
        search_layout.addRow(guest_btn)
        search_group.setLayout(search_layout)

        # Section 3: Output
        output_group = QGroupBox("Hotel Log")
        output_layout = QVBoxLayout()
        self.output = QTextEdit()
        self.output.setReadOnly(True)
        output_layout.addWidget(self.output)
        output_group.setLayout(output_layout)

        # Add sections to main layout
        main_layout.addWidget(add_group)
        main_layout.addWidget(search_group)
        main_layout.addWidget(output_group)

        self.setLayout(main_layout)

    def add_channel(self):
        try:
            ch = int(self.channel_input.text())
            count = int(self.count_input.text())
            self.hotel.add_by_channel(ch, count)
            self.output.append(f"✅ Added {count} guests from channel {ch}")
        except ValueError:
            self.output.append("⚠️ Invalid input for channel or count.")

    def find_guest(self):
        try:
            gid = int(self.guest_input.text())
            room = self.hotel.search_by_guest(gid)
            if room:
                self.output.append(f"🛏️ Guest {gid} → Room {room}")
            else:
                self.output.append(f"❌ Guest {gid} not found.")
        except ValueError:
            self.output.append("⚠️ Invalid input for guest ID.")


if __name__ == "__main__":
    app = QApplication([])
    window = HotelApp()
    window.show()
    app.exec_()
