#!/usr/bin/env python3
"""Refuse a downloaded program built for another processor.

usage: check_binary_arch.py FILE
Exit 0 when FILE is not a Linux program (ELF), or is one for this
machine's processor; exit 1, with a message, when it is a program for a
different processor (an ARM build on an x86_64 box, say).
BUA_ASSET_ARCH_V1: the updater runs this on a downloaded payload before
it replaces the installed file."""
import os
import sys

# ELF e_machine values (bytes 18-19, little-endian)
MACHINES = {
    b"\x3e\x00": "x86_64",
    b"\xb7\x00": "aarch64",
    b"\x28\x00": "arm",
    b"\x03\x00": "i386",
    b"\xf3\x00": "riscv64",
}
ALIASES = {"amd64": "x86_64", "arm64": "aarch64", "armv7l": "arm", "armhf": "arm", "i686": "i386"}


def this_machine():
    machine = os.uname().machine.lower()
    return ALIASES.get(machine, machine)


def main():
    with open(sys.argv[1], "rb") as fh:
        head = fh.read(20)
    if len(head) < 20 or head[:4] != b"\x7fELF":
        return 0
    built_for = MACHINES.get(head[18:20])
    if built_for is None or built_for == this_machine():
        return 0
    print(f"[BUA] The downloaded file is built for {built_for}, not this machine ({this_machine()}); not installed.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
