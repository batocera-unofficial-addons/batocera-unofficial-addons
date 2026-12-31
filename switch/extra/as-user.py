#!/usr/bin/env python3
"""Runs a program as an ordinary user to its own eyes: as user 1000 in a user
namespace of its own, which is root (the user Batocera runs everything as)
outside it, so it keeps root's access to files, the GPU and the pads.

Ryujinx refuses to start as root ("not intended to be run as administrator").
  as-user.py <program> [args...]
"""
import os
import sys

uid, gid = os.getuid(), os.getgid()
os.unshare(os.CLONE_NEWUSER)
with open("/proc/self/setgroups", "w") as f:
    f.write("deny")
with open("/proc/self/uid_map", "w") as f:
    f.write(f"1000 {uid} 1")
with open("/proc/self/gid_map", "w") as f:
    f.write(f"1000 {gid} 1")
os.execvp(sys.argv[1], sys.argv[1:])
