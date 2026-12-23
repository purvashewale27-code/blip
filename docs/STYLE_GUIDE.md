# Style guide

Design reference: https://getspot.live, inspected in a browser on 23 December 2026 at 1440 px and 375 px wide.
We follow its typography, spacing and flow. The name, logo, text and graphics are our own.

| Element | Measured on getspot.live | Used in BLIP |
|---|---|---|
| Main font | Athletics (commercial, not free) | **Parkinsans** (SIL Open Font License), which has the same looped "y" and "u" |
| Second font | Inter | Inter, for tables, charts and small labels |
| Background, text | `#000000`, white; muted text is white at 40-70% | Same black and white; muted text at 72% so it stays readable |
| Main colour | Orange `#ff5a1f`, black text on it | Same role: the main button and chart alarms |
| Accent colours | Yellow `#ffd84d`, teal `#5eead4`, violet `#a78bfa`, green `#86efac` | One per subject: Big Data, Hypothesis, AI/ML, ISM |
| Hero | Giant wordmark with one letter turned into a graphic, tagline, huge pill button, product scene | Giant "BLIP" whose "I" is a spike crossing a limit line; the scene is our real hourly data |
| Section heading | 63 px, weight 500, letter-spacing -0.02em, line-height 1.04; 32 px on mobile | Same |
| Card heading | 28 px, weight 500; 20 px on mobile | Same |
| Closing heading | 86 px, weight 700 | Same |
| Section padding | 112 px / 48 px; mobile 64 px / 24 px | Tighter (104 px top, 56 px bottom), to keep pages short |
| Section label | Small, spaced capitals on a curved line, in the accent colour | Same idea, showing the subject name |
| Navigation | Fixed, floating black pill, 49 px high | Same; becomes a menu on mobile |
| Buttons | Fully rounded; hero button about 576 x 122 px with a small second line | Same |
| Cards | Radius 28 px; either a thin outline on black or a solid accent with black text | Same |
| Filter pills | 48 px high; active is solid accent, inactive is white at 8% | Same |
| FAQ | 900 px column, hairlines, 28 px questions, "+" that rotates | Same |
| Motion | Lines fade up, easing `cubic-bezier(0.22, 1, 0.36, 1)`, text lights up while scrolling | Lines fade up the same way; no scroll effects, because pages are short. Switched off when the visitor asks for reduced motion |
| Mobile | One column, main button stays at the bottom | Same, but only on the home page, so it never covers data |

**Where we differ on purpose:** SPOT is one long page. Ours is split into short pages with one menu, and longer pages
use tabs, so there is little scrolling. SPOT is a marketing page and ours holds data. Tables and charts use Inter, steady
number widths and brighter text, and have no decoration behind them.
