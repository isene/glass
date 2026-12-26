#!/bin/bash
# v0.3.111: on Xorg every glass window was empty. One CreateGC had two
# values and one bit in its mask; frame let it pass, Xorg answers
# BadLength. glass then took that error for the reply to its next startup
# request, so each later reply was one behind and RENDER got opcode 0.
# Xvfb checks requests the way Xorg does: a glass on it must log no X
# error. Skipped where Xvfb is not installed.
. "$LIB"
if ! command -v Xvfb >/dev/null; then
    ok "skipped: no Xvfb here to check requests the way Xorg does"
    exit 0
fi
P=$((${DISPLAY#:} + 60)); while [ -e /tmp/.X11-unix/X$P ]; do P=$((P + 1)); done
Xvfb :$P -screen 0 800x600x24 >/dev/null 2>&1 &
x=$!
for _ in {1..30}; do [ -S /tmp/.X11-unix/X$P ] && break; sleep 0.1; done
log=$RESULT.strict
DISPLAY=:$P "$GLASS" -e /bin/sh -c 'echo text; sleep 1' >"$log" 2>&1 &
g=$!
for _ in {1..30}; do kill -0 $g 2>/dev/null || break; sleep 0.1; done
kill $g 2>/dev/null
kill $x 2>/dev/null
n=0
while IFS= read -r l; do [[ $l == *"x11 err"* ]] && n=$((n + 1)); done < "$log"
is "a server that checks every request refused none of glass's" "$n" 0
