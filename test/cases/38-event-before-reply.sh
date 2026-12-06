#!/bin/bash
# v0.3.110: glass took the first packet it read as the reply to each of
# its startup requests. An event that came first (a ClientMessage sent
# to its new window) put every later reply one behind, so RENDER got
# opcode 0 and no text was drawn. xinject.py slips an event in front of
# the first InternAtom reply; a second glass behind it must still use
# RENDER, and never send opcode 0.
. "$LIB"
D=${DISPLAY#:}
P=$((D + 40)); while [ -e /tmp/.X11-unix/X$P ]; do P=$((P + 1)); done
rep=$RESULT.inject
python3 "${LIB%/*}/xinject.py" $P $D "$rep" &
px=$!
for _ in {1..30}; do [ -S /tmp/.X11-unix/X$P ] && break; sleep 0.1; done
DISPLAY=:$P "$GLASS" -e /bin/true &
g=$!
for _ in {1..30}; do kill -0 $g 2>/dev/null || break; sleep 0.1; done
kill $g 2>/dev/null
wait $px
read -r inj major zero render < "$rep"
is "an event came before glass's first InternAtom reply" "$inj" 1
is "glass sent no request with opcode 0" "$zero" 0
if [ "${major:-0}" -gt 0 ] && [ "${render:-0}" -gt 0 ]; then
    ok "glass used the RENDER opcode the server gave ($major)"
else
    bad "glass never used the RENDER opcode $major"
fi
