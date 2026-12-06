#!/usr/bin/env python3
"""xinject.py DISPLAY_IN DISPLAY_OUT REPORT: an X proxy for one client.

It listens as display DISPLAY_IN, passes everything on to DISPLAY_OUT, and
slips one ClientMessage event in front of the client's first InternAtom
reply. A client that takes the first packet it reads as its reply is then
one reply behind for the rest of its start. When the client hangs up, it
writes to REPORT the RENDER opcode the server gave, and how many requests
the client sent with opcode 0 and with the RENDER opcode.
"""
import os
import select
import socket
import struct
import sys

din, dout, report = sys.argv[1], sys.argv[2], sys.argv[3]
path_in = f"/tmp/.X11-unix/X{din}"
lsock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
lsock.bind(path_in)
lsock.listen(1)
lsock.settimeout(10)
try:
    cli, _ = lsock.accept()
finally:
    lsock.close()
    os.unlink(path_in)
srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
srv.connect(f"/tmp/.X11-unix/X{dout}")

seq = 0  # requests the client has sent
opcode_of = {}  # sequence number (16 bits) -> request opcode
render_query = None  # sequence number of QueryExtension "RENDER"
render_major = 0
zero_ops = render_ops = 0
injected = False
cbuf = sbuf = b""
setup_sent = setup_back = False


def requests(buf: bytes) -> bytes:
    """Note each whole request from the client; return what is left."""
    global seq, render_query, zero_ops, render_ops
    while len(buf) >= 4:
        n = struct.unpack_from("<H", buf, 2)[0] * 4
        if n == 0:  # BIG-REQUESTS: the length is in the next 4 bytes
            if len(buf) < 8:
                break
            n = struct.unpack_from("<I", buf, 4)[0] * 4
        if len(buf) < n:
            break
        op = buf[0]
        seq += 1
        opcode_of[seq & 0xFFFF] = op
        if op == 0:
            zero_ops += 1
        elif render_major and op == render_major:
            render_ops += 1
        if op == 98:  # QueryExtension
            ln = struct.unpack_from("<H", buf, 4)[0]
            if buf[8 : 8 + ln] == b"RENDER":
                render_query = seq & 0xFFFF
        buf = buf[n:]
    return buf


def replies(buf: bytes) -> tuple[bytes, bytes]:
    """Split whole packets from the server; return (to send, left over)."""
    global render_major, injected
    out = b""
    while len(buf) >= 32:
        n = 32
        if buf[0] == 1:
            n += struct.unpack_from("<I", buf, 4)[0] * 4
        if len(buf) < n:
            break
        if buf[0] == 1:
            s = struct.unpack_from("<H", buf, 2)[0]
            if not injected and opcode_of.get(s) == 16:
                # ClientMessage, sent by SendEvent (0x80), format 32
                out += struct.pack("<BBHII20x", 33 | 0x80, 32, s, 0, 0)
                injected = True
            if s == render_query and buf[8]:
                render_major = buf[9]
        out += buf[:n]
        buf = buf[n:]
    return out, buf


while True:
    r, _, _ = select.select([cli, srv], [], [], 10)
    if not r:
        break
    if cli in r:
        d = cli.recv(65536)
        if not d:
            break
        srv.sendall(d)
        cbuf += d
        if not setup_sent and len(cbuf) >= 12:
            an, ad = struct.unpack_from("<HH", cbuf, 6)
            n = 12 + (an + 3) // 4 * 4 + (ad + 3) // 4 * 4
            if len(cbuf) >= n:
                cbuf, setup_sent = cbuf[n:], True
        if setup_sent:
            cbuf = requests(cbuf)
    if srv in r:
        d = srv.recv(65536)
        if not d:
            break
        sbuf += d
        if not setup_back:
            if len(sbuf) < 8:
                continue
            n = 8 + struct.unpack_from("<H", sbuf, 6)[0] * 4
            if len(sbuf) < n:
                continue
            cli.sendall(sbuf[:n])
            sbuf, setup_back = sbuf[n:], True
        out, sbuf = replies(sbuf)
        if out:
            cli.sendall(out)

with open(report, "w") as f:
    f.write(f"{int(injected)} {render_major} {zero_ops} {render_ops}\n")
