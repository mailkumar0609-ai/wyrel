Frame synchroniser. All outputs are registered; synchronous reset clears locked, frame_start, good, bad and an internal 7-bit cycle counter cnt.

cnt counts edges since the last frame restart: on each edge it increments by 1 unless a rule below sets it to 0. Let P = period. On each edge, using the values before the edge:
- ontime = sync AND P-1 <= cnt <= P+1 (computed as cnt+1 >= P and cnt <= P+1).
- early  = sync AND NOT ontime.
- timeout = NOT sync AND cnt == P+1.
frame_start defaults to 0 every edge.

When unlocked:
- ontime: cnt = 0. If good == 2: locked = 1, good = 0, bad = 0, frame_start = 1. Otherwise good = good + 1.
- early or timeout: cnt = 0, good = 0.
- otherwise cnt increments.
When locked:
- ontime: cnt = 0, bad = 0, frame_start = 1.
- timeout (a missed sync): cnt = 0. If bad == 1: locked = 0, bad = 0 (no frame_start). Otherwise bad = bad + 1 and frame_start = 1 (flywheel frame).
- early syncs are ignored (cnt just increments), as are all other edges.
So lock needs 3 consecutive on-time syncs, and lock is lost on the second consecutive missed sync.
