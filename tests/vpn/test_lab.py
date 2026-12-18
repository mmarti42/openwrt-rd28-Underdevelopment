"""Run with Python 3 and Docker Linux containers. No router, public listener or real server needed."""

import json
import subprocess as sp
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path

HERE = Path(__file__).resolve().parent
PORT = HERE.parents[1]
ROOTFS = "openwrt/rootfs:x86-64-25.12.6"
BOX = "ghcr.io/sagernet/sing-box:v1.14.0"


def docker(*args):
    return sp.check_output(
        ["docker", *args], text=True, encoding="utf8", timeout=180
    ).strip()


def eventually(test):
    for _ in range(20):
        if test():
            return
        time.sleep(0.5)
    raise AssertionError("test service did not start")


def lab(stack):
    def container(*args):
        cid = docker(*args).splitlines()[-1]
        assert len(cid) == 64 and int(cid, 16)
        stack.callback(docker, "rm", "-f", cid)
        return cid

    image = container("create", BOX, "version")
    root = container(
        "run",
        "-d",
        "--network",
        "none",
        "--cap-add",
        "NET_ADMIN",
        "--device",
        "/dev/net/tun",
        ROOTFS,
        "sleep",
        "600",
    )
    peer = container(
        "run",
        "-d",
        "--network",
        "container:" + root,
        "python:3.13-alpine",
        "sleep",
        "600",
    )
    with tempfile.TemporaryDirectory() as tmp:
        exe = str(Path(tmp) / "sing-box")
        docker("cp", image + ":/usr/local/bin/sing-box", exe)
        for cid in (root, peer):
            docker("cp", exe, cid + ":/usr/bin/sing-box")
            docker("exec", cid, "chmod", "755", "/usr/bin/sing-box")

    def cmd(*args):
        return docker("exec", root, *args)

    def sh(line):
        return cmd("sh", "-ec", line)

    def rpc(method, **params):
        return json.loads(cmd("ubus", "call", "rd28.vpn", method, json.dumps(params)))

    for path in (
        "usr/share/rd28-vpn",
        "usr/libexec/rpcd",
        "usr/share/rpcd/acl.d/rd28-vpn.json",
        "etc/init.d/rd28-vpn",
        "etc/uci-defaults/99-rd28-v4",
    ):
        docker("cp", str(PORT / "files" / path), root + ":/" + path)
    sh("""mkdir -p /var/lock /var/run/ubus /tmp/sysinfo
        echo xiaomi,rd28 >/tmp/sysinfo/board_name
        chmod 755 /usr/libexec/rpcd/rd28.vpn /etc/init.d/rd28-vpn
        ip link add test0 type dummy
        ip link add br-lan type dummy
        ip link set test0 up
        ip link set br-lan up
        ip addr add 192.168.50.1/24 dev br-lan
        for ip in 198.51.100.23 2.16.20.1 10.77.88.10 1.1.1.1; do
            ip addr add "$ip/32" dev test0
        done
        ip route add default dev test0
        # The lab uses a standalone binary. Exercise the package init disable too.
        printf '#!/bin/sh /etc/rc.common\\nSTART=99\\n' > /etc/init.d/sing-box
        chmod 755 /etc/init.d/sing-box
        /etc/init.d/sing-box enable
        sh /etc/uci-defaults/99-rd28-v4
        test ! -e /etc/rc.d/S99sing-box
        test -x /etc/rc.d/S95rd28-vpn""")
    for args in (["/sbin/ubusd"], ["/sbin/procd", "-S"], ["/sbin/rpcd", "-f"]):
        docker("exec", "-d", root, *args)
        time.sleep(0.6)
    assert "rd28.vpn" in cmd("ubus", "list")
    fw = sh("fw4 print")
    assert fw.index("Deny direct LAN to WAN") < fw.index("Accept lan to wan forwarding")
    assert 'oifname "rdvpn0" counter accept' in fw
    sh("/etc/init.d/rd28-vpn start")
    eventually(lambda: rpc("status")["running"])
    s = rpc("status")
    assert not s["enabled"] and not s["servers"]

    def edit(op, **params):
        nonlocal s
        s = rpc("change", revision=s["revision"], op=op, **params)
        assert "error" not in s, s.get("error")
        assert "uuid" not in json.dumps(s) and "vless://" not in json.dumps(s)
        eventually(lambda: rpc("status")["running"])

    for name in ("peer.py", "tuncheck.py", "dns.py"):
        docker("cp", str(HERE / name), peer + ":/tmp/" + name)
    docker("exec", "-d", peer, "python", "/tmp/peer.py")
    eventually(
        lambda: docker("exec", peer, "sh", "-c", "test ! -s /tmp/public || echo ok")
    )
    uri = docker("exec", peer, "cat", "/tmp/public")
    assert "error" in rpc("change", op="add", revision=0, value="vless://malformed")
    assert "error" in rpc("change", op="on", revision=0)
    edit("add", value=uri)
    assert "error" in rpc("change", op="reset", revision=0)
    edit("add", value=uri.replace("Loopback", "Second"))
    edit("select", id=s["servers"][1]["id"])
    edit("delete", id=s["servers"][0]["id"])
    edit("on")
    assert "error" in rpc(
        "change", op="delete", id=s["selected"], revision=s["revision"]
    )
    assert "error" in rpc(
        "change",
        op="rule",
        value="https://invalid/",
        route="direct",
        revision=s["revision"],
    )
    edit("exclude", value="remanga.org", route="vpn")
    assert s["changes"][0]["route"] == "vpn"
    edit("remove", value="remanga.org")
    assert not s["changes"]
    edit("rule", value="force.ru", route="vpn")
    edit("rule", value="*.Direct.Example.", route="direct")
    assert s["changes"][0]["domain"] == "direct.example"
    assert "dev rdvpn0" in sh("ip route get 8.8.8.8 from 192.168.50.8 iif br-lan")
    assert "dev test0" in sh("ip route get 8.8.8.8")
    # All endpoints are dummy addresses inside this isolated network. Force only
    # the simulated client's source through the TUN before local IP delivery.
    sh("""ip rule add pref 40 lookup local
        ip rule del pref 0 lookup local
        ip rule add pref 10 from 192.168.50.1/32 lookup 82""")

    def probe(*cases):
        sh("ip route replace default dev rdvpn0 table 82")
        print(docker("exec", peer, "python", "-u", "/tmp/tuncheck.py", *cases))

    probe(
        "198.51.100.23,unlisted.example,vpn",
        "198.51.100.23,remanga.org,direct",
        "198.51.100.23,cdn.reimg2.org,direct",
        "198.51.100.23,www.yandex.com,direct",
        "198.51.100.23,some.ru,direct",
        "2.16.20.1,foreign.example,direct",
        "10.77.88.10,lan.example,direct",
        "2.16.20.1,force.ru,vpn",
        "198.51.100.23,images.direct.example,direct",
    )
    print(docker("exec", peer, "python", "-u", "/tmp/dns.py"))
    docker("exec", peer, "sh", "-ec", 'kill -TERM "$(cat /tmp/vless.pid)"')
    time.sleep(0.5)
    probe(
        "198.51.100.23,unlisted.example,blocked",
        "2.16.20.1,force.ru,blocked",
        "198.51.100.23,remanga.org,direct",
        "2.16.20.1,other.test,direct",
    )
    edit("reset")
    assert not s["changes"] and s["servers"][0]["label"] == "Second" and s["enabled"]
    probe("2.16.20.1,force.ru,direct", "198.51.100.23,images.direct.example,blocked")
    edit("off")
    probe("198.51.100.23,unlisted.example,direct")
    sh("/etc/init.d/rd28-vpn restart")
    eventually(lambda: rpc("status")["running"])
    assert rpc("status")["selected"] == s["selected"]
    assert sh("ls -l /etc/rd28-vpn/state.json").split()[0] == "-rw-------"
    print("RD28 lab passed")


if __name__ == "__main__":
    with ExitStack() as stack:
        lab(stack)
