import math
import time
import os
import psutil
import functools

def timing_decorator(func):
    """Decorator ที่ใช้วัดและแสดงผลเวลาการทำงานของฟังก์ชัน"""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        start_time = time.perf_counter()
        result = func(*args, **kwargs)
        end_time = time.perf_counter()
        elapsed_time = end_time - start_time
        print(f"Executing '{func.__name__}' took {elapsed_time:.4f} seconds.")
        return result
    return wrapper

class HilbertHotel:
    """
    คลาสจำลองการทำงานของโรงแรมฮิลเบิร์ต (Hilbert's Hotel)
    จัดการแขกอนันต์จากช่องทางอนันต์ สู่ห้องพักอนันต์
    """
    ROOM_CAP = 50000 # กำหนดค่าสูงสุดของห้องที่จะสแกนเพื่อบันทึกไฟล์

    def __init__(self):
        """ khởi tạoสถานะของโรงแรม """
        # กฎหลัก: เก็บว่าแต่ละ channel มีแขกกี่คน (-1 คืออนันต์)
        self.existing_channels = {}
        # ข้อยกเว้น: เก็บห้องที่ถูกบังคับให้ "ว่าง"
        self.exceptional_empty_rooms = set()
        # ข้อยกเว้น: เก็บห้องที่ถูกบังคับให้ "มีแขก"
        self.manually_occupied_rooms = set()
        self.channel_input_mode = 0 # 0 = โหมดปกติ, 1 = โหมดที่สมมติว่ามี channel อนันต์

    def encode(self, channel: int, guest: int) -> int | None:
        """แปลง (channel, guest) ไปเป็นหมายเลขห้อง duy nhất"""
        if channel < 0 or guest < 0:
            return None
        # ใช้ Cantor pairing function
        return (channel + guest) * (channel + guest + 1) // 2 + guest

    def decode(self, room: int):
        """แปลงหมายเลขห้องกลับไปเป็น (channel, guest)"""
        if room is None or room < 0:
            return -1, -1
        w = int((math.sqrt(8 * room + 1) - 1) / 2)
        t = (w * w + w) // 2
        guest = room - t
        channel = w - guest
        return channel, guest

    def is_empty(self, room: int) -> bool:
        """
        ตรวจสอบว่าห้องว่างหรือไม่ โดยพิจารณาจากข้อยกเว้น (override) ก่อน
        แล้วจึงตรวจสอบตามกฎของ channel ปกติ
        """
        # ลำดับ 1: ตรวจสอบว่าถูกบังคับให้ "มีแขก" หรือไม่ (สำคัญสุด)
        if room in self.manually_occupied_rooms:
            return False

        # ลำดับ 2: ตรวจสอบว่าถูกบังคับให้ "ว่าง" หรือไม่
        if room in self.exceptional_empty_rooms:
            return True

        # ลำดับ 3: ถ้าไม่มีข้อยกเว้น ให้ใช้กฎปกติ
        channel, guest = self.decode(room)

        if channel not in self.existing_channels:
            return True # ถ้า channel ไม่มีอยู่จริง ห้องก็ว่าง

        num_guests = self.existing_channels[channel]
        if num_guests == -1: # ถ้าแขกใน channel นี้เป็นอนันต์ ห้องไม่ว่างแน่นอน
            return False
        
        if guest >= num_guests: # ถ้าหมายเลขแขกมีค่ามากกว่าจำนวนแขกทั้งหมดใน channel
            return True
            
        return False

    @timing_decorator
    def delete_by_room(self, room: int):
        """บังคับให้ห้องว่างโดยการเพิ่มเข้าไปใน set ข้อยกเว้น"""
        if self.is_empty(room):
            print(f"❌ Room {room} is already empty.")
            return
        
        self.exceptional_empty_rooms.add(room)
        # นำออกจาก set บังคับเต็ม เพื่อป้องกันสถานะขัดแย้ง
        self.manually_occupied_rooms.discard(room)
        print(f"✅ Room {room} has been manually set to empty.")

    @timing_decorator
    def display(self, map_size: tuple = (5, 5)):
        """แสดงผลแผนผังห้องพักในรูปแบบตาราง"""
        room_id = 0
        for _ in range(map_size[0]):
            row_str = []
            for _ in range(map_size[1]):
                if not self.is_empty(room_id):
                    ch, guest = self.decode(room_id)
                    row_str.append(f"R:{room_id:<3} G:({ch+1},{guest+1})")
                else:
                    row_str.append(f"R:{room_id:<3} G:None")
                room_id += 1
            print(" | ".join(row_str))

    def _memory_use(self):
        """แสดงผลการใช้หน่วยความจำของโปรแกรม"""
        process = psutil.Process(os.getpid())
        memory_info = process.memory_info()
        print(f"RSS Memory: {memory_info.rss / (1024 * 1024):.2f} MB")
        print(f"VMS Memory: {memory_info.vms / (1024 * 1024):.2f} MB")

    def save_report_to_file(self, filepath: str):
        """
        บันทึกสถานะของโรงแรมลงไฟล์
        จะคำนวณหาห้องหมายเลขสูงสุดจากทุกแหล่งข้อมูล (channels และ manual exceptions)
        """
        # 1. คำนวณห้องสูงสุดจากกฎ channel ปกติ
        finite_channels = {ch: num for ch, num in self.existing_channels.items() if num > 0}
        highest_from_channels = 0
        if finite_channels:
            rooms = [self.encode(ch, num - 1) for ch, num in finite_channels.items()]
            if rooms:
                highest_from_channels = max(rooms)

        # 2. คำนวณห้องสูงสุดจาก Set ข้อยกเว้น
        all_manual_rooms = list(self.exceptional_empty_rooms) + list(self.manually_occupied_rooms)
        highest_from_manual = max(all_manual_rooms) if all_manual_rooms else 0
        
        # 3. หาห้องหมายเลขสูงสุดที่แท้จริงจากทุกแหล่ง
        calculated_highest_room = max(highest_from_channels, highest_from_manual)
        max_room_to_scan = min(calculated_highest_room, self.ROOM_CAP)

        try:
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write("# Hilbert Hotel Room Report\n")
                f.write("# This section contains the core state data.\n")
                f.write(f"EXISTING_CHANNELS: {self.existing_channels}\n")
                f.write(f"EXCEPTIONAL_EMPTY_ROOMS: {self.exceptional_empty_rooms}\n")
                f.write(f"MANUALLY_OCCUPIED_ROOMS: {self.manually_occupied_rooms}\n")
                f.write("---\n")
                f.write(f"# Room status from 0 to {max_room_to_scan}\n")

                for room_id in range(max_room_to_scan + 1):
                    if not self.is_empty(room_id):
                        ch, guest = self.decode(room_id)
                        f.write(f"R: {room_id:<5} G: (Channel: {ch + 1}, Guest: {guest + 1})\n")
                    else:
                        f.write(f"R: {room_id:<5} G: None\n")
            
            print(f"✅ Report for rooms 0-{max_room_to_scan} saved to '{filepath}'")

        except Exception as e:
            print(f"❌ Error saving report: {e}")


hotel = HilbertHotel()

while True:
    print("\n=== Hilbert Hotel Management ===\n")
    print(" 1. Add Guests to Channels")
    print(" 2. Manually Occupy a Room")
    print(" 3. Manually Empty a Room")
    print(" 4. Find Guest by Room Number")
    print(" 5. Find Room by Guest ID")
    print(" 6. Display Hotel Sample")
    print(" 7. Show Memory Usage")
    print(" 8. Save Report to File")
    print(" 9. Exit")
    
    cmd = input("\nEnter command: ").strip().lower()

    try:
        if cmd == "9":
            print("Exiting the Hilbert Hotel. Goodbye!")
            break
        
        elif cmd == "1":
            existing = input("Add to an existing channel? (y/n): ").lower()
            if existing == 'y':
                channel_num = int(input("Enter channel number to add guests to: "))
                channel_idx = channel_num - 1
                
                if hotel.existing_channels.get(channel_idx) == -1:
                    print(f"❌ Channel {channel_num} already has infinite guests.")
                    continue
                    
                num_to_add = int(input("Enter number of guests to add (-1 for infinite): "))
                if num_to_add == -1:
                    hotel.existing_channels[channel_idx] = -1
                    print(f"✅ Channel {channel_num} now has infinite guests.")
                else:
                    current_guests = hotel.existing_channels.get(channel_idx, 0)
                    hotel.existing_channels[channel_idx] = current_guests + num_to_add
                    print(f"✅ Added {num_to_add} guests. Channel {channel_num} now has {hotel.existing_channels[channel_idx]} guests.")
            else:
                if hotel.existing_channels:
                    start_channel_idx = max(hotel.existing_channels.keys()) + 1
                else:
                    start_channel_idx = 0
                
                print(f"\nStarting with new channel {start_channel_idx + 1}. Enter number of guests for each channel.")
                print("(-1 for infinite, -2 to stop adding channels)")
                
                channel_idx = start_channel_idx - 1
                while True:
                    channel_idx += 1
                    inp_str = input(f"Guests for channel {channel_idx + 1}: ")
                    inp = int(inp_str)
                    if inp == -2:
                        break
                    hotel.existing_channels[channel_idx] = inp

        elif cmd == "2": # Manually Occupy a Room
            room = int(input("Enter Room ID to manually occupy: "))
            if not hotel.is_empty(room):
                print(f"❌ Room {room} is already occupied.")
            else:
                hotel.manually_occupied_rooms.add(room)
                hotel.exceptional_empty_rooms.discard(room)
                print(f"✅ Room {room} has been manually occupied.")

        elif cmd == "3": # Manually Empty a Room
            room = int(input("Enter Room ID to manually empty: "))
            hotel.delete_by_room(room)

        elif cmd == "4": # Find Guest by Room
            room = int(input("Enter Room ID: "))
            if hotel.is_empty(room):
                print(f"Room {room} is empty.")
            else:
                ch, guest = hotel.decode(room)
                print(f"Room {room} is occupied by Guest from (Channel: {ch + 1}, Seat: {guest + 1})")

        elif cmd == "5": # Find Room by Guest
            ch_str, g_str = input("Enter (channel, guest) separated by a comma or space: ").replace(',', ' ').split()
            ch_num, g_num = int(ch_str), int(g_str)
            room = hotel.encode(ch_num - 1, g_num - 1)
            print(f"Guest (Channel: {ch_num}, Guest: {g_num}) should be in Room: {room}.")
            if hotel.is_empty(room):
                print("However, that room is currently empty.")
            else:
                print("And that room is indeed occupied.")

        elif cmd == "6": # Display Sample
            dims = input("Enter display dimension (rows cols), e.g., '5 5': ").split()
            if len(dims) == 2:
                hotel.display((int(dims[0]), int(dims[1])))
            else:
                hotel.display()

        elif cmd == "7": # Show Memory
            hotel._memory_use()

        elif cmd == "8": # Save Report
            filepath = input("Enter filename to save (e.g., report.txt): ").strip()
            if filepath:
                hotel.save_report_to_file(filepath)
            else:
                print("❌ Save cancelled. No filename provided.")
        
        else:
            print("Unknown command. Please try again.")

    except ValueError:
        print("❌ Invalid input. Please enter numbers where required.")
    except Exception as e:
        print(f"An unexpected error occurred: {e}")