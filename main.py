# ================================================
# Hilbert's Hotel using B+ Tree (Skeleton)
# ================================================

class HotelNode:
    def __init__(self, is_leaf=False):
        self.is_leaf = is_leaf
        self.rooms = []        # store (room_number, guest_info)
        self.branches = []     # children (if internal node)


class HotelBPlusTree:
    def __init__(self, order=3):
        """
        B+ Tree structure to manage Hilbert's Hotel room assignments.
        :param order: minimum degree of B+ tree (default=3)
        """
        self.lobby = HotelNode(is_leaf=True)  # root node
        self.order = order

    # -----------------------------
    # Assign a room (Insert)
    # -----------------------------
    def check_in(self, room_number, guest_info=None):
        """
        Assign a new room to a guest.
        """
        root = self.lobby
        if len(root.rooms) == (2 * self.order - 1):  # full, need split
            new_root = HotelNode()
            new_root.branches.append(self.lobby)
            self._split_branch(new_root, 0)
            self.lobby = new_root
            self._insert_non_full(new_root, room_number, guest_info)
        else:
            self._insert_non_full(root, room_number, guest_info)

    def _insert_non_full(self, node, room_number, guest_info):
        if node.is_leaf:
            node.rooms.append((room_number, guest_info))
            node.rooms.sort(key=lambda x: x[0])  # keep rooms sorted
        else:
            idx = self._find_index(node.rooms, room_number)
            child = node.branches[idx]
            if len(child.rooms) == (2 * self.order - 1):
                self._split_branch(node, idx)
                if room_number > node.rooms[idx][0]:
                    idx += 1
            self._insert_non_full(node.branches[idx], room_number, guest_info)

    def _split_branch(self, parent, index):
        t = self.order
        child = parent.branches[index]
        new_child = HotelNode(is_leaf=child.is_leaf)

        # Move median room up
        parent.rooms.insert(index, child.rooms[t - 1])
        new_child.rooms = child.rooms[t:(2 * t - 1)]
        child.rooms = child.rooms[0:(t - 1)]

        # Move child branches if internal node
        if not child.is_leaf:
            new_child.branches = child.branches[t:(2 * t)]
            child.branches = child.branches[0:t]

        parent.branches.insert(index + 1, new_child)

    # -----------------------------
    # Search for a guest's room
    # -----------------------------
    def find_room(self, room_number, node=None):
        if node is None:
            node = self.lobby
        i = 0
        while i < len(node.rooms) and room_number > node.rooms[i][0]:
            i += 1
        if node.is_leaf:
            if i < len(node.rooms) and node.rooms[i][0] == room_number:
                return node.rooms[i]
            return None
        return self.find_room(room_number, node.branches[i])

    # -----------------------------
    # Display hotel map (for debugging)
    # -----------------------------
    def show_hotel(self, node=None, floor=0):
        if node is None:
            node = self.lobby
        print("Floor", floor, "Rooms:", [r[0] for r in node.rooms])
        if not node.is_leaf:
            for child in node.branches:
                self.show_hotel(child, floor + 1)

    # -----------------------------
    # Helper
    # -----------------------------
    def _find_index(self, rooms, room_number):
        """Find branch index for room insertion"""
        for i, (r, _) in enumerate(rooms):
            if room_number < r:
                return i
        return len(rooms)


# ================================================
# Example Usage
# ================================================
if __name__ == "__main__":
    hotel = HotelBPlusTree(order=3)

    # Guests check in
    hotel.check_in(101, "Alice")
    hotel.check_in(202, "Bob")
    hotel.check_in(303, "Charlie")
    hotel.check_in(404, "Daisy")
    hotel.check_in(505, "Eve")

    hotel.show_hotel()

    print("Find Room 202:", hotel.find_room(202))
    print("Find Room 999:", hotel.find_room(999))
