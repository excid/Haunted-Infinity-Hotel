# Save this file as HotelVisualizerWidget.py

import random
import io
from contextlib import redirect_stdout
from PyQt5.QtWidgets import QWidget, QLabel, QGraphicsOpacityEffect
from PyQt5.QtCore import (
    QPropertyAnimation, QEasingCurve, QPoint, QRect, QParallelAnimationGroup, 
    QSequentialAnimationGroup, QPauseAnimation, pyqtProperty, Qt
)
from PyQt5.QtGui import QColor, QFont

class RoomWidget(QLabel):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._color = QColor("#2a3b4f")

    @pyqtProperty(QColor)
    def color(self):
        return self._color

    @color.setter
    def color(self, value):
        self._color = value
        self.setStyleSheet(f"""
            background-color: {self._color.name()};
            color: #ffffff;
            border-radius: 5px;
            border: 1px solid #101820;
        """)

class HotelVisualizerWidget(QWidget):
    # --- Visual Configuration ---
    ROOM_WIDTH = 85  # ปรับขนาดห้องให้เล็กลงเล็กน้อยเพื่อแสดงผล 100 ห้อง
    ROOM_HEIGHT = 50
    ROOM_MARGIN = 8
    ROOM_COLOR = QColor("#3c4a5c")
    TEXT_COLOR = QColor("#ffffff")
    NEW_GUEST_COLOR = QColor("#00abf0")
    HIGHLIGHT_COLOR = QColor("#e9c968")

    def __init__(self, hotel_logic, parent=None):
        super().__init__(parent)
        self.hotel = hotel_logic
        self.room_widgets = {}

    def _get_room_position(self, room_number):
        cols_per_row = max(1, self.width() // (self.ROOM_WIDTH + self.ROOM_MARGIN))
        col = (room_number - 1) % cols_per_row
        row = (room_number - 1) // cols_per_row
        x = col * (self.ROOM_WIDTH + self.ROOM_MARGIN) + self.ROOM_MARGIN
        y = row * (self.ROOM_HEIGHT + self.ROOM_MARGIN) + self.ROOM_MARGIN
        return QPoint(x, y)

    def _create_room_widget(self, guest_id, room_number, color=ROOM_COLOR):
        widget = RoomWidget(f"R:{room_number}\nG:{guest_id}", self) # ย่อข้อความ
        widget.setFixedSize(self.ROOM_WIDTH, self.ROOM_HEIGHT)
        widget.setAlignment(Qt.AlignCenter)
        widget.setFont(QFont("Segoe UI", 8, QFont.Bold)) # ปรับขนาดฟอนต์ในห้อง
        widget.color = color
        return widget

    def update_display(self):
        for widget in self.room_widgets.values(): widget.deleteLater()
        self.room_widgets.clear()
        # *** CHANGE: Increased limit to 100 ***
        snapshot = self.hotel.snapshot(limit=100, get_dict=True) or {}
        for room_num, guest_id in snapshot.items():
            pos = self._get_room_position(room_num)
            widget = self._create_room_widget(guest_id, room_num)
            widget.move(pos)
            widget.show()
            self.room_widgets[room_num] = widget

    def animate_highlight_room(self, room_to_find: int):
        if room_to_find not in self.room_widgets: return
        widget = self.room_widgets[room_to_find]
        current_geo = widget.geometry()
        self.highlight_animation = QSequentialAnimationGroup()
        pop_out_group = QParallelAnimationGroup()
        pop_anim = QPropertyAnimation(widget, b"geometry"); pop_anim.setDuration(200); pop_anim.setEndValue(current_geo.adjusted(-5, -5, 5, 5))
        color_anim = QPropertyAnimation(widget, b"color"); color_anim.setDuration(200); color_anim.setEndValue(self.HIGHLIGHT_COLOR)
        pop_out_group.addAnimation(pop_anim); pop_out_group.addAnimation(color_anim)
        pause = QPauseAnimation(800)
        return_group = QParallelAnimationGroup()
        return_anim = QPropertyAnimation(widget, b"geometry"); return_anim.setDuration(300); return_anim.setEndValue(current_geo)
        return_color_anim = QPropertyAnimation(widget, b"color"); return_color_anim.setDuration(300); return_color_anim.setEndValue(self.ROOM_COLOR)
        return_group.addAnimation(return_anim); return_group.addAnimation(return_color_anim)
        self.highlight_animation.addAnimation(pop_out_group); self.highlight_animation.addAnimation(pause); self.highlight_animation.addAnimation(return_group)
        self.highlight_animation.start()

    def animate_delete(self, identifier: str):
        # *** CHANGE: Increased limit to 100 ***
        state_before = self.hotel.snapshot(limit=100, get_dict=True) or {}
        room_to_delete = None
        if identifier.upper().startswith('G'):
            try:
                gid_to_find = int(identifier[1:])
                for r, g in state_before.items():
                    if g == gid_to_find: room_to_delete = r; break
            except ValueError: pass
        else:
            try: room_to_delete = int(identifier)
            except ValueError: pass
        output_log = io.StringIO();
        with redirect_stdout(output_log): self.hotel.delete_guest(identifier)
        # *** CHANGE: Increased limit to 100 ***
        state_after = self.hotel.snapshot(limit=100, get_dict=True) or {}
        self.animation_group = QParallelAnimationGroup()
        new_widgets = {}
        if room_to_delete and room_to_delete in self.room_widgets:
            widget_to_delete = self.room_widgets.pop(room_to_delete)
            opacity = QGraphicsOpacityEffect(); widget_to_delete.setGraphicsEffect(opacity)
            fade_out = QPropertyAnimation(opacity, b"opacity"); fade_out.setDuration(800); fade_out.setEndValue(0.0)
            fade_out.finished.connect(widget_to_delete.deleteLater)
            fall_anim = QPropertyAnimation(widget_to_delete, b"pos"); fall_anim.setDuration(800); fall_anim.setEndValue(QPoint(widget_to_delete.x(), self.height())); fall_anim.setEasingCurve(QEasingCurve.InQuad)
            self.animation_group.addAnimation(fade_out); self.animation_group.addAnimation(fall_anim)
        for room_after, guest_after in state_after.items():
            start_pos, widget_to_animate = None, None
            for room_before, guest_before in state_before.items():
                if guest_before == guest_after:
                    start_pos = self._get_room_position(room_before)
                    widget_to_animate = self.room_widgets.pop(room_before, None)
                    break
            if widget_to_animate:
                new_widgets[room_after] = widget_to_animate
                end_pos = self._get_room_position(room_after)
                if start_pos != end_pos:
                    move_anim = QPropertyAnimation(widget_to_animate, b"pos"); move_anim.setDuration(1200); move_anim.setStartValue(start_pos); move_anim.setEndValue(end_pos); move_anim.setEasingCurve(QEasingCurve.InOutCubic)
                    self.animation_group.addAnimation(move_anim)
        for leftover_widget in self.room_widgets.values(): leftover_widget.deleteLater()
        self.room_widgets = new_widgets
        self.animation_group.finished.connect(self.update_display)
        self.animation_group.start()
        return output_log.getvalue()
        
    def animate_add_manual(self, room_number: int):
        output_log = io.StringIO()
        with redirect_stdout(output_log): add_successful = self.hotel.add_manual(room_number)
        if not add_successful: return output_log.getvalue(), False
        self.update_display() # For simplicity, just refresh after manual add
        return output_log.getvalue(), True

    def animate_snapshot(self):
        for widget in self.room_widgets.values(): widget.deleteLater()
        self.room_widgets.clear()
        # *** CHANGE: Increased limit to 100 ***
        state = self.hotel.snapshot(limit=100, get_dict=True) or {}
        if not state: return
        self.animation_group = QParallelAnimationGroup()
        new_widgets_map = {}
        for room_num, guest_id in state.items():
            widget = self._create_room_widget(guest_id, room_num)
            new_widgets_map[room_num] = widget
            end_pos = self._get_room_position(room_num)
            side = random.choice(['left', 'right', 'top', 'bottom'])
            if side == 'left': start_pos = QPoint(-self.ROOM_WIDTH, end_pos.y())
            elif side == 'right': start_pos = QPoint(self.width(), end_pos.y())
            elif side == 'top': start_pos = QPoint(end_pos.x(), -self.ROOM_HEIGHT)
            else: start_pos = QPoint(end_pos.x(), self.height())
            widget.move(start_pos); widget.show()
            move_anim = QPropertyAnimation(widget, b"pos"); move_anim.setDuration(1500); move_anim.setStartValue(start_pos); move_anim.setEndValue(end_pos); move_anim.setEasingCurve(QEasingCurve.OutExpo)
            opacity_effect = QGraphicsOpacityEffect(opacity=0.0); widget.setGraphicsEffect(opacity_effect)
            fade_anim = QPropertyAnimation(opacity_effect, b"opacity"); fade_anim.setDuration(1000); fade_anim.setEndValue(1.0)
            self.animation_group.addAnimation(move_anim); self.animation_group.addAnimation(fade_anim)
        self.room_widgets = new_widgets_map
        self.animation_group.start()

    def animate_add(self, hierarchy_str: str):
        # *** CHANGE: Increased limit to 100 ***
        state_before = self.hotel.snapshot(limit=100, get_dict=True) or {}
        output_log = io.StringIO();
        with redirect_stdout(output_log): add_successful = self.hotel.add(hierarchy_str)
        if not add_successful: return output_log.getvalue()
        # *** CHANGE: Increased limit to 100 ***
        state_after = self.hotel.snapshot(limit=100, get_dict=True) or {}
        self.animation_group = QParallelAnimationGroup()
        new_widgets = {}
        for room_after, guest_after in state_after.items():
            start_pos, widget_to_animate, is_new_guest = None, None, True
            for room_before, guest_before in state_before.items():
                if guest_before == guest_after:
                    start_pos = self._get_room_position(room_before)
                    widget_to_animate = self.room_widgets.pop(room_before, None)
                    is_new_guest = False; break
            end_pos = self._get_room_position(room_after)
            if is_new_guest:
                widget_to_animate = self._create_room_widget(guest_after, room_after, self.NEW_GUEST_COLOR)
                start_pos = QPoint(end_pos.x(), end_pos.y() - self.ROOM_HEIGHT)
                opacity = QGraphicsOpacityEffect(opacity=0.0); widget_to_animate.setGraphicsEffect(opacity)
                fade_in_anim = QPropertyAnimation(opacity, b"opacity", self); fade_in_anim.setDuration(800); fade_in_anim.setEndValue(1.0)
                self.animation_group.addAnimation(fade_in_anim)
            if widget_to_animate:
                new_widgets[room_after] = widget_to_animate; widget_to_animate.move(start_pos); widget_to_animate.show()
                move_anim = QPropertyAnimation(widget_to_animate, b"pos", self); move_anim.setDuration(1200); move_anim.setStartValue(start_pos); move_anim.setEndValue(end_pos); move_anim.setEasingCurve(QEasingCurve.InOutCubic)
                self.animation_group.addAnimation(move_anim)
        for old_widget in self.room_widgets.values(): old_widget.deleteLater()
        self.room_widgets = new_widgets
        self.animation_group.finished.connect(self.update_display)
        self.animation_group.start()
        return output_log.getvalue()