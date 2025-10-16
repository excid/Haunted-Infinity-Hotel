import math
import time
import os
import psutil
import functools
from tkinter import filedialog
import tkinter

def timing_decorator(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        start_time = time.perf_counter()  # Start the timer
        result = func(*args, **kwargs)    # Call the original function
        end_time = time.perf_counter()    # Stop the timer
        elapsed_time = end_time - start_time
        print(f"Executing '{func.__name__}' took {elapsed_time:.4f} seconds.")
        return result
    return wrapper

class HilbertHotel:
    ROOM_CAP = 999999999999
    def __init__(self):
        self.existing_chanel = {}
        self.exceptional_room = set()
        self.force_occupied = set()
        self.chanel_input_mode = 0 #0 for finite chanel, 1 for infinite chanel
        self.reserved_seats = {}  # EDIT: per-channel reserved seat indices created by manual occupancy

    def encode(self, channel: int, guest: int) -> int | None:
        if channel == -1 or guest == -1:
            return None
        # EDIT: map guest label -> actual seat by skipping reserved seats (no sorted)
        k = guest
        s = k
        rs = self.reserved_seats.get(channel, set())
        while True:  # fixed-point: s = k + count(reserved <= s)
            cnt = 0
            for r in rs:
                if r <= s:
                    cnt += 1
            new_s = k + cnt
            if new_s == s:
                break
            s = new_s
        z = (channel + s) * (channel + s + 1) // 2 + s
        # EDIT: avoid landing on globally forced-empty rooms
        while z in self.exceptional_room:
            z += 1
        return z
    
    def decode(self, z):
        if z is None:
            return -1, -1
        w = int((math.sqrt(8 * z + 1) - 1) // 2)
        t = w * (w + 1) // 2
        guest = z - t
        channel = w - guest
        return channel, guest

    @timing_decorator
    def display(self, map_size : tuple = (5,5)):
        room_id = 0
        for i in range(map_size[0]):
            for j in range(map_size[1]):
                ch_and_seat = self.decode(room_id)
                print(f"R : {room_id} G: {(ch_and_seat[0] + 1, ch_and_seat[1] + 1) if not self.is_empty(room_id) else None}", end = " ")
                room_id += 1
            print("\n")
            
    @timing_decorator
    def displayOccupiedRoom(self, map_size : tuple = (5,5)):
        room_id = 0
        for i in range(map_size[0]):
            availableRoom = []
            for j in range(map_size[1]):
                if not self.is_empty(room_id):
                    availableRoom.append(str(room_id)+str(f" G: {(self.decode(room_id)[0] + 1, self.decode(room_id)[1] + 1)}"))
                room_id += 1
            print(", ".join(availableRoom))
            
    @timing_decorator
    def delete_by_room(self, room: int):
        if self.is_empty(room):
            print(f"❌ Room {room} is already Empty.")
            return
        try:
            self.exceptional_room.add(room)
        except:
            pass
        try:
            self.force_occupied.remove(room)
            # EDIT: unreserve the seat for this channel if it was manually occupied
            ch, seat = self.decode(room)
            if ch >= 0:
                self.reserved_seats.get(ch, set()).discard(seat)
        except:
            pass
        print(room)
        print(self.exceptional_room)  # EDIT: removed sorting
            
    def is_empty(self, room):
        incoming_path = self.decode(room)
        if room in self.exceptional_room:
            return True
        
        if room in self.force_occupied:
            return False
        
        if self.chanel_input_mode:
            if len(self.existing_chanel) == 0:
                return False
            elif incoming_path[0] > int(max(self.existing_chanel.keys())):
                return False
        
        if incoming_path[0] not in self.existing_chanel:
            return True
        
        # EDIT: respect reserved seats and hole-skipping when deciding occupancy
        ch, seat = incoming_path
        if seat in self.reserved_seats.get(ch, set()):
            return False  # seat reserved by manual occupancy

        # label = seat index minus how many reserved seats are <= this seat (no sorted)
        label = seat - sum(1 for r in self.reserved_seats.get(ch, set()) if r <= seat)
        guests = self.existing_chanel[ch]

        if guests == -1:
            # infinite: occupied iff the encoded position equals this exact room
            return self.encode(ch, label) != room

        if guests <= 0:
            return True

        if label >= guests:
            return True

        # finite: confirm this exact room matches the mapping after skipping holes
        return self.encode(ch, label) != room
    
    def _memory_use(self):
        process = psutil.Process(os.getpid())
        memory_info = process.memory_info()
        print(f"RSS Memory: {memory_info.rss / (1024 * 1024):.2f} MB")
        print(f"VMS Memory: {memory_info.vms / (1024 * 1024):.2f} MB")

    def save_report_to_file(self, filepath: str):
        finite_channels = {ch: num for ch, num in self.existing_chanel.items() if num > 0}
        highest_from_channels = 0
        if finite_channels:
            rooms = [self.encode(ch, num - 1) for ch, num in finite_channels.items()]
            if rooms: highest_from_channels = max(rooms)

        # 2. คำนวณห้องสูงสุดจาก Set ข้อยกเว้น
        all_manual_rooms = list(self.exceptional_room) + list(self.force_occupied)
        highest_from_manual = max(all_manual_rooms) if all_manual_rooms else 0

        # 3. หาค่าสูงสุดจากทุกแหล่ง
        calculated_highest_room = max(highest_from_channels, highest_from_manual)
        max_room_to_scan = min(calculated_highest_room, self.ROOM_CAP)

        try:
            with open(filepath, 'w') as f:
                f.write("# Hilbert Hotel Room Report\n")
                f.write(f"EXISTING_CHANNELS: {self.existing_chanel}\n")
                f.write(f"EXCEPTIONAL_EMPTY_ROOMS: {self.exceptional_room}\n")  # EDIT: no sorting
                f.write(f"FORCED_OCCUPIED_ROOMS: {self.force_occupied}\n")      # EDIT: no sorting
                f.write("---\n")

                for room_id in range(max_room_to_scan + 1):
                    if not self.is_empty(room_id):
                        ch, guest = self.decode(room_id)
                        f.write(f"R : {room_id} G: {(ch + 1, guest + 1)}\n")
                    else:
                        f.write(f"R : {room_id} G: None\n")
            
            print(f"✅ Report automatically generated for rooms 0-{max_room_to_scan} and saved to '{filepath}'")

        except Exception as e:
            print(f"❌ Error saving report: {e}")
    
hotel = HilbertHotel()
last_operation_time = 0

i = 0
while True:
    try:
        print("\n=== Hilbert Hotel ===\n")
        print("Commands:")
        print("  1. Add guest (channel, guest)")
        print("  2. Manual Add (Room ID):")
        print("  3. Manual Delete (Room ID):")
        print("  4. Search Guest by room (Room Number)")
        print("  5. Search Room by guest (chanel, guest)")
        print("  6. display sample")
        print("  7. display exist")
        print("  8. show memory use")
        print("  9. save to file ")
        print("  10. exit")

        cmd = input("Enter command : ").strip().lower()
        if cmd == "10":
            break
        elif cmd == "1":
            exisiting_chanel = input("Do you want to add guest in existing chanel or custom channel adding? ? (y/n) : ")
            if exisiting_chanel.lower() == 'y':
                chanel = int(input("Enter chanel you wish to add : ")) - 1
                start_time = time.perf_counter()
                if chanel not in hotel.existing_chanel:
                    print(f"chanel {chanel + 1} does not exist. It will be created.")
                    hotel.existing_chanel[chanel] = 0
                if hotel.existing_chanel[chanel] == -1:
                    print(f"chanel {chanel} has infinite guest. You can not add more guest.")
                    continue
                start_time = time.perf_counter()
                guest = int(input("Enter guest number you wish to add : "))
                if guest == -1:
                    print(f"chanel {chanel} will have infinite guest now.")
                    hotel.existing_chanel[chanel] = -1
                    continue
                hotel.existing_chanel[chanel] += guest
                last_operation_time = time.perf_counter() - start_time
                print(f"Operation complete with {last_operation_time} second\n")
                continue
                
            if hotel.existing_chanel:
                chanel = max(hotel.existing_chanel.keys())
            else:
                chanel = -1
            ans = input("Are there infinite channel ? (y/n) : ").strip().lower()
            if ans == 'y':
                hotel.chanel_input_mode = 1
            while True:
                chanel += 1
                if chanel in hotel.existing_chanel.keys():
                    inp = int(input(f"Channel {chanel} have pre-existence with {'inf' if hotel.existing_chanel[chanel] == -1 else hotel.existing_chanel[chanel]} Guest\nPerforming this action will add guest to that channel | (-1 for infinity) (-2 to exit) :"))
                    if hotel.existing_chanel[chanel] == -1:
                        print("Channel Already have inf guest operation does not have valuable change skipping operation")
                        continue
                    else:
                        hotel.existing_chanel[chanel] += inp
                else:
                    inp = int(input(f"Number of guest in channel {chanel + 1} | (-1 for infinity) (-2 to exit): ")) 
                if inp == -2:
                    break
                start_time = time.perf_counter()
                hotel.existing_chanel[chanel] = inp
                last_operation_time = time.perf_counter() - start_time
                print(f"Operation complete with {last_operation_time} second\n")
                
                
        elif cmd == "2": #Add guest manually
            room = int(input("Enter Room ID (or 'None' for infinite): "))
            start_time = time.perf_counter()
            if hotel.is_empty(room):
                print("Occupied Guest into room :", room)
                hotel.exceptional_room.remove(room) if room in hotel.exceptional_room else None
                
                hotel.force_occupied.add(room)
                # EDIT: reserve this seat in its channel so later adds skip it
                ch, seat = hotel.decode(room)
                if ch >= 0:
                    hotel.reserved_seats.setdefault(ch, set()).add(seat)
                
                hotel.exceptional_room.discard(room)

                last_operation_time = time.perf_counter() - start_time
                print(f"Operation complete with {last_operation_time} second")
            else:
                print("Room is already occupied.")
                last_operation_time = time.perf_counter() - start_time
                print(f"Operation complete with {last_operation_time} second")
                continue
        
        elif cmd == "3": #delete guest by room
            room = int(input("Enter Room ID to delete : "))
            hotel.delete_by_room(room)
            
                
        elif cmd == "4": #find guest by room
            z = input("Enter Room ID (or 'None' for infinite): ")
            z = None if z.lower() == 'none' else int(z)
            start_time = time.perf_counter()
            if hotel.is_empty(z):
                print("Empty Room")
                last_operation_time = time.perf_counter() - start_time
                print(f"Operation complete with {last_operation_time} second")
                continue
            print("Occupied by guest from (channel, seat):", (hotel.decode(z)[0]+1, hotel.decode(z)[1]+1))
            last_operation_time = time.perf_counter() - start_time
            print(f"Operation complete with {last_operation_time} second")
            
        elif cmd == "5": #find room by guest
            ch, g = map(int, input("Enter (chanel, seat) : ").strip().split())
            start_time = time.perf_counter()
            # EDIT: map seat -> guest label by subtracting reserved seats ≤ seat (no sorted)
            ch0, s0 = ch - 1, g - 1
            rs = hotel.reserved_seats.get(ch0, set())
            if s0 in rs:
                # manually occupied; direct Cantor without hole-skip (this exact room)
                z = (ch0 + s0) * (ch0 + s0 + 1) // 2 + s0
                room = z
            else:
                label = s0 - sum(1 for r in rs if r <= s0)
                room = hotel.encode(ch0, label)
            if room is None or hotel.is_empty(room):
                print(f"Invalid Guest ID")
                last_operation_time = time.perf_counter() - start_time
                print(f"Operation complete with {last_operation_time} second")
                continue
            print(f" Guest from ch : {ch}, seat : {g} are in Room :", room)
            last_operation_time = time.perf_counter() - start_time
            print(f"Operation complete with {last_operation_time} second")
        
        elif cmd == "6": #display
            print(hotel.existing_chanel)
            dimension = input("Enter display dimension (rows cols) : ").strip().split()
            if len(dimension) == 2:
                try:
                    rows = int(dimension[0])
                    cols = int(dimension[1])
                    hotel.display((rows, cols))
                except:
                    print("Invalid dimension input. Displaying default 5x5.")
                    hotel.display()
            else:
                print("Invalid dimension input. Displaying default 5x5.")
                hotel.display()
                
        elif cmd == "7":
            print(hotel.existing_chanel)
            dimension = input("Enter display dimension (rows cols) : ").strip().split()
            if len(dimension) == 2:
                try:
                    rows = int(dimension[0])
                    cols = int(dimension[1])
                    hotel.displayOccupiedRoom((rows, cols))
                except:
                    print("Invalid dimension input. Displaying default 5x5.")
                    hotel.displayOccupiedRoom()
            else:
                print("Invalid dimension input. Displaying default 5x5.")
                hotel.displayOccupiedRoom()

        elif cmd == "8": #Show memory use
            start_time = time.perf_counter()
            hotel._memory_use()
            last_operation_time = time.perf_counter() - start_time
            print(f"Operation complete with {last_operation_time} second\n")

        elif cmd == "9": # Save state as a report (now fully automatic)
            root = tkinter.Tk()
            root.withdraw()  # Hide the main tkinter window
            root.attributes('-topmost', True)
            filepath = filedialog.asksaveasfilename(
                defaultextension=".txt",
                filetypes=[("Text Files", "*.txt"), ("All Files", ".*")]
            )
            if filepath:
                # The method now calculates the number of rooms by itself!
                hotel.save_report_to_file(filepath)

        else:
            print("Unknown command. Please enter 'encode', 'decode', or 'exit'.")

    except Exception as e:
        print("Error:", e)
        print("Please try again.")