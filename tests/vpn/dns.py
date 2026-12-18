import socket
import threading

resolver = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
resolver.bind(("1.1.1.1", 53))


def answer():
    s = resolver
    s.settimeout(4)
    for n in range(2):
        r, a = s.recvfrom(1024)
        print("resolved", r[12:])
        s.sendto(
            r[:2]
            + b"\x81\x80\x00\x01\x00\x01\x00\x00\x00\x00"
            + r[12 : r.index(0, 12) + 5]
            + b"\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x1e\x00\x04"
            + socket.inet_aton("198.51.100.23"),
            a,
        )


t = threading.Thread(target=answer, daemon=True)
t.start()
for i, addr in enumerate([("127.0.0.1", 5354), ("9.9.9.9", 53)]):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    if i:
        s.bind(("192.168.50.1", 0))
    s.settimeout(4)
    q = (
        b"\xa1\x11\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00"
        + b"\x05test"
        + str(i).encode()
        + b"\x02ru\x00\x00\x01\x00\x01"
    )
    s.sendto(q, addr)
    r = s.recv(512)
    print(addr, socket.inet_ntoa(r[-4:]))
    assert r.endswith(socket.inet_aton("198.51.100.23"))
