import time  # stdlib time utilities; used for high‑precision timing via perf_counter
import os    # for OS‑specific line separators (os.linesep) and file IO
from bisect import bisect_right  # binary search to keep parallel indexes sorted
from typing import Dict, List, Optional, Tuple  # type hints for readability and tooling
from math import prod  # multiply an iterable of ints (capacity product for hierarchy)


class _Segment:
    __slots__ = ("start_id", "count", "old_offset", "hierarchy_data", "add_id", "original_start_id")
    # __slots__ saves memory by fixing attribute set; avoids per‑instance __dict__

    def __init__(self, start_id: int, count: int, old_offset: int, 
                 hierarchy_data: List[int], add_id: int, original_start_id: int):
        self.start_id = start_id          # first guest id in this contiguous segment
        self.count = count                # how many guests are in this segment
        self.old_offset = old_offset      # room mapping base: room = offset - (old_offset + idx)
        self.hierarchy_data = hierarchy_data  # capacities vector for the add batch
        self.add_id = add_id              # identifier of the add batch this seg belongs to
        self.original_start_id = original_start_id  # first gid of the original batch

    @property
    def end_id(self) -> int:
        return self.start_id + self.count - 1  # last gid covered by this segment


class HilbertHotelLazy:
    MIN_ROOM = 1  # the lowest valid room number

    def __init__(self):
        self.offset = 0                   # global offset for room mapping
        self.next_id = 1                  # next fresh guest id to assign
        self.channel_ranges: Dict[int, List[_Segment]] = {}  # add_id -> list of segments
        self.next_add_id = 1              # next Add ID to allocate
        self._idx_keys: List[int] = []    # parallel index: sorted list of seg.start_id values
        self._idx_segs: List[_Segment] = []  # segments aligned with _idx_keys
        self.last_timings: Dict[str, float] = {}  # name -> last measured seconds

    def _tstart(self) -> float:
        return time.perf_counter()        # fast monotonic timer start

    def _tend(self, name: str, t0: float) -> None:
        t1 = time.perf_counter()          # end timestamp
        dt = t1 - t0                      # duration
        self.last_timings[name] = dt      # record by function name
        print(f"⏱ {name}: {dt:.6f}s")   # print timing in a consistent format

    def _index_insert(self, seg: _Segment) -> None:
        pos = bisect_right(self._idx_keys, seg.start_id)  # find insertion point keeping keys sorted
        self._idx_keys.insert(pos, seg.start_id)          # insert key at matched position
        self._idx_segs.insert(pos, seg)                   # insert segment in parallel list

    def _index_remove(self, seg: _Segment) -> None:
        # Remove a specific segment from the parallel index, even if duplicate start_ids exist.
        lo = bisect_right(self._idx_keys, seg.start_id) - 1  # last index whose key <= seg.start_id
        if lo < 0:  # not found by key; fallback to identity scan
            for j, s in enumerate(self._idx_segs):
                if s is seg:
                    self._idx_keys.pop(j); self._idx_segs.pop(j); return
            return
        while lo >= 0 and self._idx_keys[lo] == seg.start_id: lo -= 1  # back up before equal run
        lo += 1; i = lo
        while i < len(self._idx_keys) and self._idx_keys[i] == seg.start_id:
            if self._idx_segs[i] is seg:  # exact object identity
                self._idx_keys.pop(i); self._idx_segs.pop(i); return
            i += 1
        # If we still didn't find it (e.g., key drifted), do a last‑chance scan
        for j, s in enumerate(self._idx_segs):
            if s is seg:
                self._idx_keys.pop(j); self._idx_segs.pop(j); return

    def _index_find_segment_by_gid(self, gid: int) -> Optional[_Segment]:
        # Locate the segment whose [start_id, end_id] covers gid, using the start_id index.
        i = bisect_right(self._idx_keys, gid) - 1  # candidate segment whose start_id <= gid
        if i < 0: return None
        seg = self._idx_segs[i]
        return seg if seg.start_id <= gid <= seg.end_id else None

    def _room_interval(self, seg: _Segment) -> Tuple[int, int]:
        # For this segment, compute the contiguous room range [rmin, rmax] it occupies.
        rmin = self.offset - (seg.old_offset + seg.count)  # room at idx = count
        rmax = self.offset - (seg.old_offset + 1)          # room at idx = 1
        return rmin, rmax

    def _runs_by_room(self):
        # Build a list of all segments with their room intervals and coalesce into contiguous runs.
        items = []
        for seg in self._idx_segs:  # iterate in start_id order (not necessarily room order)
            rmin, rmax = self._room_interval(seg)
            items.append((rmin, rmax, seg))
        if not items: return []
        items.sort(key=lambda x: x[0])  # sort by rmin (ascending rooms)
        runs = []; cur_segs = []
        cur_rmin, cur_rmax, cur_seg = items[0]
        cur_segs.append((cur_seg, cur_rmin, cur_rmax))
        for rmin, rmax, seg in items[1:]:
            if rmin == cur_rmax + 1:            # contiguous to previous run
                cur_segs.append((seg, rmin, rmax)); cur_rmax = rmax
            else:                                # gap starts a new run
                runs.append((cur_segs[0][1], cur_rmax, cur_segs))
                cur_segs = [(seg, rmin, rmax)]; cur_rmin, cur_rmax = rmin, rmax
        runs.append((cur_segs[0][1], cur_rmax, cur_segs))  # push final run
        return runs

    def add(self, hierarchy_str: str) -> bool:
        t0 = self._tstart()  # start timing
        try:
            hierarchy_data = [int(x) for x in hierarchy_str.split('/')]  # parse capacities like "10/10/5"
            if not hierarchy_data: raise ValueError
            count = prod(hierarchy_data)  # total guests to add (Cartesian product size)
            if count == 0:                # disallow zero‑sized batches
                print("⚠️ Cannot add 0 guests.")
                self._tend("add", t0)
                return False
        except (ValueError, IndexError):
            print("❌ Invalid hierarchy format. Example: '10/10/10/10/10'")
            self._tend("add", t0)
            return False

        start_id = self.next_id         # first gid in this batch
        self.next_id += count           # advance global gid counter

        current_add_id = self.next_add_id  # assign an Add ID for this batch
        self.next_add_id += 1

        runs = self._runs_by_room()     # snapshot contiguous occupied room runs

        # Create the initial segment that represents the whole batch in gid space.
        new_seg = _Segment(
            start_id=start_id,
            count=count,
            old_offset=self.offset - (self.MIN_ROOM + count),  # places the batch in rooms 1..count if empty
            hierarchy_data=hierarchy_data,
            add_id=current_add_id,
            original_start_id=start_id
        )

        self.channel_ranges[current_add_id] = [new_seg]  # store under its Add ID (single seg initially)
        self._index_insert(new_seg)                      # index so we can search by gid fast

        # If rooms are already occupied, shift occupied runs by the residual to make space for the new guests
        if runs:
            leading_gap = max(0, runs[0][0] - self.MIN_ROOM)  # free rooms before the first run
            residual = max(0, count - leading_gap)            # how much we still need to push existing runs
            for i, (run_rmin, run_rmax, segtriples) in enumerate(runs):
                if residual <= 0: break
                for seg, _, _ in segtriples:
                    seg.old_offset -= residual  # shifting mapping: larger old_offset -> lower room; subtract moves them up
                if i + 1 < len(runs):
                    next_rmin = runs[i + 1][0]
                    hole_after = max(0, next_rmin - (run_rmax + 1))  # gap between runs absorbs some residual
                    residual = max(0, residual - hole_after)
                else:
                    residual = 0

        print(f"✅ Added {count} guests from hierarchy '{hierarchy_str}' (Add ID: {current_add_id})")
        self._tend("add", t0)  # stop timing + print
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

        # Create a new 1‑guest segment that maps precisely to room_number
        start_id = self.next_id
        self.next_id += 1

        current_add_id = self.next_add_id
        self.next_add_id += 1

        # For a single guest (idx=1): room = -(old_offset + 1) + offset => old_offset = offset - room - 1
        new_old_offset = self.offset - room_number - 1

        new_seg = _Segment(
            start_id=start_id,
            count=1,
            old_offset=new_old_offset,
            hierarchy_data=[1],            # a degenerate 1‑element hierarchy
            add_id=current_add_id,
            original_start_id=start_id
        )

        self.channel_ranges[current_add_id] = [new_seg]  # register under its Add ID
        self._index_insert(new_seg)                      # index for fast lookup

        print(f"✅ Manually added guest G{start_id} to empty Room {room_number}")
        self._tend("add_manual", t0)
        return True


    def search_by_hierarchy(self, add_id: int, address_str: str) -> Optional[Tuple[str, int]]:
        t0 = self._tstart()
        segments = self.channel_ranges.get(add_id)  # fetch batch segments by Add ID
        if not segments:
            self._tend("search_by_hierarchy", t0)
            return None

        master_seg = segments[0]                    # the batch’s original segment (may have been split later)
        original_start_id = master_seg.original_start_id
        hierarchy_data = master_seg.hierarchy_data

        try:
            # Convert address like "3/1/10" into zero‑based indices relative to capacities.
            address = [int(x) - 1 for x in address_str.split('/')]
            if len(address) != len(hierarchy_data):
                self._tend("search_by_hierarchy", t0)
                return None
        except (ValueError, IndexError):
            self._tend("search_by_hierarchy", t0)
            return None

        # Map multi‑dimensional address to linear index (row‑major with varying unit sizes)
        linear_idx = 0
        for i in range(len(address)):
            if not (0 <= address[i] < hierarchy_data[i]):  # bounds check
                self._tend("search_by_hierarchy", t0)
                return None
            unit_size = prod(hierarchy_data[:i]) if i > 0 else 1  # stride at this level
            linear_idx += address[i] * unit_size

        target_gid = original_start_id + linear_idx                 # absolute gid inside the batch
        actual_seg = self._index_find_segment_by_gid(target_gid)    # locate which (possibly split) segment holds it
        if not actual_seg:
            self._tend("search_by_hierarchy", t0)
            return None

        local_idx_1_based = target_gid - actual_seg.start_id + 1    # 1‑based index within that segment
        room = (-(actual_seg.old_offset + local_idx_1_based)) + self.offset  # mapping formula
        self._tend("search_by_hierarchy", t0)
        return f"G{target_gid}", room

    def delete_guest(self, identifier: str) -> bool:
        t0 = self._tstart()
        gid: Optional[int] = None
        if identifier.startswith(("G", "g")):
            try:
                gid = int(identifier[1:])  # parse like "G123"
            except ValueError:
                print("❌ Invalid guest id.")
                self._tend("delete_guest", t0)
                return False
        else:
            try:
                room = int(identifier)  # treat as room number
            except ValueError:
                print("❌ Invalid input for delete.")
                self._tend("delete_guest", t0)
                return False
            gid_str = self.search_by_room(room)  # find who is in that room
            if not gid_str:
                print("❌ No guest found in that room.")
                self._tend("delete_guest", t0)
                return False
            gid = int(gid_str[1:])

        seg = self._index_find_segment_by_gid(gid)  # find the segment containing gid
        if not seg:
            print("❌ Guest not found.")
            self._tend("delete_guest", t0)
            return False

        add_id = seg.add_id
        seg_list = self.channel_ranges.get(add_id)  # get that batch’s segment list
        if seg_list is None:
            print("❌ Guest not found in any add group.")
            self._tend("delete_guest", t0)
            return False

        try:
            i = seg_list.index(seg)  # index of the segment inside its batch list
        except ValueError:
            print("❌ Guest not found.")
            self._tend("delete_guest", t0)
            return False

        left_len  = gid - seg.start_id           # number of entries to the left of gid in this segment
        right_len = seg.end_id - gid             # number of entries to the right

        if left_len == 0 and right_len == 0:     # the segment is a single element: remove it entirely
            self._index_remove(seg); seg_list.pop(i)
        elif left_len == 0:                      # removing the first element of the segment
            self._index_remove(seg)
            seg.start_id += 1; seg.count -= 1; seg.old_offset += 1  # shrink from the left
            self._index_insert(seg)
        elif right_len == 0:                     # removing the last element: shrink count
            seg.count -= 1
        else:
            # Split the segment into left and right parts, skipping the deleted gid in the middle
            right_start_id = gid + 1
            right_old_off  = seg.old_offset + (left_len + 1)  # skip left_len + deleted one

            self._index_remove(seg)
            seg.count = left_len               # keep left part in place
            self._index_insert(seg)

            right_seg = _Segment(
                start_id=right_start_id,
                count=right_len,
                old_offset=right_old_off,
                hierarchy_data=seg.hierarchy_data,
                add_id=seg.add_id,
                original_start_id=seg.original_start_id
            )
            seg_list.insert(i + 1, right_seg)  # insert right part after left in the batch list
            self._index_insert(right_seg)      # and index it

        if seg_list: seg_list[:] = [s for s in seg_list if s.count > 0]  # drop any empty fragments
        if not seg_list:
            del self.channel_ranges[add_id]    # remove empty batch entry

        print(f"✅ Deleted guest G{gid}")
        self._tend("delete_guest", t0)
        return True

    def snapshot(self, limit: Optional[int] = 100, page_size: int = 1000) -> None:
        """
        Print a room‑sorted snapshot as a single *block*, but chunked to avoid
        terminal/UI truncation. Uses os.linesep instead of literal '\n'.
        - limit: max rows to print (None => unlimited)
        - page_size: how many rows per chunked print (avoid huge single‑print)
        """
        t0 = self._tstart()
        rows = []
        for add_id, segments in self.channel_ranges.items():      # iterate batches
            for seg in segments:                                  # iterate segs in batch
                for idx in range(1, seg.count + 1):               # 1..count inclusive
                    gid = seg.start_id + idx - 1
                    room = (-(seg.old_offset + idx)) + self.offset
                    rows.append((room, gid, add_id, seg.hierarchy_data))
        rows.sort(key=lambda r: r[0])  # order by room ascending

        header = [
            "=== Snapshot (room-sorted; program-held data) ===",
            "Format: Channel <add_id> | Hierachy <hierarchy_data> | Room <room> | Guest <gid>",
        ]
        print(*header, sep=os.linesep)  # print header lines as one block

        # Build body lines but print in chunks (avoids truncation in some terminals/UIs)
        body_lines = []
        count = 0
        for (room, gid, add_id, hierarchy_data) in rows:
            if limit is not None and count >= limit:  # respect limit if set
                break
            body_lines.append(f"Channel {add_id} | Hierarchy {hierarchy_data} | Room {room} | Guest G{gid}")
            count += 1

        for i in range(0, len(body_lines), page_size):  # chunked output
            chunk = body_lines[i:i + page_size]
            print(*chunk, sep=os.linesep)

        self._tend("snapshot", t0)

    def save_to_file(self, filename: str) -> None:
        """
        O(n) writer: one line per guest, streaming to file.
        Format per line:
        Channel <add_id> | <Level1 n> / <Level2 n> / ... | Room <room> | Guest G<gid>

        You can override level labels by setting:
        self.level_names = ["Bus","Boat","Plane","Ship","Port", ...]
        If fewer names than levels, the remaining are auto-named L<k>.
        """
        t0 = self._tstart()
        offset = self.offset
        names_default = ["Bus", "Boat", "Plane", "Ship", "Port", "Deck", "Bay", "Row", "Seat"]

        def to_digits0(temp: int, caps: List[int]) -> List[int]:
            # Mixed-radix decode (least-significant level first), 0-based digits
            if len(caps) == 1:
                return [temp]
            digs = []
            for cap in caps[:-1]:
                digs.append(temp % cap)
                temp //= cap
            digs.append(temp)  # last level
            return digs

        def incr_inplace(digs: List[int], caps: List[int]) -> None:
            # Add 1 in mixed-radix, least-significant first
            L = len(digs)
            for i in range(L):
                digs[i] += 1
                if digs[i] < caps[i]:
                    break
                digs[i] = 0
                # carry continues; if it runs past the last level, we wrap (ok for bounded batches)

        with open(filename, "w", encoding="utf-8") as f:
            write = f.write
            # Optional header
            write("Channel | Hierarchy | Room | Guest\n")

            for add_id, segments in self.channel_ranges.items():
                for seg in segments:
                    caps = seg.hierarchy_data
                    L = len(caps)

                    # choose level labels
                    level_names = getattr(self, "level_names", None) or names_default
                    if len(level_names) < L:
                        level_names = list(level_names) + [f"L{k}" for k in range(len(level_names) + 1, L + 1)]
                    else:
                        level_names = level_names[:L]

                    # starting 0-based address for gid == seg.start_id
                    base0 = seg.start_id - seg.original_start_id
                    digs0 = to_digits0(base0, caps)

                    gid = seg.start_id
                    old_off = seg.old_offset

                    for idx in range(1, seg.count + 1):
                        # 1-based positions for display
                        parts = [f"{level_names[i]} {digs0[i] + 1}" for i in range(L)]
                        hier_str = " / ".join(parts)
                        room = offset - (old_off + idx)
                        write(f"Channel {add_id} | {hier_str} | Room {room} | Guest G{gid}\n")

                        # next guest
                        incr_inplace(digs0, caps)
                        gid += 1

        print(f"💾 Data saved to file {filename}")
        self._tend("save_to_file", t0)


    def memory_used(self) -> int:
        t0 = self._tstart()
        size = 0
        size += self.channel_ranges.__sizeof__()  # overhead of dict container
        size += self._idx_keys.__sizeof__()       # overhead of keys list
        size += self._idx_segs.__sizeof__()       # overhead of segs list
        for v in self.channel_ranges.values():
            size += v.__sizeof__()                # overhead of each batch’s list container
        self._tend("memory_used", t0)
        return size

    def show_last_timings(self) -> None:
        t0 = self._tstart()
        if not self.last_timings:
            print("(no timings recorded yet)")
            self._tend("show_last_timings", t0)
            return
        for fn, t in self.last_timings.items():
            print(f"{fn}: {t:.6f} seconds")
        self._tend("show_last_timings", t0)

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
        want = self.offset - room                   # rearranged mapping to solve for idx
        for seg in self._idx_segs:                  # scan segments in start_id order
            idx = want - seg.old_offset            # candidate 1‑based index in this segment
            if 1 <= idx <= seg.count:              # if in range, we found the resident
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

        relative_id_0 = gid - seg.original_start_id  # 0‑based position within the original batch

        positions_0_based = []
        temp_id = relative_id_0

        if len(hierarchy_capacities) == 1:
            positions_0_based.append(temp_id)  # trivial case of single dimension
        else:
            # Convert linear index to mixed‑radix digits using capacities as bases (except last)
            for capacity in hierarchy_capacities[:-1]:
                position_at_level = temp_id % capacity
                positions_0_based.append(position_at_level)
                temp_id = temp_id // capacity
            positions_0_based.append(temp_id)  # remaining goes to the last level

        positions_1_based = [p + 1 for p in positions_0_based]  # convert to 1‑based human format
        address_str = "/".join(map(str, positions_1_based))

        self._tend("get_guest_address", t0)
        return (add_id, address_str)


# ------------------------------
# main loop (English interface)
# ------------------------------
if __name__ == "__main__":
    hotel = HilbertHotelLazy()  # create a new hotel instance
    while True:
        print("\n=== Hilbert Hotel ===")
        print("Enter Number for Available commands: (To add, example: 1 10/10/10/10/1)")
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
            cmd = input("> ").strip().split()  # read a line, strip spaces, split by whitespace
        except (EOFError, KeyboardInterrupt): break  # exit on Ctrl+D / Ctrl+C
        if not cmd: continue
        
        command = cmd[0]
        if command == "12": break                                 # explicit exit
        elif command == "1" and len(cmd) == 2:
            hotel.add(cmd[1])  # e.g., "1 10/10/10/10/10" ; here cmd[1] is the hierarchy string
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
            
    print("Thank you!")
