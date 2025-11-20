import socket 
import threading
import json
import sys
from typing import Dict, List, Tuple

HOST = "0.0.0.0"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 9009

OPTIONS = {"k": ("kéo", 2), "b": ("búa", 0), "a": ("bao", 5)}
INPUT_ALIASES = {"2": "k", "0": "b", "5": "a"}
WIN_RULES = {("k", "a"), ("a", "b"), ("b", "k")}

def decide(player, comp):
    if player == comp:
        return "hoà"
    if (player, comp) in WIN_RULES:
        return "thắng"
    return "thua"

def send_json(sock, obj):
    try:
        data = json.dumps(obj, ensure_ascii=False) + "\n"
        sock.sendall(data.encode("utf-8"))
    except Exception:
        pass

class Room:
    def __init__(self, name, max_rounds=0):
        self.name = name
        self.max_rounds = max_rounds  # 0 = vô hạn
        self.round_count = 0
        self.players: List[Tuple[socket.socket, str]] = []
        self.scores: Dict[str,int] = {}
        self.choices: Dict[str,str] = {}
        self.lock = threading.Lock()

    def broadcast(self, msg):
        for sock, _ in list(self.players):
            send_json(sock, msg)

    def remove_player_sock_by_name(self, name):
        for s,n in list(self.players):
            if n == name:
                self.players.remove((s,n))
                self.scores.pop(n, None)
                self.choices.pop(n, None)
                break

def handle_player_leave(room: Room, name: str):
    with room.lock:
        room.remove_player_sock_by_name(name)
        room.broadcast({"type":"info","msg":f"{name} đã rời phòng."})
        if len(room.players) == 1:
            remaining_name = room.players[0][1]
            room.scores[remaining_name] = room.scores.get(remaining_name, 0) + 1
            room.round_count += 1
            room.broadcast({
                "type": "round_result",
                "room": room.name,
                "rounds": [
                    {"player": remaining_name, "move": room.choices.get(remaining_name,"-"), "result": "thắng"}
                ],
                "scores": room.scores,
                "round_number": room.round_count,
                "max_rounds": room.max_rounds
            })
            room.choices.clear()

rooms: Dict[str, Room] = {}
clients_lock = threading.Lock()
clients = {}  # sock -> name

def handle_client(conn: socket.socket, addr):
    print("Conn from", addr)
    f = conn.makefile(mode="rw", encoding="utf-8", newline="\n")
    name = None
    current_room: Room = None
    try:
        send_json(conn, {"type":"info", "msg":"Xin chào! Gửi {'type':'register','name':'YourName'} để bắt đầu."})
        while True:
            line = f.readline()
            if not line:
                break
            try:
                msg = json.loads(line.strip())
            except Exception:
                send_json(conn, {"type":"error","msg":"Invalid JSON."})
                continue

            mtype = msg.get("type")
            if mtype == "register":
                req_name = msg.get("name", "").strip()
                if not req_name:
                    send_json(conn, {"type":"error","msg":"Tên không hợp lệ."})
                    continue
                with clients_lock:
                    if req_name in clients.values():
                        send_json(conn, {"type":"error","msg":"Tên đã tồn tại. Chọn tên khác."})
                        continue
                    clients[conn] = req_name
                name = req_name
                send_json(conn, {"type":"info","msg":f"Đã đăng ký tên: {name}"})

            elif mtype == "list_rooms":
                room_list = [{"name": r.name, "players": len(r.players)} for r in rooms.values()]
                send_json(conn, {"type":"rooms","rooms":room_list})

            elif mtype == "create_room":
                if name is None:
                    send_json(conn, {"type":"error","msg":"Chưa đăng ký tên."}); continue
                roomname = msg.get("room", "").strip()
                try:
                    max_rounds = int(msg.get("rounds", 0))
                    if max_rounds < 0: max_rounds = 0
                except:
                    max_rounds = 0
                if not roomname:
                    send_json(conn, {"type":"error","msg":"Tên phòng không hợp lệ."}); continue
                if roomname in rooms:
                    send_json(conn, {"type":"error","msg":"Phòng đã tồn tại."}); continue
                r = Room(roomname, max_rounds=max_rounds)
                rooms[roomname] = r
                send_json(conn, {"type":"info","msg":f"Phòng '{roomname}' đã được tạo với {max_rounds or 'vô hạn'} vòng."})

            elif mtype == "join_room":
                if name is None:
                    send_json(conn, {"type":"error","msg":"Chưa đăng ký tên."}); continue
                roomname = msg.get("room", "").strip()
                if roomname not in rooms:
                    send_json(conn, {"type":"error","msg":"Phòng không tồn tại."}); continue
                r = rooms[roomname]
                with r.lock:
                    if len(r.players) >= 2:
                        send_json(conn, {"type":"error","msg":"Phòng đã đầy (2 người)."}); continue
                    r.players.append((conn, name))
                    r.scores.setdefault(name, 0)
                current_room = r
                r.broadcast({"type":"room_joined", "room": r.name, "players":[n for _,n in r.players]})
                r.broadcast({"type":"info","msg":f"{name} đã vào phòng {r.name}."})

            elif mtype == "leave":
                if current_room:
                    handle_player_leave(current_room, name)
                    if len(current_room.players) == 0:
                        rooms.pop(current_room.name, None)
                    current_room = None
                else:
                    send_json(conn, {"type":"error","msg":"Bạn không ở phòng nào."})

            elif mtype == "choice":
                if name is None:
                    send_json(conn, {"type": "error", "msg": "Chưa đăng ký tên."})
                    continue
                if current_room is None:
                    send_json(conn, {"type": "error", "msg": "Bạn chưa vào phòng."})
                    continue

                move = msg.get("move", "").strip().lower()
                if move in INPUT_ALIASES:
                    move = INPUT_ALIASES[move]
                if move not in OPTIONS:
                    send_json(conn, {"type": "error", "msg": "Lựa chọn không hợp lệ (k/b/a hoặc 2/0/5)."})
                    continue

                room = current_room
                with room.lock:
                    if name in room.choices:
                        send_json(conn, {"type": "info", "msg": "Bạn đã chọn. Đang chờ người chơi khác..."})
                        continue

                    room.choices[name] = move
                    send_json(conn, {"type": "info", "msg": f"Đã chọn. Chờ người chơi khác... ({len(room.choices)}/{len(room.players)})"})

                    if len(room.choices) < len(room.players):
                        room.broadcast({"type": "info", "msg": f"{name} đã chọn ({len(room.choices)}/{len(room.players)})."})
                        continue

                    # ==== TÍNH VÒNG ====
                    room.round_count += 1
                    names = [n for _, n in room.players]
                    if len(names) == 2:
                        p1, p2 = names[0], names[1]
                        m1 = room.choices.get(p1)
                        m2 = room.choices.get(p2)

                        result1 = decide(m1, m2)
                        result2 = decide(m2, m1)

                        if result1 == "thắng":
                            room.scores[p1] += 1
                        if result2 == "thắng":
                            room.scores[p2] += 1

                        payload = {
                            "type": "round_result",
                            "room": room.name,
                            "rounds": [
                                {"player": p1, "move": m1, "result": result1},
                                {"player": p2, "move": m2, "result": result2},
                            ],
                            "scores": room.scores,
                            "round_number": room.round_count,
                            "max_rounds": room.max_rounds
                        }
                        room.broadcast(payload)

                    # kiểm tra vòng cuối
                    if room.max_rounds > 0 and room.round_count >= room.max_rounds:
                        if room.players:
                            max_score = max(room.scores.values())
                            winners = [n for n, sc in room.scores.items() if sc == max_score]
                            if len(winners) == len(room.players):
                                # cả 2 cùng thắng → hòa
                                msg_final = f"Phòng kết thúc sau {room.round_count} vòng. Kết quả: Hòa"
                            else:
                                msg_final = f"Phòng kết thúc sau {room.round_count} vòng. Người thắng: {', '.join(winners)}"
                        else:
                            msg_final = f"Phòng kết thúc sau {room.round_count} vòng. Không có người thắng"
                        room.broadcast({
                            "type": "game_over",
                            "msg": msg_final,
                            "scores": room.scores
                            })

                    else:
                        room.choices.clear()

    finally:
        print("Disconnect", addr)
        with clients_lock:
            clients.pop(conn, None)
        if current_room:
            handle_player_leave(current_room, name or "Một người")
            if len(current_room.players) == 0:
                rooms.pop(current_room.name, None)
        try: conn.close()
        except: pass

def main():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind((HOST, PORT))
    s.listen(100)
    print(f"Server listening on {HOST}:{PORT}")

    try:
        while True:
            conn, addr = s.accept()
            t = threading.Thread(target=handle_client, args=(conn,addr), daemon=True)
            t.start()
    except KeyboardInterrupt:
        print("Shutting down server.")
    finally:
        s.close()

if __name__ == "__main__":
    main()
