"""Inspect a downloaded RD28 GitHub Actions artifact on Linux with squashfs-tools."""

import hashlib
import pathlib
import re
import subprocess
import sys
import tarfile
import tempfile


def exactly(root, pattern):
    hits = list(root.glob(pattern))
    assert len(hits) == 1, (pattern, hits)
    return hits[0]


def check(root):
    packages = exactly(root, "*-nss3.manifest")
    entries = [x.split()[0] for x in packages.read_text().splitlines() if x.strip()]
    themes = [p for p in entries if p.startswith("luci-theme-")]
    assert themes == ["luci-theme-bootstrap"], themes
    forbidden = re.compile(
        r"wireguard|geosite|geoip|^kmod-qca-nss-ecm$|^luci-i18n-.+-es$|^iperf3$|^ethtool$|^argon"
    )
    unwanted = [p for p in entries if forbidden.search(p)]
    assert not unwanted, unwanted
    for p in (
        "sing-box",
        "luci",
        "luci-ssl",
        "firewall4",
        "kmod-tun",
        "kmod-inet-diag",
    ):
        assert p in entries, p
    hashes = {}
    for line in exactly(root, "sha256sums-nss3.txt").read_text().splitlines():
        digest, name = line.split()
        assert name == pathlib.Path(name).name
        hashes[name] = digest
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == digest, name
    files = [
        exactly(root, "*-nss3-" + suffix)
        for suffix in (
            "initramfs-factory.ubi",
            "squashfs-factory.ubi",
            "squashfs-sysupgrade.bin",
            "initramfs-uImage.itb",
        )
    ]
    assert all(f.name in hashes for f in [*files, packages])
    for f in files:
        print(f.name, f.stat().st_size)
        if f.suffix == ".ubi":
            assert f.stat().st_size < 30 * 1024 * 1024
            assert f.read_bytes()[:4] == b"UBI#"
    with tempfile.TemporaryDirectory() as work:
        image = pathlib.Path(work) / "root.squashfs"
        with tarfile.open(files[2], "r:") as tar:
            members = [m for m in tar if m.name.endswith("/root") and m.isfile()]
            assert len(members) == 1
            image.write_bytes(tar.extractfile(members[0]).read())
        listing = subprocess.check_output(["unsquashfs", "-l", image], text=True)
        assert not re.search(
            r"(?im)/(?:geoip|geosite)(?:[-_.].*)?\.(?:dat|mmdb|db|mrs|srs|json)$|/wireguard\.ko|/wg-quick$|/wg$|/[^/]+\.es\.lmo$",
            listing,
        )
        for line in listing.splitlines():
            if "/www/luci-static/" in line:
                # Bootstrap light/dark are symbolic links to the same theme.
                assert line.split("/www/luci-static/")[1].split("/")[0] in {
                    "resources",
                    "bootstrap",
                    "bootstrap-dark",
                    "bootstrap-light",
                }, line
        src = pathlib.Path(__file__).resolve().parents[2] / "files"
        for name in (
            "usr/share/rd28-vpn/ru.srs",
            "usr/share/rd28-vpn/sites.srs",
            "usr/share/rd28-vpn/sites.json",
            "usr/share/rd28-vpn/defaults.json",
            "usr/libexec/rpcd/rd28.vpn",
            "etc/init.d/rd28-vpn",
            "etc/uci-defaults/99-rd28-v4",
            "www/luci-static/resources/view/rd28/vpn.js",
            "usr/share/rpcd/acl.d/rd28-vpn.json",
            "usr/share/luci/menu.d/rd28-vpn.json",
        ):
            assert (
                subprocess.check_output(["unsquashfs", "-cat", image, name])
                == (src / name).read_bytes()
            ), name
        assert "/etc/rd28-vpn/state.json" not in listing
    print("Checksums, package list, routing data and files verified.")


if __name__ == "__main__":
    check(pathlib.Path(sys.argv[1]))
