#!/usr/bin/env python3
"""Draw a simple, repeatable CoolerCheck mark as a transparent 256px PNG."""

from PIL import Image, ImageDraw


SIZE = 256
SCALE = 3
OUT = Image.new("RGBA", (SIZE * SCALE, SIZE * SCALE), (0, 0, 0, 0))
D = ImageDraw.Draw(OUT)


def xy(points):
    return [(round(x * SCALE), round(y * SCALE)) for x, y in points]


# A compact flat palette: deep teal housing, pale glass, and bright green tick.
navy = "#123B4A"
teal = "#168C91"
ice = "#DDF4F1"
white = "#FFFFFF"
lime = "#72D572"

# Rounded outer cooler cabinet.
D.rounded_rectangle((48*SCALE, 20*SCALE, 208*SCALE, 236*SCALE),
                    radius=22*SCALE, fill=navy)
D.rounded_rectangle((58*SCALE, 30*SCALE, 198*SCALE, 226*SCALE),
                    radius=16*SCALE, fill=teal)

# Top header and small brand badge.
D.rounded_rectangle((70*SCALE, 42*SCALE, 186*SCALE, 72*SCALE),
                    radius=8*SCALE, fill=white)
D.rounded_rectangle((82*SCALE, 51*SCALE, 139*SCALE, 63*SCALE),
                    radius=6*SCALE, fill=navy)
D.ellipse((151*SCALE, 50*SCALE, 166*SCALE, 65*SCALE), fill=lime)

# Glass door and interior shelves.
D.rounded_rectangle((70*SCALE, 82*SCALE, 186*SCALE, 202*SCALE),
                    radius=8*SCALE, fill=ice)
D.rounded_rectangle((174*SCALE, 93*SCALE, 179*SCALE, 169*SCALE),
                    radius=2*SCALE, fill=teal)
D.rounded_rectangle((80*SCALE, 122*SCALE, 168*SCALE, 127*SCALE),
                    radius=2*SCALE, fill=teal)
D.rounded_rectangle((80*SCALE, 163*SCALE, 168*SCALE, 168*SCALE),
                    radius=2*SCALE, fill=teal)

# Three stylized drink bottles behind the glass, each with a colored label.
for x, body in ((91, "#E95A50"), (119, "#F4B942"), (147, "#4AA7D8")):
    D.rounded_rectangle((x*SCALE, 94*SCALE, (x+17)*SCALE, 119*SCALE),
                        radius=5*SCALE, fill=body)
    D.rounded_rectangle(((x+5)*SCALE, 89*SCALE, (x+12)*SCALE, 96*SCALE),
                        radius=2*SCALE, fill=body)
    D.rounded_rectangle(((x+3)*SCALE, 103*SCALE, (x+14)*SCALE, 110*SCALE),
                        radius=2*SCALE, fill=white)
for x, body in ((91, "#4AA7D8"), (119, "#E95A50"), (147, "#F4B942")):
    D.rounded_rectangle((x*SCALE, 135*SCALE, (x+17)*SCALE, 160*SCALE),
                        radius=5*SCALE, fill=body)
    D.rounded_rectangle(((x+5)*SCALE, 130*SCALE, (x+12)*SCALE, 137*SCALE),
                        radius=2*SCALE, fill=body)
    D.rounded_rectangle(((x+3)*SCALE, 144*SCALE, (x+14)*SCALE, 151*SCALE),
                        radius=2*SCALE, fill=white)

# Kick plate and feet.
D.rounded_rectangle((79*SCALE, 210*SCALE, 177*SCALE, 218*SCALE),
                    radius=3*SCALE, fill=navy)
D.rounded_rectangle((69*SCALE, 230*SCALE, 98*SCALE, 239*SCALE),
                    radius=4*SCALE, fill=navy)
D.rounded_rectangle((158*SCALE, 230*SCALE, 187*SCALE, 239*SCALE),
                    radius=4*SCALE, fill=navy)

# Floating check badge overlaps the cabinet at lower right.
D.ellipse((151*SCALE, 153*SCALE, 235*SCALE, 237*SCALE),
          fill=white, outline=navy, width=5*SCALE)
D.ellipse((158*SCALE, 160*SCALE, 228*SCALE, 230*SCALE), fill=lime)
D.line(xy([(174, 195), (188, 209), (213, 181)]),
       fill=white, width=10*SCALE, joint="curve")

OUT.resize((SIZE, SIZE), Image.Resampling.LANCZOS).save(
    "logo.png", format="PNG", optimize=True
)
