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
    MIN_ROOM = 1  # display/target smallest room number

    def __init__(self):
        self.offset = 0
        self.next_id = 1
        self.channel_ranges: Dict[str, List[_Segment]] = {}
        # global index by start_id (for guest-id lookups)
        self._idx_keys: List[int] = []       # sorted start_ids
        self._idx_segs: List[_Segment] = []  # segments aligned with _idx_keys
        self.last_timings: Dict[str, float] = {}

    # ----------------------------
    # Index helpers (by start_id)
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
                    self._idx_keys.pop(j)
                    self._idx_segs.pop(j)
                    return
            return
        while lo >= 0 and self._idx_keys[lo] == seg.start_id:
            lo -= 1
        lo += 1
        i = lo
        while i < len(self._idx_keys) and self._idx_keys[i] == seg.start_id:
            if self._idx_segs[i] is seg:
                self._idx_keys.pop(i)
                self._idx_segs.pop(i)
                return
            i += 1
        for j, s in enumerate(self._idx_segs):
            if s is seg:
                self._idx_keys.pop(j)
                self._idx_segs.pop(j)
                return

    def _index_find_segment_by_gid(self, gid: int) -> Optional[_Segment]:
        i = bisect_right(self._idx_keys, gid) - 1
        if i < 0:
            return None
        seg = self._idx_segs[i]
        return seg if seg.start_id <= gid <= seg.end_id else None

    # ----------------------------
    # Room helpers
    # ----------------------------
    def _room_interval(self, seg: _Segment) -> Tuple[int, int]:
        """
        Return (rmin, rmax) occupied by this segment under current (offset, old_offset).
        Rooms ascend from rmin..rmax inclusive.
        """
        rmin = self.offset - (seg.old_offset + seg.count)
        rmax = self.offset - (seg.old_offset + 1)
        return rmin, rmax

    def _runs_by_room(self):
        """
        Return a list of runs: [(run_rmin, run_rmax, [(seg, rmin, rmax), ...])...]
        Runs are maximal contiguous occupied intervals in ROOM order.
        """
        items = []
        for seg in self._idx_segs:
            rmin, rmax = self._room_interval(seg)
            items.append((rmin, rmax, seg))
        if not items:
            return []

        items.sort(key=lambda x: x[0])  # by rmin

        runs = []
        cur_segs = []
        cur_rmin, cur_rmax, cur_seg = items[0]
        cur_segs.append((cur_seg, cur_rmin, cur_rmax))
        for rmin, rmax, seg in items[1:]:
            if rmin == cur_rmax + 1:  # contiguous
                cur_segs.append((seg, rmin, rmax))
                cur_rmax = rmax
            else:
                runs.append((cur_segs[0][1], cur_rmax, cur_segs))
                cur_segs = [(seg, rmin, rmax)]
                cur_rmin, cur_rmax = rmin, rmax
        runs.append((cur_segs[0][1], cur_rmax, cur_segs))
        return runs

    # ----------------------------
    # Core operations
    # ----------------------------
    def add_by_channel(self, channel: str, count: int) -> None:
        """
        FRONT INSERT with HOLE ABSORPTION:
        - Place the new `count` guests into MIN_ROOM..MIN_ROOM+count-1.
        - Push ONLY the left prefix of occupied rooms to the right by a running
          'residual' amount; each hole (gap) after a run absorbs the residual.
        - If there are no holes at all, this degenerates to shifting everyone by `count`.
        - We DO NOT change self.offset here; we adjust old_offset of runs we push.
        """
        t0 = time.perf_counter()

        start_id = self.next_id
        self.next_id += count

        runs = self._runs_by_room()

        # 1) Always create the new block at the very front MIN_ROOM..MIN_ROOM+count-1
        # Choose old_offset so those rooms are exactly the desired front range
        # Rooms for a segment of length L are [offset - (old+L) .. offset - (old+1)]
        # Solve old = offset - (MIN_ROOM + L)
        new_seg = _Segment(
            start_id=start_id,
            count=count,
            old_offset=self.offset - (self.MIN_ROOM + count),
            channel=channel,
        )
        self.channel_ranges.setdefault(channel, []).append(new_seg)
        self._index_insert(new_seg)

        if runs:
            # 2) Compute initial gap before the first run (leading empty rooms)
            leading_gap = max(0, runs[0][0] - self.MIN_ROOM)  # size of MIN_ROOM..(first_rmin-1)
            residual = max(0, count - leading_gap)            # how much push must propagate
            # 3) Push runs from left to right while residual > 0; holes absorb it
            for i, (run_rmin, run_rmax, segtriples) in enumerate(runs):
                if residual <= 0:
                    break
                # shift this entire run to the right by `residual`:
                # room = offset - (old + idx); to move to the right, DECREASE old by residual
                for seg, _, _ in segtriples:
                    seg.old_offset -= residual
                # hole after this run:
                if i + 1 < len(runs):
                    next_rmin = runs[i + 1][0]
                    hole_after = max(0, next_rmin - (run_rmax + 1))
                    residual = max(0, residual - hole_after)
                else:
                    # no more holes; any remaining residual just means
                    # rightmost run also got moved by that amount (already applied)
                    residual = 0

        t1 = time.perf_counter()
        self.last_timings["add_by_channel"] = t1 - t0
        print(f"✅ Added {count} guests from channel '{channel}' in {t1 - t0:.6f} seconds "
              f"(front insert with hole absorption)")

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
        O(S) over segments:
        For each segment, compute idx = offset - room - old_offset;
        if 1 <= idx <= count => match.
        """
        want = self.offset - room
        for seg in self._idx_segs:
            idx = want - seg.old_offset
            if 1 <= idx <= seg.count:
                gid = seg.start_id + idx - 1
                return f"G{gid}"
        return None

    def delete_guest(self, identifier: str) -> bool:
        """
        Delete WITHOUT compacting rooms (leave a hole).
        - 'G<number>' path: O(log S)
        - room-number path: O(S) to derive gid, then O(log S) to delete
        """
        t0 = time.perf_counter()

        # Resolve to gid
        gid: Optional[int] = None
        if identifier.startswith(("G", "g")):
            try:
                gid = int(identifier[1:])
            except ValueError:
                print("❌ Invalid guest id.")
                return False
        else:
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

        seg = self._index_find_segment_by_gid(gid)
        if not seg:
            print("❌ Guest not found.")
            return False

        ch = seg.channel
        ch_list = self.channel_ranges.get(ch)
        if ch_list is None:
            print("❌ Guest not found.")
            return False

        try:
            i = ch_list.index(seg)
        except ValueError:
            print("❌ Guest not found.")
            return False

        left_len  = gid - seg.start_id
        right_len = seg.end_id - gid

        # DO NOT decrement self.offset; keep holes stable

        if left_len == 0 and right_len == 0:
            self._index_remove(seg)
            ch_list.pop(i)

        elif left_len == 0:
            self._index_remove(seg)
            seg.start_id += 1
            seg.count -= 1
            seg.old_offset += 1  # keep rooms of the remainder unchanged
            self._index_insert(seg)

        elif right_len == 0:
            seg.count -= 1

        else:
            right_start_id = gid + 1
            right_old_off  = seg.old_offset + (left_len + 1)

            self._index_remove(seg)
            seg.count = left_len
            self._index_insert(seg)

            right_seg = _Segment(right_start_id, right_len, right_old_off, ch)
            ch_list.insert(i + 1, right_seg)
            self._index_insert(right_seg)

        # cleanup zeros
        if ch_list:
            ch_list[:] = [s for s in ch_list if s.count > 0]
        if ch_list is not None and len(ch_list) == 0:
            del self.channel_ranges[ch]

        t1 = time.perf_counter()
        self.last_timings["delete_guest"] = t1 - t0
        print(f"✅ Deleted guest G{gid} in {t1 - t0:.6f} seconds")
        return True

    # ----------------------------
    # Utilities / I/O
    # ----------------------------
    def snapshot(self, limit: int = 10) -> None:
        """Room-sorted snapshot so gaps/ordering are clear."""
        print("=== Snapshot (room-sorted; lazy segments) ===")
        rows = []
        for ch, segments in self.channel_ranges.items():
            for seg in segments:
                for idx in range(1, seg.count + 1):
                    gid = seg.start_id + idx - 1
                    room = (-(seg.old_offset + idx)) + self.offset
                    rows.append((room, gid, ch, seg))
        rows.sort(key=lambda r: r[0])  # sort by room ascending
        for k, (room, gid, ch, seg) in enumerate(rows):
            if k >= limit:
                break
            print(f"Room {room} -> G{gid} (ch='{ch}', seg[{seg.start_id},{seg.count},{seg.old_offset}])")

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
            ch, count = cmd[1], int(cmd[2])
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

        print(hotel.channel_ranges)
    print("Thank")