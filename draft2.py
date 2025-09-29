import time
from typing import Dict, Tuple, Optional

class HilbertHotelLazy:
    def __init__(self):
        self.offset = 0
        self.next_id = 1
        self.channel_ranges: Dict[int, Tuple[int, int, int]] = {}  
        self.last_timings: Dict[str, float] = {}

    def add_by_channel(self, channel: int, count: int) -> None:
        start = time.perf_counter()
        start_id = self.next_id
        self.next_id += count
        old_offset = self.offset
        self.offset += count
        self.channel_ranges[channel] = (start_id, count, old_offset)
        end = time.perf_counter()
        self.last_timings["add_by_channel"] = end - start
        print(f"Added {count} guests from channel {channel} in {end - start:.6f} seconds")

    def search_by_channel(self, channel: int, idx: int) -> Optional[Tuple[str, int]]:
        if channel not in self.channel_ranges:
            return None
        start_id, count, old_offset = self.channel_ranges[channel]
        if not (1 <= idx <= count):
            return None
        gid = start_id + idx - 1
        room = (-(old_offset + idx)) + self.offset
        return f"G{gid}", room

    def search_by_guest(self, gid: int) -> Optional[int]:
        for start_id, count, old_offset in self.channel_ranges.values():
            if start_id <= gid < start_id + count:
                idx = gid - start_id + 1
                return (-(old_offset + idx)) + self.offset
        return None

    def search_by_room(self, room: int) -> Optional[str]:
        for start_id, count, old_offset in self.channel_ranges.values():
            for idx in range(1, count + 1):
                gid = start_id + idx - 1
                calc_room = (-(old_offset + idx)) + self.offset
                if calc_room == room:
                    return f"G{gid}"
        return None

    def snapshot(self, limit: int = 10) -> None:
        print("=== Snapshot (lazy) ===")
        shown = 0
        for ch, (start_id, count, old_offset) in self.channel_ranges.items():
            for idx in range(1, count + 1):
                gid = start_id + idx - 1
                room = (-(old_offset + idx)) + self.offset
                print(f"G{gid} (ch={ch}, idx={idx}) -> Room {room}")
                shown += 1
                if shown >= limit:
                    return

    def save_to_file(self, filename: str) -> None:
        with open(filename, "w", encoding="utf-8") as f:
            for ch, (start_id, count, old_offset) in self.channel_ranges.items():
                for idx in range(1, count + 1):
                    gid = start_id + idx - 1
                    room = (-(old_offset + idx)) + self.offset
                    f.write(f"G{gid},{room}\n")
        print(f"💾 Data saved to file {filename}")

    def memory_used(self) -> int:
        return self.channel_ranges.__sizeof__()

    def show_last_timings(self) -> None:
        for fn, t in self.last_timings.items():
            print(f"{fn}: {t:.6f} seconds")


# ------------------------------
# main loop (English interface)
# ------------------------------
if __name__ == "__main__":
    hotel = HilbertHotelLazy()

    while True:
        print()
        print("=== Hilbert Hotel (Lazy O(1)) ===")
        print("Enter Number for Available commands:")
        print("1.  add_channel <channel> <count>")
        print("2.  find_guest <guest_id_number>")
        print("3.  find_room <room_number>")
        print("4.  find_channel <channel> <index>")
        print("5.  snapshot")
        print("6.  save <filename>")
        print("7.  mem")
        print("8.  timings")
        print("9.  exit\n")
        
        try:
            cmd = input("> ").strip().split()
        except (EOFError, KeyboardInterrupt):
            break
        if not cmd:
            continue
        if cmd[0] == "9":
            break
        elif cmd[0] == "1" and len(cmd) == 3:
            ch, count = int(cmd[1]), int(cmd[2])
            hotel.add_by_channel(ch, count)
        elif cmd[0] == "2" and len(cmd) == 2:
            gid = int(cmd[1])
            room = hotel.search_by_guest(gid)
            print(f"G{gid} -> Room {room}" if room is not None else "Guest not found")
        elif cmd[0] == "3" and len(cmd) == 2:
            gid = hotel.search_by_room(int(cmd[1]))
            print(f"Room {cmd[1]} -> {gid}" if gid else "No guest in this room")
        elif cmd[0] == "4" and len(cmd) == 3:
            ch, idx = int(cmd[1]), int(cmd[2])
            result = hotel.search_by_channel(ch, idx)
            print(f"Channel {ch}, idx {idx} -> {result}" if result else "No guest in this channel/index")
        elif cmd[0] == "5":
            hotel.snapshot()
        elif cmd[0] == "6" and len(cmd) == 2:
            hotel.save_to_file(cmd[1])
        elif cmd[0] == "7":
            print("Memory used:", hotel.memory_used())
        elif cmd[0] == "8":
            hotel.show_last_timings()
        else:
            print("Invalid command")
    print("Thank")