import time
from bisect import bisect_right
from typing import Dict, List, Optional, Tuple
from math import prod # <<< import เพิ่ม

class _Segment:
    # __slots__ = ("start_id", "count", "old_offset", "hierarchy_data", "add_id") # <<< ของเดิม
    __slots__ = ("start_id", "count", "old_offset", "hierarchy_data", "add_id", "original_start_id") # <<< แก้ไข

    def __init__(self, start_id: int, count: int, old_offset: int, 
                 hierarchy_data: List[int], add_id: int, original_start_id: int): # <<< แก้ไข
        self.start_id = start_id
        self.count = count
        self.old_offset = old_offset
        self.hierarchy_data = hierarchy_data
        self.add_id = add_id
        self.original_start_id = original_start_id # <<< เพิ่มบรรทัดนี้

    @property
    def end_id(self) -> int:
        return self.start_id + self.count - 1

class HilbertHotelLazy:
    MIN_ROOM = 1

    def __init__(self):
        self.offset = 0
        self.next_id = 1
        # self.channel_ranges: Dict[str, List[_Segment]] = {} # <<< ของเดิม
        self.channel_ranges: Dict[int, List[_Segment]] = {} # <<< แก้ไข: Key เป็น int (add_id)
        self.next_add_id = 1 # <<< เพิ่ม: ตัวนับสำหรับ ID ของการ add แต่ละครั้ง
        self._idx_keys: List[int] = []
        self._idx_segs: List[_Segment] = []
        self.last_timings: Dict[str, float] = {}

    # ... (ส่วน _index_ และ _room_ helpers ไม่ต้องแก้ไข) ...
    def _index_insert(self, seg: _Segment) -> None:
        pos = bisect_right(self._idx_keys, seg.start_id)
        self._idx_keys.insert(pos, seg.start_id)
        self._idx_segs.insert(pos, seg)

    def _index_remove(self, seg: _Segment) -> None:
        # Implementation remains the same
        lo = bisect_right(self._idx_keys, seg.start_id) - 1
        if lo < 0:
            for j, s in enumerate(self._idx_segs):
                if s is seg: self._idx_keys.pop(j); self._idx_segs.pop(j); return
            return
        while lo >= 0 and self._idx_keys[lo] == seg.start_id: lo -= 1
        lo += 1; i = lo
        while i < len(self._idx_keys) and self._idx_keys[i] == seg.start_id:
            if self._idx_segs[i] is seg: self._idx_keys.pop(i); self._idx_segs.pop(i); return
            i += 1
        for j, s in enumerate(self._idx_segs):
            if s is seg: self._idx_keys.pop(j); self._idx_segs.pop(j); return

    def _index_find_segment_by_gid(self, gid: int) -> Optional[_Segment]:
        i = bisect_right(self._idx_keys, gid) - 1
        if i < 0: return None
        seg = self._idx_segs[i]
        return seg if seg.start_id <= gid <= seg.end_id else None
    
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
            if rmin == cur_rmax + 1: cur_segs.append((seg, rmin, rmax)); cur_rmax = rmax
            else:
                runs.append((cur_segs[0][1], cur_rmax, cur_segs))
                cur_segs = [(seg, rmin, rmax)]; cur_rmin, cur_rmax = rmin, rmax
        runs.append((cur_segs[0][1], cur_rmax, cur_segs))
        return runs

    # ----------------------------
    # Core operations
    # ----------------------------
    def add(self, hierarchy_str: str) -> bool: # <<< แก้ไข: รับ input รูปแบบใหม่
        t0 = time.perf_counter()
        try:
            # Parse "10/10/10/10/10" into [10, 10, 10, 10, 10]
            hierarchy_data = [int(x) for x in hierarchy_str.split('/')]
            if not hierarchy_data: raise ValueError
            # Calculate total guests
            count = prod(hierarchy_data)
        except (ValueError, IndexError):
            print("❌ Invalid hierarchy format. Example: '10/10/10/10/10'")
            return False

        start_id = self.next_id
        self.next_id += count
        
        current_add_id = self.next_add_id # <<< รับ ID สำหรับการ add ครั้งนี้
        self.next_add_id += 1

        runs = self._runs_by_room()

        # ภายในฟังก์ชัน add(self, hierarchy_str: str)

        new_seg = _Segment(
            start_id=start_id,
            count=count,
            old_offset=self.offset - (self.MIN_ROOM + count),
            hierarchy_data=hierarchy_data,
            add_id=current_add_id,
            original_start_id=start_id # <<< แก้ไข: เพิ่ม parameter นี้
        )
        
        # self.channel_ranges.setdefault(channel, []).append(new_seg) # <<< ของเดิม
        self.channel_ranges[current_add_id] = [new_seg] # <<< แก้ไข: เก็บโดยใช้ add_id เป็น key
        self._index_insert(new_seg)

        if runs:
            # ... (ส่วนเลื่อนห้องเหมือนเดิม) ...
            leading_gap = max(0, runs[0][0] - self.MIN_ROOM)
            residual = max(0, count - leading_gap)
            for i, (run_rmin, run_rmax, segtriples) in enumerate(runs):
                if residual <= 0: break
                for seg, _, _ in segtriples: seg.old_offset -= residual
                if i + 1 < len(runs):
                    next_rmin = runs[i + 1][0]
                    hole_after = max(0, next_rmin - (run_rmax + 1))
                    residual = max(0, residual - hole_after)
                else: residual = 0

        t1 = time.perf_counter()
        self.last_timings["add"] = t1 - t0
        print(f"✅ Added {count} guests from hierarchy '{hierarchy_str}' (Add ID: {current_add_id}) in {t1 - t0:.6f}s")
        return True

    # วางฟังก์ชันนี้ในคลาส HilbertHotelLazy ทับของเดิม
    # วางฟังก์ชันนี้ในคลาส HilbertHotelLazy ทับของเดิม
    def add_manual(self, room_number: int) -> bool:
        """
        เพิ่มแขกใหม่ 1 คนเข้าไปในห้องที่ระบุ **เฉพาะในกรณีที่ห้องนั้นว่างเท่านั้น**
        """
        t0 = time.perf_counter()

        # --- ขั้นตอนที่ 1: ตรวจสอบว่าห้องว่างหรือไม่ (ส่วนที่เพิ่มเข้ามา) ---
        if self.search_by_room(room_number) is not None:
            print(f"❌ Operation failed. Room {room_number} is already occupied.")
            return False

        # --- ขั้นตอนที่ 2: เลื่อนแขกที่อยู่ห้องหมายเลขสูงกว่าออกไป ---
        # ไม่ต้องมีการ "แบ่ง" Segment อีกต่อไป เพราะเรารู้ว่าห้องเป้าหมายว่าง
        # ตรรกะส่วนนี้จึงเรียบง่ายลงมาก
        for seg in list(self._idx_segs):
            rmin, _ = self._room_interval(seg)
            # เลื่อนเฉพาะ Segment ที่เริ่มต้นหลังห้องเป้าหมายเท่านั้น
            if rmin > room_number:
                seg.old_offset -= 1

        # --- ขั้นตอนที่ 3: สร้างและเพิ่มแขกใหม่เข้าไปในที่ว่าง ---
        # ส่วนนี้เหมือนเดิม
        start_id = self.next_id
        self.next_id += 1
        current_add_id = self.next_add_id
        self.next_add_id += 1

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

        t1 = time.perf_counter()
        self.last_timings["add_manual"] = t1 - t0
        print(f"✅ Manually added guest G{start_id} to empty Room {room_number} in {t1 - t0:.6f}s")
        return True

    def search_by_hierarchy(self, add_id: int, address_str: str) -> Optional[Tuple[str, int]]:
        """
        Searches for a guest using their add_id and hierarchical address (1-based).
        Example: add_id=1, address_str="10/10/1/1/1" (person 10, bus 10, etc.)
        """
        # 1. Get the segment group for this add_id.
        segments = self.channel_ranges.get(add_id)
        if not segments:
            return None

        # 2. Get original data from the first segment.
        master_seg = segments[0]
        original_start_id = master_seg.original_start_id
        hierarchy_data = master_seg.hierarchy_data

        # 3. Parse the user's address string into 0-based indices.
        try:
            address = [int(x) - 1 for x in address_str.split('/')]
            if len(address) != len(hierarchy_data):
                return None
        except (ValueError, IndexError):
            return None

        # 4. <<< Correctly calculate the linear index (the main fix)
        linear_idx = 0
        for i in range(len(address)):
            # Check if the requested index is valid for its level.
            if not (0 <= address[i] < hierarchy_data[i]):
                # This is why "10/10/1/1/1" failed before. The 1-based index 1 is valid.
                # The 0-based index 0 is valid for a capacity of 1.
                return None
            
            # The "weight" of this level is the product of all *lower* level capacities.
            unit_size = prod(hierarchy_data[:i]) if i > 0 else 1
            linear_idx += address[i] * unit_size

        # 5. Calculate the target guest ID.
        target_gid = original_start_id + linear_idx

        # 6. Find which segment this guest *currently* lives in.
        actual_seg = self._index_find_segment_by_gid(target_gid)
        if not actual_seg:
            return None  # Guest was deleted.

        # 7. Calculate the room number using the current segment's data.
        local_idx_1_based = target_gid - actual_seg.start_id + 1
        room = (-(actual_seg.old_offset + local_idx_1_based)) + self.offset
        
        return f"G{target_gid}", room

    def delete_guest(self, identifier: str) -> bool:
        t0 = time.perf_counter()
        # ... (ส่วนการหา gid เหมือนเดิม) ...
        gid: Optional[int] = None
        if identifier.startswith(("G", "g")):
            try: gid = int(identifier[1:])
            except ValueError: print("❌ Invalid guest id."); return False
        else:
            try: room = int(identifier)
            except ValueError: print("❌ Invalid input for delete."); return False
            gid_str = self.search_by_room(room)
            if not gid_str: print("❌ No guest found in that room."); return False
            gid = int(gid_str[1:])
        
        seg = self._index_find_segment_by_gid(gid)
        if not seg: print("❌ Guest not found."); return False

        # ch = seg.channel # <<< ของเดิม
        # ch_list = self.channel_ranges.get(ch) # <<< ของเดิม
        add_id = seg.add_id # <<< แก้ไข: ใช้ add_id
        seg_list = self.channel_ranges.get(add_id) # <<< แก้ไข

        if seg_list is None:
            print("❌ Guest not found in any add group."); return False

        try:
            i = seg_list.index(seg)
        except ValueError: print("❌ Guest not found."); return False
        
        # ... (ส่วน logic การแบ่ง segment เหมือนเดิม แต่ต้องส่งต่อ hierarchy_data และ add_id) ...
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

            # <<< แก้ไขส่วนนี้ทั้งหมดโดยการเพิ่ม keyword >>>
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
            # del self.channel_ranges[ch] # <<< ของเดิม
            del self.channel_ranges[add_id] # <<< แก้ไข

        t1 = time.perf_counter()
        self.last_timings["delete_guest"] = t1 - t0
        print(f"✅ Deleted guest G{gid} in {t1 - t0:.6f} seconds")
        return True

    def snapshot(self, limit: int = 100) -> None:
        print("=== Snapshot (room-sorted; lazy segments) ===")
        rows = []
        for add_id, segments in self.channel_ranges.items():
            for seg in segments:
                for idx in range(1, seg.count + 1):
                    gid = seg.start_id + idx - 1
                    room = (-(seg.old_offset + idx)) + self.offset
                    rows.append((room, gid, add_id, seg))
        rows.sort(key=lambda r: r[0])
        for k, (room, gid, add_id, seg) in enumerate(rows):
            if k >= limit: break
            print(f"Room {room} -> G{gid} (add_id={add_id}, data={seg.hierarchy_data})")
    
    # ... (search_by_guest, search_by_room, save_to_file, memory_used, etc. ไม่ต้องแก้ หรือแก้เล็กน้อย) ...
    def search_by_guest(self, gid: int) -> Optional[int]:
        seg = self._index_find_segment_by_gid(gid)
        if not seg: return None
        idx = gid - seg.start_id + 1
        return (-(seg.old_offset + idx)) + self.offset

    def search_by_room(self, room: int) -> Optional[str]:
        want = self.offset - room
        for seg in self._idx_segs:
            idx = want - seg.old_offset
            if 1 <= idx <= seg.count:
                gid = seg.start_id + idx - 1
                return f"G{gid}"
        return None
    
    def save_to_file(self, filename: str) -> None:
        with open(filename, "w", encoding="utf-8") as f:
            rows = []
            for ch, segments in self.channel_ranges.items():
                for seg in segments:
                    for idx in range(1, seg.count + 1):
                        gid = seg.start_id + idx - 1
                        room = (-(seg.old_offset + idx)) + self.offset
                        rows.append((room, ch, gid))
            rows.sort(key=lambda r: r[0])
            for room, ch, gid in rows:
                f.write(f"{ch},G{gid},{room}\n")
        print(f"💾 Data saved to file {filename}")

    def memory_used(self) -> int:
        """Rough memory estimate (container objects only)."""
        size = 0
        size += self.channel_ranges.__sizeof__()
        size += self._idx_keys.__sizeof__()
        size += self._idx_segs.__sizeof__()
        for v in self.channel_ranges.values():
            size += v.__sizeof__()
        return size

    def show_last_timings(self) -> None:
        for fn, t in self.last_timings.items():
            print(f"{fn}: {t:.6f} seconds")
    
    def get_guest_address(self, gid: int) -> Optional[Tuple[int, str]]:
        """
        ค้นหา add_id และที่อยู่ตามลำดับชั้น (1-based) จาก guest_id
        คืนค่าเป็น Tuple (add_id, "Pคน/Pรถบัส/...") หรือ None หากไม่พบ
        """
        seg = self._index_find_segment_by_gid(gid)
        if not seg:
            return None

        add_id = seg.add_id
        hierarchy_capacities = seg.hierarchy_data
        
        # <<< แก้ไขบรรทัดนี้เพียงบรรทัดเดียว >>>
        # relative_id_0 = gid - seg.start_id           # <<< ของเดิม
        relative_id_0 = gid - seg.original_start_id  # <<< แก้ไข: ใช้ original_start_id
        
        # --- ส่วนที่เหลือของฟังก์ชันเหมือนเดิมทุกประการ ---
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
            print("Memory used:", hotel.memory_used())
        elif cmd[0] == "11":
            hotel.show_last_timings()
        else:
            print("Invalid command or wrong number of arguments.")

        # print(hotel.channel_ranges) # For debugging
    print("Thank you!")