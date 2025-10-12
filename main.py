import time
import os
from bisect import bisect_right
from typing import Dict, List, Optional, Tuple
from math import prod

class _Segment:
    __slots__ = ("start_id", "count", "old_offset", "hierarchy_data", "add_id", "original_start_id")

    def __init__(self, start_id: int, count: int, old_offset: int, 
                 hierarchy_data: List[int], add_id: int, original_start_id: int):
        self.start_id = start_id
        self.count = count
        self.old_offset = old_offset
        self.hierarchy_data = hierarchy_data
        self.add_id = add_id
        self.original_start_id = original_start_id

    @property
    def end_id(self) -> int:
        return self.start_id + self.count - 1

class HilbertHotelLazy:
    MIN_ROOM = 1

    def __init__(self):
        self.offset = 0
        self.next_id = 1
        self.channel_ranges: Dict[int, List[_Segment]] = {}
        self.next_add_id = 1
        self._idx_keys: List[int] = []
        self._idx_segs: List[_Segment] = []
        self.last_timings: Dict[str, float] = {}

    # ----------------------------
    # Timing helpers
    # ----------------------------
    def _tstart(self) -> float:
        return time.perf_counter()

    def _tend(self, name: str, t0: float) -> None:
        t1 = time.perf_counter()
        dt = t1 - t0
        self.last_timings[name] = dt
        print(f"⏱ {name}: {dt:.6f}s")

    # ----------------------------
    # Index helpers
    # ----------------------------
    def _index_insert(self, seg: _Segment) -> None:
        pos = bisect_right(self._idx_keys, seg.start_id)
        self._idx_keys.insert(pos, seg.start_id)
        self._idx_segs.insert(pos, seg)

    def _index_remove(self, seg: _Segment) -> None:
        lo = bisect_right(self._idx_keys, seg.start_id) - 1
        if lo < 0:
            for j, s in enumerate(self._idx_segs):
                if s is seg:
                    self._idx_keys.pop(j); self._idx_segs.pop(j); return
            return
        while lo >= 0 and self._idx_keys[lo] == seg.start_id: lo -= 1
        lo += 1; i = lo
        while i < len(self._idx_keys) and self._idx_keys[i] == seg.start_id:
            if self._idx_segs[i] is seg:
                self._idx_keys.pop(i); self._idx_segs.pop(i); return
            i += 1
        for j, s in enumerate(self._idx_segs):
            if s is seg:
                self._idx_keys.pop(j); self._idx_segs.pop(j); return

    def _index_find_segment_by_gid(self, gid: int) -> Optional[_Segment]:
        i = bisect_right(self._idx_keys, gid) - 1
        if i < 0: return None
        seg = self._idx_segs[i]
        return seg if seg.start_id <= gid <= seg.end_id else None

    # ----------------------------
    # Room helpers
    # ----------------------------
    def _room_interval(self, seg: _Segment) -> Tuple[int, int]:
        rmin = self.offset - (seg.old_offset + seg.count)
        rmax = self.offset - (seg.old_offset + 1)
        return rmin, rmax

    def _runs_by_room(self):
        items = []
        for seg in self._idx_segs:
            rmin, rmax = self._room_interval(seg)
            items.append((rmin, rmax, seg))
        if not items: return []
        items.sort(key=lambda x: x[0])
        runs = []; cur_segs = []
        cur_rmin, cur_rmax, cur_seg = items[0]
        cur_segs.append((cur_seg, cur_rmin, cur_rmax))
        for rmin, rmax, seg in items[1:]:
            if rmin == cur_rmax + 1:
                cur_segs.append((seg, rmin, rmax)); cur_rmax = rmax
            else:
                runs.append((cur_segs[0][1], cur_rmax, cur_segs))
                cur_segs = [(seg, rmin, rmax)]; cur_rmin, cur_rmax = rmin, rmax
        runs.append((cur_segs[0][1], cur_rmax, cur_segs))
        return runs

    # ----------------------------
    # Core operations
    # ----------------------------
    def add(self, hierarchy_str: str) -> bool:
        t0 = self._tstart()
        try:
            hierarchy_data = [int(x) for x in hierarchy_str.split('/')]
            if not hierarchy_data: raise ValueError
            count = prod(hierarchy_data)
            if count == 0:
                print("⚠️ Cannot add 0 guests.")
                return False
        except (ValueError, IndexError):
            print("❌ Invalid hierarchy format. Example: '10/10/10/10/10'")
            self._tend("add", t0)
            return False

        start_id = self.next_id
        self.next_id += count

        current_add_id = self.next_add_id
        self.next_add_id += 1

        runs = self._runs_by_room()

        new_seg = _Segment(
            start_id=start_id,
            count=count,
            old_offset=self.offset - (self.MIN_ROOM + count),
            hierarchy_data=hierarchy_data,
            add_id=current_add_id,
            original_start_id=start_id
        )

        self.channel_ranges[current_add_id] = [new_seg]
        self._index_insert(new_seg)

        if runs:
            leading_gap = max(0, runs[0][0] - self.MIN_ROOM)
            residual = max(0, count - leading_gap)
            for i, (run_rmin, run_rmax, segtriples) in enumerate(runs):
                if residual <= 0: break
                for seg, _, _ in segtriples: seg.old_offset -= residual
                if i + 1 < len(runs):
                    next_rmin = runs[i + 1][0]
                    hole_after = max(0, next_rmin - (run_rmax + 1))
                    residual = max(0, residual - hole_after)
                else:
                    residual = 0

        print(f"✅ Added {count} guests from hierarchy '{hierarchy_str}' (Add ID: {current_add_id})")
        self._tend("add", t0)
        return True
    
    def add_manual(self, room_number: int) -> bool:
        """
        Insert exactly one guest into the specified room *without moving anyone else*.
        Succeeds only if the room is currently empty.
        """
        t0 = self._tstart()

        # Validate room and ensure it's empty
        if room_number < self.MIN_ROOM:
            print(f"❌ Room must be >= {self.MIN_ROOM}.")
            self._tend("add_manual", t0)
            return False

        if self.search_by_room(room_number) is not None:
            print(f"❌ Operation failed. Room {room_number} is already occupied.")
            self._tend("add_manual", t0)
            return False

        # Create a new 1-guest segment that maps precisely to room_number
        start_id = self.next_id
        self.next_id += 1

        current_add_id = self.next_add_id
        self.next_add_id += 1

        # For a single guest (idx=1): room = -(old_offset + 1) + offset
        # => old_offset = offset - room - 1
        new_old_offset = self.offset - room_number - 1

        new_seg = _Segment(
            start_id=start_id,
            count=1,
            old_offset=new_old_offset,
            hierarchy_data=[1],
            add_id=current_add_id,
            original_start_id=start_id
        )

        self.channel_ranges[current_add_id] = [new_seg]
        self._index_insert(new_seg)

        print(f"✅ Manually added guest G{start_id} to empty Room {room_number}")
        self._tend("add_manual", t0)
        return True


    def search_by_hierarchy(self, add_id: int, address_str: str) -> Optional[Tuple[str, int]]:
        t0 = self._tstart()
        segments = self.channel_ranges.get(add_id)
        if not segments:
            self._tend("search_by_hierarchy", t0)
            return None

        master_seg = segments[0]
        original_start_id = master_seg.original_start_id
        hierarchy_data = master_seg.hierarchy_data

        try:
            address = [int(x) - 1 for x in address_str.split('/')]
            if len(address) != len(hierarchy_data):
                self._tend("search_by_hierarchy", t0)
                return None
        except (ValueError, IndexError):
            self._tend("search_by_hierarchy", t0)
            return None

        linear_idx = 0
        for i in range(len(address)):
            if not (0 <= address[i] < hierarchy_data[i]):
                self._tend("search_by_hierarchy", t0)
                return None
            unit_size = prod(hierarchy_data[:i]) if i > 0 else 1
            linear_idx += address[i] * unit_size

        target_gid = original_start_id + linear_idx
        actual_seg = self._index_find_segment_by_gid(target_gid)
        if not actual_seg:
            self._tend("search_by_hierarchy", t0)
            return None

        local_idx_1_based = target_gid - actual_seg.start_id + 1
        room = (-(actual_seg.old_offset + local_idx_1_based)) + self.offset
        self._tend("search_by_hierarchy", t0)
        return f"G{target_gid}", room

    def delete_guest(self, identifier: str) -> bool:
        t0 = self._tstart()
        gid: Optional[int] = None
        if identifier.startswith(("G", "g")):
            try:
                gid = int(identifier[1:])
            except ValueError:
                print("❌ Invalid guest id.")
                self._tend("delete_guest", t0)
                return False
        else:
            try:
                room = int(identifier)
            except ValueError:
                print("❌ Invalid input for delete.")
                self._tend("delete_guest", t0)
                return False
            gid_str = self.search_by_room(room)
            if not gid_str:
                print("❌ No guest found in that room.")
                self._tend("delete_guest", t0)
                return False
            gid = int(gid_str[1:])

        seg = self._index_find_segment_by_gid(gid)
        if not seg:
            print("❌ Guest not found.")
            self._tend("delete_guest", t0)
            return False

        add_id = seg.add_id
        seg_list = self.channel_ranges.get(add_id)
        if seg_list is None:
            print("❌ Guest not found in any add group.")
            self._tend("delete_guest", t0)
            return False

        try:
            i = seg_list.index(seg)
        except ValueError:
            print("❌ Guest not found.")
            self._tend("delete_guest", t0)
            return False

        left_len  = gid - seg.start_id
        right_len = seg.end_id - gid

        if left_len == 0 and right_len == 0:
            self._index_remove(seg); seg_list.pop(i)
        elif left_len == 0:
            self._index_remove(seg)
            seg.start_id += 1; seg.count -= 1; seg.old_offset += 1
            self._index_insert(seg)
        elif right_len == 0:
            seg.count -= 1
        else:
            right_start_id = gid + 1
            right_old_off  = seg.old_offset + (left_len + 1)

            self._index_remove(seg)
            seg.count = left_len
            self._index_insert(seg)

            right_seg = _Segment(
                start_id=right_start_id,
                count=right_len,
                old_offset=right_old_off,
                hierarchy_data=seg.hierarchy_data,
                add_id=seg.add_id,
                original_start_id=seg.original_start_id
            )
            seg_list.insert(i + 1, right_seg)
            self._index_insert(right_seg)

        if seg_list: seg_list[:] = [s for s in seg_list if s.count > 0]
        if not seg_list:
            del self.channel_ranges[add_id]

        print(f"✅ Deleted guest G{gid}")
        self._tend("delete_guest", t0)
        return True

    # -----------------------------------
    # Updated #7: snapshot with limit and
    # print-once block; matches PDF's
    # “program-held data”: (channel,index) + room
    # -----------------------------------
    def snapshot(self, limit: Optional[int] = None, page_size: int = 100) -> None:
        """
        Print a room-sorted snapshot as a single *block*, but chunked to avoid
        terminal/UI truncation. Uses os.linesep instead of literal '\n'.
        - limit: max rows to print (None => unlimited)
        - page_size: how many rows per chunked print (avoid huge single-print)
        """
        t0 = self._tstart()
        rows = []
        for add_id, segments in self.channel_ranges.items():
            for seg in segments:
                for idx in range(1, seg.count + 1):
                    gid = seg.start_id + idx - 1
                    room = (-(seg.old_offset + idx)) + self.offset
                    order_index = (gid - seg.original_start_id) + 1
                    rows.append((room, gid, add_id, seg.hierarchy_data))
        rows.sort(key=lambda r: r[0])

        header = [
            "=== Snapshot (room-sorted; program-held data) ===",
            "Format: Channel <add_id> | Hierachy <hierarchy_data> | Room <room> | Guest <gid>",
        ]
        print(*header, sep=os.linesep)

        # Build body lines (but don't print one mega-string)
        body_lines = []
        count = 0
        for (room, gid, add_id, hierarchy_data) in rows:
            if limit is not None and count >= limit:
                break
            body_lines.append(f"Channel {add_id} | Hierarchy {hierarchy_data} | Room {room} | Guest G{gid}")
            count += 1

        # Chunked printing to avoid output truncation
        for i in range(0, len(body_lines), page_size):
            chunk = body_lines[i:i + page_size]
            print(*chunk, sep=os.linesep)

        self._tend("snapshot", t0)


    # -----------------------------------
    # #8: save_to_file — write (channel, index, room)
    # -----------------------------------
    def save_to_file(self, filename: str) -> None:
        t0 = self._tstart()
        with open(filename, "w", encoding="utf-8") as f:
            # header (optional; keep simple CSV)
            f.write("add_id,index,room\n")
            rows = []
            for add_id, segments in self.channel_ranges.items():
                for seg in segments:
                    for idx in range(1, seg.count + 1):
                        gid = seg.start_id + idx - 1
                        room = (-(seg.old_offset + idx)) + self.offset
                        order_index = (gid - seg.original_start_id) + 1
                        rows.append((room, add_id, order_index))
            rows.sort(key=lambda r: r[0])  # sort by room
            for room, add_id, order_index in rows:
                f.write(f"{add_id},{order_index},{room}\n")
        print(f"💾 Data saved to file {filename}")
        self._tend("save_to_file", t0)

    # -----------------------------------
    # #9: memory_used — returns and times
    # -----------------------------------
    def memory_used(self) -> int:
        t0 = self._tstart()
        size = 0
        size += self.channel_ranges.__sizeof__()
        size += self._idx_keys.__sizeof__()
        size += self._idx_segs.__sizeof__()
        for v in self.channel_ranges.values():
            size += v.__sizeof__()
        self._tend("memory_used", t0)
        return size

    # -----------------------------------
    # #10: timings
    # -----------------------------------
    def show_last_timings(self) -> None:
        t0 = self._tstart()
        if not self.last_timings:
            print("(no timings recorded yet)")
            self._tend("show_last_timings", t0)
            return
        for fn, t in self.last_timings.items():
            print(f"{fn}: {t:.6f} seconds")
        self._tend("show_last_timings", t0)

    # -----------------------------------
    # Other utilities (now also timed)
    # -----------------------------------
    def search_by_guest(self, gid: int) -> Optional[int]:
        t0 = self._tstart()
        seg = self._index_find_segment_by_gid(gid)
        if not seg:
            self._tend("search_by_guest", t0)
            return None
        idx = gid - seg.start_id + 1
        room = (-(seg.old_offset + idx)) + self.offset
        self._tend("search_by_guest", t0)
        return room

    def search_by_room(self, room: int) -> Optional[str]:
        t0 = self._tstart()
        want = self.offset - room
        for seg in self._idx_segs:
            idx = want - seg.old_offset
            if 1 <= idx <= seg.count:
                gid = seg.start_id + idx - 1
                self._tend("search_by_room", t0)
                return f"G{gid}"
        self._tend("search_by_room", t0)
        return None

    def get_guest_address(self, gid: int) -> Optional[Tuple[int, str]]:
        t0 = self._tstart()
        seg = self._index_find_segment_by_gid(gid)
        if not seg:
            self._tend("get_guest_address", t0)
            return None

        add_id = seg.add_id
        hierarchy_capacities = seg.hierarchy_data

        relative_id_0 = gid - seg.original_start_id

        positions_0_based = []
        temp_id = relative_id_0

        if len(hierarchy_capacities) == 1:
            positions_0_based.append(temp_id)
        else:
            for capacity in hierarchy_capacities[:-1]:
                position_at_level = temp_id % capacity
                positions_0_based.append(position_at_level)
                temp_id = temp_id // capacity
            positions_0_based.append(temp_id)

        positions_1_based = [p + 1 for p in positions_0_based]
        address_str = "/".join(map(str, positions_1_based))

        self._tend("get_guest_address", t0)
        return (add_id, address_str)


# ------------------------------
# main loop (English interface)
# ------------------------------
if __name__ == "__main__":
    hotel = HilbertHotelLazy()
    while True:
        print("\n=== Hilbert Hotel ===")
        print("Enter Number for Available commands:")
        print("1.  add <guest/bus/plane/ship/port...>")
        print("2.  add_manual <room_number>")
        print("3.  delete <guest_id | room_number>")
        print("4.  find_guest <guest_id_number>")
        print("5.  find_room <room_number>")
        print("6.  find_hier <add_id> <g_idx/b_idx/p_idx...>")
        print("7.  get_address <guest_id>")
        print("8.  snapshot")
        print("9.  save <filename>")
        print("10.  mem")
        print("11.  timings")
        print("12.  exit")

        try:
            cmd = input("> ").strip().split()
        except (EOFError, KeyboardInterrupt): break
        if not cmd: continue
        
        command = cmd[0]
        if command == "12": break
        elif command == "1" and len(cmd) == 2:
            hotel.add(cmd[1]) # e.g., "1 10/10/10/10/10"
        elif command == "2" and len(cmd) == 2:
            try:
                room_num = int(cmd[1])
                hotel.add_manual(room_num)
            except ValueError:
                print("❌ Room number must be an integer.")
        elif command == "3" and len(cmd) == 2:
            hotel.delete_guest(cmd[1])
        elif command == "4" and len(cmd) == 2:
             try:
                gid = int(cmd[1])
                room = hotel.search_by_guest(gid)
                print(f"G{gid} -> Room {room}" if room is not None else "Guest not found")
             except ValueError: print("❌ Guest ID must be an integer.")
        elif command == "5" and len(cmd) == 2:
            try:
                gid = hotel.search_by_room(int(cmd[1]))
                print(f"Room {cmd[1]} -> {gid}" if gid else "No guest in this room")
            except ValueError: print("❌ Room number must be an integer.")
        elif command == "6" and len(cmd) == 3:
            try:
                add_id, address_str = int(cmd[1]), cmd[2]
                result = hotel.search_by_hierarchy(add_id, address_str)
                print(f"Hierarchy search -> {result}" if result else "Not found")
            except ValueError: print("❌ add_id must be an integer.")
        elif command == "7" and len(cmd) == 2:
            try:
                gid = int(cmd[1])
                result = hotel.get_guest_address(gid)
                if result:
                    add_id, address = result
                    print(f"✅ Guest G{gid} -> Add ID: {add_id}, Address: {address}")
                else:
                    print(f"❌ Guest G{gid} not found.")
            except ValueError:
                print("❌ Guest ID must be an integer.")
        elif cmd[0] == "8":
            hotel.snapshot()
        elif cmd[0] == "9" and len(cmd) == 2:
            hotel.save_to_file(cmd[1])
        elif cmd[0] == "10":
            print("Memory used:", hotel.memory_used(), "bytes")
        elif cmd[0] == "11":
            hotel.show_last_timings()
        else:
            print("Invalid command or wrong number of arguments.")

        # print(hotel.channel_ranges) # For debugging
    print("Thank you!")