import socket
import threading
import sys
import json

HOST = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 9009

def send_json(sock, obj):
    try:
        data = json.dumps(obj, ensure_ascii=False) + "\n"
        sock.sendall(data.encode("utf-8"))
    except Exception:
        pass

def listen_thread(sock):
    f = sock.makefile(mode="r", encoding="utf-8", newline="\n")
    while True:
        line = f.readline()
        if not line:
            print("Đã ngắt kết nối từ server.")
            break
        try:
            msg = json.loads(line.strip())
        except Exception:
            print("Nhận dữ liệu không hợp lệ:", line)
            continue

        mtype = msg.get("type")

        if mtype == "info":
            print("[INFO]", msg.get("msg"))
        elif mtype == "error":
            print("[ERROR]", msg.get("msg"))
        elif mtype == "rooms":
            print("Danh sách phòng:")
            for r in msg.get("rooms", []):
                print(f" - {r['name']} ({r['players']} người)")
        elif mtype == "room_joined":
            print(f"ĐÃ VÀO PHÒNG: {msg.get('room')}")
            print("Danh sách người chơi:", msg.get("players"))
            print("Gõ k/b/a hoặc 2/0/5 để chọn!")
        elif mtype == "room_left":
            print(f"RỜI PHÒNG: {msg.get('room')}")
            print("Thành viên hiện tại:", msg.get("players"))
        elif mtype == "round_result":
            print(f"\n=== VÒNG {msg.get('round_number')}/{msg.get('max_rounds') or '∞'} ===")
            for r in msg.get("rounds", []):
                player = r.get("player")
                mv = r.get("move")
                res = r.get("result")
                name_vn = {"k":"kéo","b":"búa","a":"bao"}.get(mv, mv)
                print(f" - {player}: {name_vn} -> {res}")
            print("Điểm hiện tại:")
            for p, sc in msg.get("scores", {}).items():
                print(f"  {p}: {sc}")
            print("=====================\n")
        elif mtype == "game_over":
            print("\n=== PHÒNG KẾT THÚC ===")
            print(msg.get("msg"))
            print("Điểm cuối:")
            for p, sc in msg.get("scores", {}).items():
                print(f"  {p}: {sc}")
            print("======================\n")
        else:
            print("[MSG]", msg)

def main():
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.connect((HOST, PORT))
    except Exception as e:
        print("Không thể kết nối tới server:", e)
        return

    print("Đã kết nối tới", HOST, PORT)
    threading.Thread(target=listen_thread, args=(sock,), daemon=True).start()

    name = input("Nhập tên: ").strip()
    while not name:
        name = input("Nhập lại tên: ").strip()
    send_json(sock, {"type": "register", "name": name})

    print("""
========= MENU =========
[c] Create room
[j] Join room
[l] Leave room
[q] Quit
========================
Khi đang trong phòng: gõ k/b/a hoặc 2/0/5 để chơi.
""")

    try:
        while True:
            cmd = input("> ").strip().lower()
            if not cmd:
                continue
            if cmd == "c":
                room = input("Tên phòng tạo: ").strip()
                rounds_input = input("Số vòng (0 = vô hạn): ").strip()
                try:
                    rounds = int(rounds_input)
                    if rounds < 0: rounds = 0
                except:
                    rounds = 0
                send_json(sock, {"type": "create_room", "room": room, "rounds": rounds})
            elif cmd == "j":
                room = input("Tên phòng muốn vào: ").strip()
                send_json(sock, {"type": "join_room", "room": room})
            elif cmd == "l":
                send_json(sock, {"type": "leave"})
            elif cmd == "q":
                break
            else:
                move = cmd.lower()
                if move in ("k","b","a","2","0","5"):
                    send_json(sock, {"type": "choice", "move": move})
                else:
                    print("Phím không hợp lệ!")
    except KeyboardInterrupt:
        pass
    finally:
        try: sock.close()
        except: pass
        print("Client đã thoát.")

if __name__ == "__main__":
    main()
