PWM generator. A free-running 4-bit counter (sync reset to 0) increments every clock. out = 1 while counter < duty, so duty=0 is always off and the high time is duty cycles out of 16.
