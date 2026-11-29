Watchdog timer. All outputs are registered and change only on rising clock edges.
- Synchronous reset clears count, bark, bite and the internal armed flag.
- If enable is 0 on an edge: count, bark and armed are cleared (bite is unchanged).
- If enable is 1 and bite is 1: nothing changes (count freezes; kicks are ignored) until reset.
- If enable is 1 and bite is 0, on each edge:
  - Arming: a write (wr=1) of 0xA5 sets armed. Any other write clears armed (including the 0x5A that completes a kick). Cycles with wr=0 leave armed unchanged, so the two writes need not be in adjacent cycles.
  - Kick: a write of 0x5A while armed is 1 sets count to 0 and clears bark on that edge.
  - Otherwise (no kick): if count == timeout on this edge, bite is set and count holds; else count increments by 1. Independently, if count == (timeout >> 1) on this edge, bark is set.
  Because the checks use count *before* the edge, bark becomes 1 together with count becoming (timeout>>1)+1, and bite becomes 1 on the edge after count first equals timeout (count then stays equal to timeout).
