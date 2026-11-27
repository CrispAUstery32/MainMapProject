import csv
import io
import math
import os
import random
import sys
import threading
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlencode

import folium
from folium.plugins import MarkerCluster
from flask import Flask, Response, redirect, render_template, request, send_file, send_from_directory
from branca.element import Element
from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

BASE = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))   # works as a script and as an .exe
app = Flask(__name__, template_folder=str(BASE), static_folder=str(BASE / "static"))

APP_NAME = "Map Project"                                       # used for page titles
NAV = [("Home", "/home"), ("Map", "/map"), ("About Me", "/about")]   # links in the top bar


@app.context_processor
def inject_nav():
    return {"nav": NAV, "app_name": APP_NAME}


LAT, LON, DIST = "Latitude", "Longitude", "Distance to School (Miles)"
HOVER = ["First Name", "Last Name", "Grade Level", "GPA"]    # shown on hover over a single point
MAIN = "testData"     # name of the data passed to projectdata (the built-in sample if none)

POINT_SIZE = 7        # fixed point radius in pixels
SPLIT_AT_ZOOM = 13    # zoomed out below this level, nearby points clump; at or above it, single dots
CLUMP_RADIUS = 50     # how close (in pixels) points must be to clump
CLOSE_GRACE = 3       # seconds to wait after a page closes before the program exits

# (URL prefix, column name, label) for each Min/Max filter. Add a line to add another one.
RANGES = [("gpa", "GPA", "GPA"),
          ("dist", DIST, "Distance (miles)"),
          ("sat_total", "SAT Total", "SAT Total"),
          ("sat_math", "SAT Math", "SAT Math"),
          ("sat_read", "SAT Reading", "SAT Reading")]

# The circle drawn for a clump; hovering it shows "N students" (the title text)
CLUMP_ICON = """
function (cluster) {
  var n = cluster.getChildCount();
  return L.divIcon({
    html: '<div class="clump" title="' + n + ' students"><span>' + n + '</span></div>',
    className: 'clump-icon',
    iconSize: L.point(36, 36)
  });
}
"""

_sets = {}            # source name -> dict of columns; chosen files are added under their file name
_start, _zoom, _source = [39.85, -75.37], 10, None
_leave = None         # timer that ends the program shortly after the last page closes


def projectdata(start, data=None, zoom=10, source=None):
    """data = dict of columns. source = optional function returning fresh data on every refresh."""
    global _start, _zoom, _source
    _start, _zoom, _source = list(start), zoom, source
    _sets[MAIN] = data if data is not None else _sample()
    app.run(debug=False, use_reloader=False)


# ---------------- sample data (fictional) ----------------
SCHOOLS = {"Northside High": (39.872, -75.395),
           "Riverview High": (39.835, -75.360),
           "Eastgate Academy": (39.850, -75.330)}
FIRST = ["Maria", "James", "Aiden", "Sofia", "Liam", "Olivia", "Noah", "Emma", "Lucas", "Ava"]
LAST = ["Garcia", "Davis", "Williams", "Brown", "Johnson", "Lopez", "Miller", "Wilson", "Moore"]


def _miles(y1, x1, y2, x2):
    p = math.pi / 180
    a = (math.sin((y2 - y1) * p / 2) ** 2
         + math.cos(y1 * p) * math.cos(y2 * p) * math.sin((x2 - x1) * p / 2) ** 2)
    return 3958.8 * 2 * math.asin(math.sqrt(a))


def _sample(n=60):
    rnd = random.Random(7)
    cols = {}
    for i in range(n):
        school = rnd.choice(list(SCHOOLS))
        sy, sx = SCHOOLS[school]
        y, x = sy + rnd.uniform(-0.04, 0.04), sx + rnd.uniform(-0.05, 0.05)
        km, kr, kb = rnd.randint(900, 1600), rnd.randint(900, 1600), rnd.randint(900, 1600)
        sm, sr = rnd.randint(300, 800), rnd.randint(300, 800)
        passed = "Yes" if min(km, kr, kb) >= 1100 else "No"
        row = {
            "First Name": rnd.choice(FIRST), "Last Name": rnd.choice(LAST),
            "Grade Level": rnd.randint(9, 12), "GPA": round(rnd.uniform(1, 4), 2),
            "Keystone Math": km, "Keystone Reading": kr, "Keystone Biology": kb,
            "Passed Keystone": passed, "Act 158 Compliant (Simulated)": passed,
            "SAT Math": sm, "SAT Reading": sr, "SAT Total": sm + sr,
            "Street Address": f"Fictional Address {i + 1}", "City": "Chester", "State": "PA",
            "Postal Code": 19013, LAT: round(y, 6), LON: round(x, 6),
            DIST: round(_miles(y, x, sy, sx), 2), "Student ID": 10001 + i, "School": school,
        }
        for k, v in row.items():
            cols.setdefault(k, []).append(v)
    return cols


# ---------------- file upload (CSV) ----------------
def _auto(s):
    for conv in (int, float):
        try:
            return conv(s)
        except ValueError:
            pass
    return s


@app.route("/upload", methods=["POST"])
def upload():
    f = request.files["file"]
    rows = list(csv.DictReader(io.StringIO(f.read().decode("utf-8-sig"))))
    _sets[f.filename] = {k: [_auto(r[k]) for r in rows] for k in rows[0]}   # adds it to the list
    return redirect("/map?" + urlencode({"src": f.filename}))


# ---------------- shared by the map page and both exports ----------------
def _view(a):
    """Reads the data source and the menu state from the URL."""
    src = a.get("src", MAIN)
    if src not in _sets:               # e.g. an old tab pointing at a file from a previous run
        src = MAIN
    if src == MAIN and _source:
        _sets[MAIN] = _source()
    d = _sets[src]

    # no form submitted yet = everything on
    schools, grades = sorted(set(d["School"])), sorted(set(d["Grade Level"]))
    passed = sorted(set(d["Passed Keystone"]))
    sent = "sent" in a
    pick_schools = set(a.getlist("school")) if sent else set(schools)
    pick_grades = set(a.getlist("grade")) if sent else {str(g) for g in grades}
    pick_passed = set(a.getlist("passed")) if sent else set(passed)

    def num(name, default):
        return float(a.get(name) or default)
    bounds = {p: (num(p + "_min", "-inf"), num(p + "_max", "inf")) for p, _, _ in RANGES}

    def keep(i):
        return (all(bounds[p][0] <= d[c][i] <= bounds[p][1] for p, c, _ in RANGES)
                and d["School"][i] in pick_schools
                and str(d["Grade Level"][i]) in pick_grades
                and d["Passed Keystone"][i] in pick_passed)

    # every filter that is not at its default, as (name, description)
    changed = []
    for p, c, label in RANGES:
        lo, hi = bounds[p]
        if lo != -math.inf or hi != math.inf:
            if hi == math.inf:
                text = f"at least {lo:g}"
            elif lo == -math.inf:
                text = f"at most {hi:g}"
            else:
                text = f"{lo:g} to {hi:g}"
            changed.append((label, f"{label}: {text}"))
    for label, every, picked in (("Passed Keystone", passed, pick_passed),
                                 ("School", schools, pick_schools),
                                 ("Grade", [str(g) for g in grades], pick_grades)):
        if picked != set(every):
            chosen = [v for v in every if v in picked]
            changed.append((label, f"{label}: {', '.join(chosen) or 'none'}"))

    return SimpleNamespace(src=src, d=d, n=len(d[LAT]), sent=sent, keep=keep, changed=changed,
                           schools=schools, grades=grades, passed=passed,
                           pick_schools=pick_schools, pick_grades=pick_grades, pick_passed=pick_passed)


def _build_map(v, a):
    """Builds the folium map for the current view. Used by the map page and the HTML export."""
    d = v.d
    lat, lng = float(a.get("lat", _start[0])), float(a.get("lng", _start[1]))
    zoom = int(float(a.get("zoom", _zoom)))
    clump = ("clump" in a) if v.sent else True      # "Clump nearby points" checkbox (on at first load)

    def lines(i, cols):
        return "<br>".join(f"<b>{c}:</b> {d[c][i]}" for c in cols)

    m = folium.Map(location=[lat, lng], zoom_start=zoom, control_scale=True)
    m.get_root().header.add_child(Element(f"<title>{APP_NAME}</title>"))
    if "lat" not in a:      # first load / new data source: zoom to show all the data
        m.fit_bounds([[min(d[LAT]), min(d[LON])], [max(d[LAT]), max(d[LON])]],
                     padding_top_left=(20, 20), padding_bottom_right=(290, 20))

    layer = m                                       # where the points go
    if clump:
        layer = MarkerCluster(
            icon_create_function=CLUMP_ICON,
            options={"disableClusteringAtZoom": SPLIT_AT_ZOOM, "maxClusterRadius": CLUMP_RADIUS,
                     "showCoverageOnHover": False, "zoomToBoundsOnClick": False,
                     "spiderfyOnMaxZoom": False},
        ).add_to(m)

    shown = 0
    for i in range(v.n):
        if not v.keep(i):
            continue
        shown += 1
        folium.CircleMarker(
            location=[d[LAT][i], d[LON][i]],
            radius=POINT_SIZE, color="#000060", weight=1.5,     # dark blue points
            fill=True, fill_color="#00008b", fill_opacity=1,
            tooltip=folium.Tooltip(lines(i, HOVER), sticky=True),
            popup=folium.Popup(lines(i, d), max_width=320),     # every column, built by a loop
        ).add_to(layer)

    folium.CircleMarker(                                        # starting point: red, never clumped
        location=_start, radius=POINT_SIZE + 3, color="#990000", weight=2,
        fill=True, fill_color="#ff0000", fill_opacity=1, tooltip="Start",
    ).add_to(m)

    return SimpleNamespace(m=m, layer=layer, clump=clump, shown=shown, lat=lat, lng=lng, zoom=zoom)


# ---------------- pages ----------------
@app.route("/map")
def map_page():
    a = request.args
    v = _view(a)
    r = _build_map(v, a)

    # overlay.html rendered by Flask, then added to the folium page
    overlay = render_template(
        "overlay.html", a=a, map_name=r.m.get_name(),
        cluster_name=r.layer.get_name() if r.clump else "", clump=r.clump,
        lat=r.lat, lng=r.lng, zoom=r.zoom, sources=list(_sets), src=v.src,
        ranges=[(p, label, min(v.d[c]), max(v.d[c])) for p, c, label in RANGES],
        schools=v.schools, pick_schools=v.pick_schools, grades=v.grades, pick_grades=v.pick_grades,
        passed=v.passed, pick_passed=v.pick_passed,
        shown=r.shown, total=v.n)
    r.m.get_root().html.add_child(Element("{% raw %}" + overlay + "{% endraw %}"))
    return r.m.get_root().render()


@app.route("/")
def root():
    return redirect("/home")


@app.route("/home")
def home():
    return render_template("home.html")


@app.route("/about")
def about():
    return render_template("AboutMe.html")


# ---------------- exports ----------------
@app.route("/export/map")
def export_map():
    a = request.args
    r = _build_map(_view(a), a)
    return Response(r.m.get_root().render(), mimetype="text/html",
                    headers={"Content-Disposition": 'attachment; filename="student_map.html"'})


@app.route("/export/data")
def export_data():
    v = _view(request.args)
    d = v.d

    # Excel sheet names can't contain ":" and stop at 31 characters
    names = [name for name, _ in v.changed]
    title = ("Filters - " + ", ".join(names)) if names else "Filters - none"

    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    ws.append(["Filters applied: " + ("; ".join(text for _, text in v.changed) or "none (all students)")])
    ws.append([])
    ws.append(list(d))                                   # column names
    for i in range(v.n):
        if v.keep(i):
            ws.append([None if isinstance(d[c][i], float) and math.isnan(d[c][i]) else d[c][i] for c in d])

    for cell in ws[3]:
        cell.font = Font(bold=True)
    for k, c in enumerate(d, start=1):
        ws.column_dimensions[get_column_letter(k)].width = min(max(len(c) + 2, 10), 40)
    ws.freeze_panes = "A4"
    ws.auto_filter.ref = f"A3:{get_column_letter(len(d))}{ws.max_row}"

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(buf, as_attachment=True, download_name="students_filtered.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/template.css")
def css():
    return send_from_directory(BASE, "template.css", mimetype="text/css")


# ---------------- end the program when the window closes ----------------
@app.route("/closing", methods=["POST"])
def closing():
    global _leave
    _leave = threading.Timer(CLOSE_GRACE, os._exit, args=[0])
    _leave.start()
    return "", 204


@app.before_request
def page_still_open():
    global _leave
    if _leave:                  # any new request means a page is open, so cancel the exit
        _leave.cancel()
        _leave = None