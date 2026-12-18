import http.client
import socket
import sys


def send(ip, host):
    s = socket.create_connection(
        (ip, 8908), timeout=4, source_address=("192.168.50.1", 0)
    )
    s.sendall(
        b"GET / HTTP/1.1\r\nHost: " + host.encode() + b"\r\nConnection: close\r\n\r\n"
    )
    r = http.client.HTTPResponse(s)
    r.begin()
    return r.read().decode()


for item in sys.argv[1:]:
    ip, host, expected = item.split(",")
    try:
        seen = send(ip, host)
        actual = (
            "vpn" if seen == "127.0.0.2" else "direct" if seen == ip else "unexpected"
        )
    except (ConnectionResetError, http.client.RemoteDisconnected, TimeoutError) as e:
        actual = "blocked"
        seen = str(e)
    print(host, ip, actual, seen)
    assert actual == expected
