# Countdown to the next check — design

**Why.** Igor wants to see in the open menu when the numbers will refresh. The
menu shows latencies that are up to 2 s old, with nothing saying how fresh they are.

**What.** The top line of the menu is `↻ 1.734 с` (`↻ 1.734 s` in English). It
counts down to the next check, with milliseconds, and shows `↻ …` while a check
is running. Grey, digits monospaced so the line does not jitter. It updates
20 times a second only while the menu is open.

**Approaches.**
- *Counter in the menu* (picked): visible when you look, costs nothing when
  the menu is closed.
- *Digits next to the icon in the menu bar*: always visible, but the icon gets
  wider and redraws 20 times a second around the clock. Rejected.
- *Time since the last check* instead of a countdown: rejected in favour of the
  countdown Igor asked for ("убывающее"), short text ("лаконично").

**Decided along the way.**
- The cycle timer moves to the common run loop modes. Today it does not fire
  while the menu is open, so checks pause and a countdown would freeze at 0.
- Fresh results replace only the top of the open menu (counter, headlines,
  rows). The action items stay the same objects, so a hovered item or the open
  language submenu does not close every 2 s. A language switch rebuilds the
  whole menu; the click closes the menu anyway.

**Non-goals.** No setting to hide the counter; the report and the CLI do not
get it.
