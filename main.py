import time
from bisect import bisect_right
from typing import Dict, List, Optional, Tuple

class _Segment:
    __slots__ = ("start_id", "count", "old_offset", "channel")

    def __init__(self, start_id: int, count: int, old_offset: int, channel: str):
        self.start_id = start_id
        self.count = count
        self.old_offset = old_offset
        self.channel = channel

    @property
    def end_id(self) -> int:
        return self.start_id + self.count - 1


class HilbertHotelLazy:
    def __init__(self):
        self.offset = 0
        self.next_id = 1
        self.channel_ranges: Dict[str, List[_Segment]] = {}
        # 🔁 NEW: parallel arrays for start_id index
        self._idx_keys: List[int] = []       # sorted start_ids
        self._idx_segs: List[_Segment] = []  # segments aligned with _idx_keys
        self.last_timings: Dict[str, float] = {}

    # ----------------------------
    # Helpers for global index
    # ----------------------------
    def _index_insert(self, seg: _Segment) -> None:
        """Insert seg into the parallel (keys, segs) arrays keeping them sorted by start_id."""
        pos = bisect_right(self._idx_keys, seg.start_id)
        self._idx_keys.insert(pos, seg.start_id)
        self._idx_segs.insert(pos, seg)

    def _index_remove(self, seg: _Segment) -> None:
        """Remove seg from the parallel arrays (handles duplicate start_ids)."""
        # Find first position with this start_id
        lo = bisect_right(self._idx_keys, seg.start_id) - 1
        if lo < 0:
            # fallback: linear (shouldn't happen)
            for j, s in enumerate(self._idx_segs):
                if s is seg:
                    self._idx_keys.pop(j)
                    self._idx_segs.pop(j)
                    return
            return
        # Walk left to the first equal start_id
        while lo >= 0 and self._idx_keys[lo] == seg.start_id:
            lo -= 1
        lo += 1
        # Scan right among equals to find the exact object
        i = lo
        while i < len(self._idx_keys) and self._idx_keys[i] == seg.start_id:
            if self._idx_segs[i] is seg:
                self._idx_keys.pop(i)
                self._idx_segs.pop(i)
                return
            i += 1
        # Fallback: linear
        for j, s in enumerate(self._idx_segs):
            if s is seg:
                self._idx_keys.pop(j)
                self._idx_segs.pop(j)
                return

    def _index_find_segment_by_gid(self, gid: int) -> Optional[_Segment]:
        """Find the segment containing gid in O(log S)."""
        i = bisect_right(self._idx_keys, gid) - 1
        if i < 0:
            return None
        seg = self._idx_segs[i]
        return seg if seg.start_id <= gid <= seg.end_id else None
    # ----------------------------
    # Core operations
    # ----------------------------
    def add_by_channel(self, channel: str, count: int) -> None:
        start = time.perf_counter()

        start_id = self.next_id
        self.next_id += count

        old_offset = self.offset           # snapshot before this batch arrives
        self.offset += count               # everyone shifts by +count

        seg = _Segment(start_id, count, old_offset, channel)
        self.channel_ranges.setdefault(channel, []).append(seg)
        self._index_insert(seg)

        end = time.perf_counter()
        self.last_timings["add_by_channel"] = end - start
        print(f"✅ Added {count} guests from channel '{channel}' in {end - start:.6f} seconds")

    def search_by_channel(self, channel: str, idx: int) -> Optional[Tuple[str, int]]:
        """idx is 1-based across all segments of the channel."""
        if channel not in self.channel_ranges or idx < 1:
            return None
        running = 0
        for seg in self.channel_ranges[channel]:
            if idx <= running + seg.count:
                local_idx = idx - running
                gid = seg.start_id + (local_idx - 1)
                room = (-(seg.old_offset + local_idx)) + self.offset
                return f"G{gid}", room
            running += seg.count
        return None

    def search_by_guest(self, gid: int) -> Optional[int]:
        seg = self._index_find_segment_by_gid(gid)
        if not seg:
            return None
        idx = gid - seg.start_id + 1
        return (-(seg.old_offset + idx)) + self.offset

    def search_by_room(self, room: int) -> Optional[str]:
        """
        O(S) over segments (no per-guest loop):
        For each segment, compute idx = offset - room - old_offset;
        if 1 <= idx <= count, that's the match.
        """
        want = self.offset - room
        # 🔁 iterate segments directly; order doesn’t matter
        for seg in self._idx_segs:
            idx = want - seg.old_offset
            if 1 <= idx <= seg.count:
                gid = seg.start_id + idx - 1
                return f"G{gid}"
        return None

    def delete_guest(self, identifier: str) -> bool:
        """
        Fast delete:
        - 'G<number>' path: O(log S)
        - room-number path: O(S) to derive gid, then O(log S) to delete
        Keeps splits inside the same channel list.
        """
        t0 = time.perf_counter()

        # Resolve to gid fast when possible
        gid: Optional[int] = None
        if identifier.startswith(("G", "g")):
            try:
                gid = int(identifier[1:])
            except ValueError:
                print("❌ Invalid guest id.")
                return False
        else:
            # Room path: compute gid in O(S)
            try:
                room = int(identifier)
            except ValueError:
                print("❌ Invalid input for delete.")
                return False
            gid_str = self.search_by_room(room)
            if not gid_str:
                print("❌ No guest found in that room.")
                return False
            gid = int(gid_str[1:])

        # Find the segment in O(log S)
        seg = self._index_find_segment_by_gid(gid)
        if not seg:
            print("❌ Guest not found.")
            return False

        ch = seg.channel
        ch_list = self.channel_ranges.get(ch)
        if ch_list is None:
            print("❌ Guest not found.")
            return False

        # Locate segment index in the channel’s list (small scan; lists are usually short)
        try:
            i = ch_list.index(seg)
        except ValueError:
            print("❌ Guest not found.")
            return False

        # Compute split sizes
        left_len  = gid - seg.start_id
        right_len = seg.end_id - gid

        # Global population decreases
        self.offset -= 1

        if left_len == 0 and right_len == 0:
            # Removing a single-guest segment
            self._index_remove(seg)
            ch_list.pop(i)
        elif left_len == 0:
            # Deleting the first guest of the segment: shift start_id right by 1, count - 1
            self._index_remove(seg)
            seg.start_id += 1
            seg.count -= 1
            seg.old_offset += 1  # first local idx removed, so subsequent local idx start one later
            self._index_insert(seg)
        elif right_len == 0:
            # Deleting the last guest: just shrink count
            seg.count -= 1
            # start_id unchanged; index untouched
        else:
            # Split into two segments within the same channel
            # Left piece: [start_id, left_len]
            # Right piece: starts at gid+1 with length right_len
            right_start_id = gid + 1
            right_old_off  = seg.old_offset + (left_len + 1)

            # Modify existing seg to be the left piece
            self._index_remove(seg)
            seg.count = left_len
            self._index_insert(seg)

            # Create right piece and insert directly after
            right_seg = _Segment(right_start_id, right_len, right_old_off, ch)
            ch_list.insert(i + 1, right_seg)
            self._index_insert(right_seg)

        # If the channel becomes empty, drop it
        if not ch_list:
            del self.channel_ranges[ch]

        t1 = time.perf_counter()
        self.last_timings["delete_guest"] = t1 - t0
        print(f"✅ Deleted guest G{gid} in {t1 - t0:.6f} seconds")
        return True

    # ----------------------------
    # Utilities / I/O
    # ----------------------------
    def snapshot(self, limit: int = 10) -> None:
        print("=== Snapshot (lazy; segments per channel) ===")
        shown = 0
        for ch, segments in self.channel_ranges.items():
            for seg in segments:
                for idx in range(1, seg.count + 1):
                    gid = seg.start_id + idx - 1
                    room = (-(seg.old_offset + idx)) + self.offset
                    print(f"G{gid} (ch='{ch}', seg[{seg.start_id},{seg.count},{seg.old_offset}], idx={idx}) -> Room {room}")
                    shown += 1
                    if shown >= limit:
                        return

    def save_to_file(self, filename: str) -> None:
        with open(filename, "w", encoding="utf-8") as f:
            for ch, segments in self.channel_ranges.items():
                for seg in segments:
                    for idx in range(1, seg.count + 1):
                        gid = seg.start_id + idx - 1
                        room = (-(seg.old_offset + idx)) + self.offset
                        f.write(f"{ch},G{gid},{room}\n")
        print(f"💾 Data saved to file {filename}")

    def memory_used(self) -> int:
        size = self.channel_ranges.__sizeof__() + self._gid_index.__sizeof__()
        for v in self.channel_ranges.values():
            size += v.__sizeof__()
        return size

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
        print("9.  exit")
        print("10. delete <guest_id | room_number>\n")

        try:
            cmd = input("> ").strip().split()
        except (EOFError, KeyboardInterrupt):
            break
        if not cmd:
            continue
        if cmd[0] == "9":
            break
        elif cmd[0] == "1" and len(cmd) == 3:
            all_chanel = []
            while True:
                try:
                    inp = input(f"Add Chanel (press n to cancel) chanel = {len(all_chanel) + 1} <Number of guest> = ")
                    if inp.lower() == "n":
                        break
                    all_chanel.append([len(all_chanel), int(inp)])
                except:
                    print("Invalid Inp")
                    break

            for i in all_chanel:
                ch, count = all_chanel[0], all_chanel[1]
                hotel.add_by_channel(ch, count)
                
        elif cmd[0] == "2" and len(cmd) == 2:
            gid = int(cmd[1])
            room = hotel.search_by_guest(gid)
            print(f"G{gid} -> Room {room}" if room is not None else "Guest not found")
        elif cmd[0] == "3" and len(cmd) == 2:
            gid = hotel.search_by_room(int(cmd[1]))
            print(f"Room {cmd[1]} -> {gid}" if gid else "No guest in this room")
        elif cmd[0] == "4" and len(cmd) == 3:
            ch, idx = cmd[1], int(cmd[2])
            result = hotel.search_by_channel(ch, idx)
            print(f"Channel '{ch}', idx {idx} -> {result}" if result else "No guest in this channel/index")
        elif cmd[0] == "5":
            hotel.snapshot()
        elif cmd[0] == "6" and len(cmd) == 2:
            hotel.save_to_file(cmd[1])
        elif cmd[0] == "7":
            print("Memory used:", hotel.memory_used())
        elif cmd[0] == "8":
            hotel.show_last_timings()
        elif cmd[0] == "10" and len(cmd) == 2:
            hotel.delete_guest(cmd[1])
        else:
            print("Invalid command")
            
    print("Thank")