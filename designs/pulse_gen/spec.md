Programmable pulse generator. All outputs except busy are registered; synchronous reset returns to idle with pulse = 0, count = 0, ignored = 0.

Number clock edges from the edge E0 that accepts a trigger. With D = delay, W = width, H = holdoff sampled at E0 (later changes to the inputs have no effect on this pulse):
- A trigger (trig = 1 on an edge) is accepted only if the generator is idle before that edge and width != 0. A trigger with width == 0 while idle does nothing (not counted anywhere).
- pulse becomes 1 on edge E_D (on E0 itself when D = 0) and becomes 0 on edge E_(D+W), i.e. it is high for exactly W cycles. count (8-bit, wrapping) increments on the edge where pulse rises.
- The generator is busy from E0 until edge E_(D+W+H), where it becomes idle (when H = 0 it becomes idle on E_(D+W), the same edge pulse falls). busy = 1 whenever not idle.
- Any trigger on an edge where the generator is not idle (edges E1 .. E_(D+W+H)) is ignored and increments ignored, which saturates at 255.
