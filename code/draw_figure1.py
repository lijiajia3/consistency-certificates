#!/usr/bin/env python3
"""Draw Figure 1 as editable SVG and export a vector PDF and a 600 dpi PNG.

Run python3 draw_figure1.py. Select an Inkscape executable with --inkscape
if it is outside PATH. Use --svg-only to generate just the editable source.
"""
from __future__ import annotations

import argparse
import math
import os
from pathlib import Path
import shutil
import subprocess
import xml.etree.ElementTree as ET


WIDTH, HEIGHT = 1400, 710
WIDTH_MM = 180
DPI = 600
WHITE = "#FFFFFF"
STEEL, STEEL_PALE = "#2A5C8A", "#F2F6FA"
CLAY, CLAY_PALE = "#C46A2B", "#FDF5EE"
TEAL, TEAL_PALE = "#1D7A74", "#EFF8F7"
SLATE, SECONDARY, BORDER = "#1E293B", "#475569", "#CBD5E1"
FONT = "Arial, Helvetica, DejaVu Sans, sans-serif"
SVG = "http://www.w3.org/2000/svg"
INKSCAPE = "http://www.inkscape.org/namespaces/inkscape"
ET.register_namespace("inkscape", INKSCAPE)

TRIPLES = (
    ("Olympics", "MISC", "located-in", "Mediaș", "LOC"),
    ("medal", "MISC", "capital-of", "China", "LOC"),
    ("IOC", "ORG", "date-of-birth", "1894", "TIME"),
)


def add(parent, tag, content=None, **attrs):
    node = ET.SubElement(
        parent, tag,
        {key.replace("_", "-"): str(value) for key, value in attrs.items()},
    )
    node.text = content
    return node


def layer(parent, identifier, label):
    node = add(parent, "g", id=identifier)
    node.set(f"{{{INKSCAPE}}}groupmode", "layer")
    node.set(f"{{{INKSCAPE}}}label", label)
    return node


def rect(parent, x, y, width, height, fill, radius=0, **attrs):
    return add(
        parent, "rect", x=x, y=y, width=width, height=height, rx=radius,
        fill=fill, **attrs,
    )


def path(parent, d, fill="none", **attrs):
    return add(parent, "path", d=d, fill=fill, **attrs)


def line(parent, x1, y1, x2, y2, color, width=1, **attrs):
    return add(
        parent, "line", x1=x1, y1=y1, x2=x2, y2=y2, stroke=color,
        stroke_width=width, stroke_linecap="round", **attrs,
    )


def circle(parent, x, y, radius, fill, **attrs):
    return add(parent, "circle", cx=x, cy=y, r=radius, fill=fill, **attrs)


def label(parent, x, y, content, size, *, color=SLATE, weight=400, anchor="start",
          italic=False, spacing=None):
    attrs = {
        "x": x, "y": y, "font_size": size, "font_weight": weight,
        "fill": color, "text_anchor": anchor,
    }
    if italic:
        attrs["font_style"] = "italic"
    if spacing is not None:
        attrs["letter_spacing"] = spacing
    return add(parent, "text", content, **attrs)


def grad(defs, identifier, stops, *, x2="0%", y2="100%"):
    element = add(defs, "linearGradient", id=identifier, x1="0%", y1="0%", x2=x2, y2=y2)
    for offset, color in stops:
        add(element, "stop", offset=offset, stop_color=color)


def gradient(identifier):
    return f"url(#{identifier})"


def define_materials(root):
    defs = add(root, "defs")
    grad(defs, "deck", (("0%", "#F5F8FB"), ("100%", WHITE)))
    grad(defs, "field", (("0%", "#F7F9FC"), ("66%", WHITE)))
    grad(defs, "sheet", (("0%", WHITE), ("100%", "#E8EFF6")), x2="85%")
    grad(defs, "certificate", (("0%", CLAY_PALE), ("100%", "#F7E7D9")), x2="95%")


def arrow(parent, x1, x2, y, *, color=STEEL, width=2.6, head=10):
    line(parent, x1, y, x2 - head + 2, y, color, width)
    path(parent, f"M {x2 - head},{y - head / 2} L {x2},{y} L {x2 - head},{y + head / 2} Z",
         color)


def depth_offset(depth):
    """Project the depth axis up and right across every solid."""
    return depth, -.6 * depth


def point(x, y):
    return f"{x:.3f},{y:.3f}"


def prism(parent, x, y, width, height, depth, *, front, top, right, edge):
    dx, dy = depth_offset(depth)
    x2, y2 = x + width, y + height
    edges = {"stroke": edge, "stroke_width": "1.25", "stroke_linejoin": "round"}
    path(parent, f"M {point(x, y)} L {point(x + dx, y + dy)} "
         f"L {point(x2 + dx, y + dy)} L {point(x2, y)} Z", top, **edges)
    path(parent, f"M {point(x2, y)} L {point(x2 + dx, y + dy)} "
         f"L {point(x2 + dx, y2 + dy)} L {point(x2, y2)} Z", right, **edges)
    rect(parent, x, y, width, height, front, stroke=edge, stroke_width=1.25)


def draw_document(parent):
    """Layer folded paper above a low support on the shared oblique axis."""
    prism(parent, 55, 190, 105, 5, 12, front="#C2D1DF", top="#EAF1F7",
          right="#A9BECF", edge="#B6CADD")
    paper = add(parent, "g", transform="translate(0 -24)")
    rect(paper, 68, 113, 69, 95, "#CAD9E7", 4, stroke="#8DA9C2", stroke_width="1.2",
         transform="rotate(-10 102 160)")
    rect(paper, 79, 109, 69, 100, "#E0EAF3", 4, stroke="#8DA9C2", stroke_width="1.2",
         transform="rotate(7 113 160)")
    path(paper, "M 83,108 H 127 L 149,130 V 206 Q 149,211 144,211 H 83 Q 78,211 78,206"
         " V 113 Q 78,108 83,108 Z", gradient("sheet"), stroke=STEEL,
         stroke_width="1.55", stroke_linejoin="round")
    path(paper, "M 127,108 V 125 Q 127,130 132,130 H 149 Z", "#D1E0EC",
         stroke=STEEL, stroke_width="1.3", stroke_linejoin="round")
    for y, length in ((139, 24), (151, 43), (162, 42), (173, 36), (184, 40), (195, 27)):
        line(paper, 92, y, 92 + length, y, STEEL, 1.8,
             opacity=".74" if y == 139 else ".41")


def draw_cube(parent):
    """Place the opaque model block on a shallow support."""
    prism(parent, 466, 188, 92, 6, 31, front="#C2D1DF", top="#EAF1F7",
          right="#A9BECF", edge="#B6CADD")
    prism(parent, 477, 109, 74, 76, 26, front=SLATE, top=SECONDARY,
          right="#162130", edge="#162130")
    line(parent, 478, 109.6, 550, 109.6, WHITE, 1.1, opacity=".24")


def chip(parent, x, y, width, content, *, fill=STEEL_PALE, color=STEEL):
    rect(parent, x, y, width, 25.5, fill, 7, stroke=BORDER, stroke_width=1)
    label(parent, x + width / 2, y + 18.1, content, 16.9,
          color=color, anchor="middle")


def draw_upper(root):
    g = layer(root, "black-box-extraction", "Black-box extraction")
    rect(g, 26, 19, 1348, 176, gradient("deck"))
    label(g, 49, 50, "BLACK-BOX EXTRACTION", 26.5, weight=700, spacing="1.1")

    given = add(g, "g", id="input-document")
    draw_document(given)
    label(given, 174, 105, "Input document", 22.5, weight=700)
    label(given, 174, 141, "unlabelled text", 18.4, color=SECONDARY)
    label(given, 174, 168, "no gold annotations", 18.4, color=SECONDARY)

    model = add(g, "g", id="black-box-llm")
    draw_cube(model)
    label(model, 598, 105, "Black-box LLM", 22.5, weight=700)
    rect(model, 598, 120, 135, 28, SLATE, 3)
    label(model, 665.5, 140, "ONE DECODE", 16.4, weight=700, color=WHITE,
          anchor="middle", spacing=".42")
    label(model, 598, 174, "no logits or internals", 17.8, color=SECONDARY)

    result = add(g, "g", id="typed-extraction")
    label(result, 895, 80, "Typed extraction", 22.5, weight=700)
    label(result, 895, 111.1, "Entities:", 17.4, weight=700, color=SECONDARY)
    entities = [
        f"{name}:{kind}"
        for head, head_type, _, tail, tail_type in TRIPLES
        for name, kind in ((head, head_type), (tail, tail_type))
    ]
    entity_positions = (
        (976, 93, 130), (1112, 93, 107), (1225, 93, 107),
        (976, 125, 130), (1112, 125, 107), (1225, 125, 107),
    )
    for (x, y, width), entity in zip(entity_positions, entities):
        chip(result, x, y, width, entity)

    label(result, 895, 179.1, "Relations:", 17.4, weight=700, color=SECONDARY)
    for (x, width), (_, _, relation, _, _) in zip(((988, 86), (1085, 84), (1180, 105)), TRIPLES):
        chip(result, x, 161, width, relation, fill="#F9FBFD", color=SECONDARY)
    chip(result, 1296, 161, 34, "…", fill="#F9FBFD", color=SECONDARY)

    for start, end, word in ((369, 445, "prompt"), (792, 868, "extract")):
        label(g, (start + end) / 2, 122, word, 18, color=STEEL, weight=700, anchor="middle")
        arrow(g, start, end, 142, head=11)

    # The compact return path leaves the result at its leading edge.
    path(g, "M 922,189 V 200 Q 922,208 914,208 H 424 Q 415,208 415,217 V 230",
         stroke=STEEL, stroke_width="2.6", stroke_linecap="round")
    path(g, "M 409,228 L 415,239 L 421,228 Z", STEEL)


PANEL_X = (26, 487, 948)
PANEL_Y, PANEL_WIDTH, PANEL_HEIGHT = 239, 426, 445


def panel(root, x, identifier, heading):
    g = layer(root, identifier, heading)
    rect(g, x, PANEL_Y, PANEL_WIDTH, PANEL_HEIGHT, gradient("field"))
    label(g, x + 22, 271, heading, 23.4, weight=700, spacing=".45")
    return g


def entity_block(parent, x, y, width, name, kind):
    prism(parent, x, y, width, 57, 10, front=STEEL_PALE, top="#FAFCFE",
          right="#CBD9E6", edge="#92ADC5")
    label(parent, x + width / 2, y + 24, name, 20, weight=700, anchor="middle")
    label(parent, x + width / 2, y + 46, f"[{kind}]", 17.8, color=STEEL, anchor="middle")


def draw_type_signatures(root):
    g = panel(root, PANEL_X[0], "type-signature-check", "(a) TYPE-SIGNATURE CHECK")
    label(g, 48, 303, "Hard schema signatures are checked", 19, color=SECONDARY)
    label(g, 48, 326, "against the emitted types", 19, color=SECONDARY)
    for y, (head, head_type, relation, tail, tail_type) in zip((352, 433, 514), TRIPLES):
        entity_block(g, 48, y, 109, head, head_type)
        entity_block(g, 321, y, 109, tail, tail_type)
        arrow(g, 173, 315, y + 39.5, color=CLAY, width=2.65, head=10)
        label(g, 243.5, y + 24.5, f"× {relation}", 18.3, color=CLAY,
              weight=700, anchor="middle")
    line(g, 49, 641, 73, 641, CLAY, 2.65)
    label(g, 82, 647, "schema violation", 17.6, color=SECONDARY)
    label(g, 430, 647, "3 violated constraints", 18.4, color=CLAY,
          italic=True, anchor="end")


def volume(parent, x, y, width, height, radius, depth):
    """Draw the two exposed faces of an extruded, rounded enclosure."""
    dx, dy = depth_offset(depth)
    tilt = math.atan2(-dy, dx)
    normal_x, normal_y = math.sin(tilt), math.cos(tilt)
    corner = radius / math.sqrt(2)
    left, right, top, bottom = x + radius, x + width - radius, y + radius, y + height - radius
    front_a = (left - normal_x * radius, top - normal_y * radius)
    front_m = (right + corner, top - corner)
    front_b = (right + normal_x * radius, bottom + normal_y * radius)

    def back(p):
        return point(p[0] + dx, p[1] + dy)

    def arc(p, sweep):
        return f"A {radius},{radius} 0 0 {sweep} {p}"

    upper = " ".join((
        f"M {point(*front_a)} L {back(front_a)}",
        arc(point(left + dx, y + dy), 1), f"H {right + dx}",
        arc(back(front_m), 1), f"L {point(*front_m)}",
        arc(point(right, y), 0), f"H {left}", arc(point(*front_a), 0), "Z",
    ))
    side = " ".join((
        f"M {point(*front_m)} L {back(front_m)}",
        arc(point(x + width + dx, top + dy), 1), f"V {bottom + dy}",
        arc(back(front_b), 1), f"L {point(*front_b)}",
        arc(point(x + width, bottom), 0), f"V {top}", arc(point(*front_m), 0), "Z",
    ))
    path(parent, upper, "#FBEDDF", fill_opacity=".7", stroke=CLAY,
         stroke_opacity=".60", stroke_width="1.2", stroke_linejoin="round")
    path(parent, side, "#EED2BF", fill_opacity=".65", stroke=CLAY,
         stroke_opacity=".60", stroke_width="1.2", stroke_linejoin="round")
    rect(parent, x, y, width, height, CLAY_PALE, radius, fill_opacity=".66",
         stroke=CLAY, stroke_opacity=".62", stroke_width="1.25")


def puck(parent, x, y, radius, depth):
    """Extrude a circular face into a shallow cylinder along the shared axis."""
    dx, dy = depth_offset(depth)
    tilt = math.atan2(-dy, dx)
    tangent_x, tangent_y = radius * math.sin(tilt), radius * math.cos(tilt)
    ua = point(x - tangent_x, y - tangent_y)
    ub = point(x + tangent_x, y + tangent_y)
    va = point(x + dx - tangent_x, y + dy - tangent_y)
    vb = point(x + dx + tangent_x, y + dy + tangent_y)
    path(parent, f"M {ua} L {va} A {radius},{radius} 0 0 1 {vb} L {ub} "
         f"A {radius},{radius} 0 0 0 {ua} Z", "#EBC9B1",
         stroke=CLAY, stroke_opacity=".83", stroke_width="1.2")
    circle(parent, x, y, radius, "#FFF9F3", stroke=CLAY, stroke_opacity=".90",
           stroke_width="1.25")


def draw_hyperedge(parent, x, index, name, relation):
    """Enclose the three joined items that form one jointly inconsistent set."""
    volume(parent, x - 56, 352, 112, 235, 25, 13)
    label(parent, x, 379, name, 18.5, weight=700, anchor="middle")
    label(parent, x, 574, relation, 16.2, color=SECONDARY, anchor="middle")
    line(parent, x, 416, x, 527, CLAY, 2.4, opacity=".8")
    for y, letter in zip((416, 472, 528), "HTR"):
        puck(parent, x, y, 20, 6)
        vertex = label(parent, x, y + 6, None, 21, weight=700, anchor="middle")
        add(vertex, "tspan", letter)
        add(vertex, "tspan", str(index), font_size=14.8, dx=.7, dy=5)


def draw_packing(root):
    g = panel(root, PANEL_X[1], "hyperedge-packing", "(b) HYPEREDGE PACKING")
    label(g, 509, 303, "Each enclosure is a conflict hyperedge;", 19, color=SECONDARY)
    label(g, 509, 326, "at least one enclosed item must be wrong", 19, color=SECONDARY)
    for index, (x, (head, _, relation, _, _)) in enumerate(zip((557, 694, 831), TRIPLES), 1):
        draw_hyperedge(g, x, index, head, relation)
    path(g, "M 501,598 Q 501,607 514,607 H 687 Q 700,607 700,617"
            " Q 700,607 713,607 H 888 Q 901,607 901,598",
         stroke=STEEL, stroke_width="1.85", stroke_linecap="round")
    label(g, 700, 644, "maximum disjoint packing |M| = 3", 20.5,
          color=STEEL, anchor="middle", italic=True)
    label(g, 700, 669, "three vertex-disjoint conflict hyperedges", 17.8,
          color=SECONDARY, anchor="middle")


def property_band(parent, y, title, copy):
    rect(parent, 972, y, 378, 47, TEAL_PALE)
    path(parent, f"M 984,{y + 23} l 6,6 l 13,-15", stroke=TEAL,
         stroke_width="3.1", stroke_linecap="round", stroke_linejoin="round")
    label(parent, 1018, y + 20, title, 19.5, color=TEAL, weight=700)
    label(parent, 1018, y + 39.6, copy, 17.8, color=SECONDARY)


def draw_certificate(root):
    g = panel(root, PANEL_X[2], "certificate", "(c) CERTIFICATE")
    formula = label(g, 1161, 323, None, 28.5, color=STEEL, anchor="middle")
    add(formula, "tspan", "|M|", font_style="italic")
    add(formula, "tspan", "≤", dx="8")
    add(formula, "tspan", "#errors", dx="8")

    prism(g, 972, 358, 360, 116, 18, front=gradient("certificate"),
          top="#FFF7ED", right="#E8C3A7", edge="#B87545")
    label(g, 1152, 393, "CONDITIONAL LOWER BOUND", 17.9, weight=700,
          color=CLAY, spacing=".98", anchor="middle")
    label(g, 1152, 451, "#errors ≥ 3", 53, weight=700, color=SLATE, anchor="middle")

    for y, title, copy in (
        (501, "Conditionally sound", "under valid rules, each set has an error"),
        (555, "Gold-free", "no labels or reference output"),
        (609, "Single pass", "one deterministic decode"),
    ):
        property_band(g, y, title, copy)


def draw(filename):
    root = ET.Element("svg", {
        "xmlns": SVG, "width": f"{WIDTH_MM}mm", "height": f"{HEIGHT / WIDTH * WIDTH_MM:.8f}mm",
        "viewBox": f"0 0 {WIDTH} {HEIGHT}", "font-family": FONT,
        "role": "img", "aria-labelledby": "title description",
    })
    add(root, "title", "From black-box extraction to a conditional error lower bound", id="title")
    add(root, "desc", "Schema violations from one decode give three vertex-disjoint "
        "conflict hyperedges and certify a conditional lower bound of three errors.",
        id="description")
    define_materials(root)
    rect(root, 0, 0, WIDTH, HEIGHT, WHITE, id="page")
    draw_upper(root)
    draw_type_signatures(root)
    draw_packing(root)
    draw_certificate(root)
    arrows = layer(root, "certificate-flow", "Certificate flow arrows")
    for start, end in ((456, 483), (917, 944)):
        arrow(arrows, start, end, 452, width=2.9, head=10)
    ET.indent(root, space="  ")
    # Pretty-print the XML without introducing visible whitespace into text runs.
    for text in root.iter("text"):
        if len(text):
            text.text = None
            for span in text:
                span.tail = None
    ET.ElementTree(root).write(filename, encoding="utf-8", xml_declaration=True)


def find_inkscape(override):
    if override:
        return override
    if "INKSCAPE" in os.environ:
        return os.environ["INKSCAPE"]
    return shutil.which("inkscape") or "/Applications/Inkscape.app/Contents/MacOS/inkscape"


def export(svg, inkscape):
    output = svg.parent
    subprocess.run([
        inkscape, str(svg), "--export-area-page", "--export-text-to-path",
        f"--export-filename={output / 'figure1.pdf'}",
    ], check=True)
    subprocess.run([
        inkscape, str(svg), "--export-area-page", f"--export-dpi={DPI}",
        "--export-background=#FFFFFF", "--export-background-opacity=1",
        f"--export-filename={output / 'figure1-600dpi.png'}",
    ], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--inkscape", help="Path to the Inkscape executable")
    parser.add_argument("--svg-only", action="store_true")
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    svg = (args.output_dir / "figure1.svg").resolve()
    draw(svg)
    if not args.svg_only:
        export(svg, find_inkscape(args.inkscape))


if __name__ == "__main__":
    main()
