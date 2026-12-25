"""Draw the GitHub contribution graph and activity in the default layout, in brand green.

Usage: python contributions.py USER OUTPUT_FOLDER
Reads only public pages. Stops without writing if a page is not understood.
"""
import datetime as dt
import pathlib
import re
import sys
import urllib.request

FONT = "font-family=\"-apple-system,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif\""
LIGHT = dict(ink="#1F2328", grey="#59636E", line="#D1D9E0", link="#1F5AA6", bar="#2F7F73",
             levels=("#EFF2F5", "#BFDDD8", "#7DB5AC", "#2F7F73", "#1B524A"))
DARK = dict(ink="#F0F6FC", grey="#9198A1", line="#3D444D", link="#5C9CE6", bar="#4FB3A3",
            levels=("#1C232C", "#1B4A43", "#2F7F73", "#4FB3A3", "#8FDDCF"))


def fetch(url):
    request = urllib.request.Request(url, headers={"X-Requested-With": "XMLHttpRequest"})
    with urllib.request.urlopen(request, timeout=30) as reply:
        return reply.read().decode("utf-8")


def read_calendar(html):
    """Return {date: (contributions, colour level 0-4)}."""
    cells = {}
    for tag in re.findall(r"<td[^>]*data-date[^>]*>", html):
        cells[re.search(r'\bid="([^"]+)"', tag)[1]] = (
            dt.date.fromisoformat(re.search(r'data-date="([^"]+)"', tag)[1]), int(re.search(r'data-level="(\d)"', tag)[1]))
    days = {}
    for target, label in re.findall(r'<tool-tip[^>]*\bfor="([^"]+)"[^>]*>([^<]+)<', html):
        if target in cells:
            number = re.match(r"\s*([\d,]+) contribution", label)
            date, level = cells[target]
            days[date] = (int(number[1].replace(",", "")) if number else 0, level)
    if len(days) < 350 or len(days) != len(cells):
        sys.exit(f"Calendar not understood: {len(cells)} cells, {len(days)} labels")
    return dict(sorted(days.items()))


def read_activity(user, today):
    """Return the newest month with commits and its [(repository, commits)]."""
    first = today.replace(day=1)
    for _ in range(12):
        last = (first + dt.timedelta(days=31)).replace(day=1) - dt.timedelta(days=1)
        html = fetch(f"https://github.com/{user}?action=show&controller=profiles&tab=contributions"
                     f"&user_id={user}&from={first}&to={last}")
        if "contribution-activity-listing" not in html:
            sys.exit("Activity page not understood")
        html = html.split("contribution-activity-listing", 1)[1]
        rows = re.findall(rf'href="/([^"/]+/[^"/]+)/commits\?author=[^"]*since={first}[^"]*"[^>]*>\s*([\d,]+)\s+commits?\s*<', html)
        if rows:
            return first, [(name, int(n.replace(",", ""))) for name, n in rows]
        first = (first - dt.timedelta(days=1)).replace(day=1)
    return None, []


def plural(n, one, many):
    return f"{n} {one if n == 1 else many}"


def draw(days, month, repos, c):
    left, top, pitch, size = 78, 104, 20.7, 16.4
    out = []

    def text(x, y, size, fill, s, extra=""):
        out.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" {extra}>{s}</text>')

    def square(x, y, level):
        out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{size}" height="{size}" rx="3" fill="{c["levels"][level]}"/>')

    start = min(days)
    start -= dt.timedelta(days=(start.weekday() + 1) % 7)
    column = lambda d: left + (d - start).days // 7 * pitch
    total = sum(n for n, _ in days.values())
    text(0, 26, 25, c["ink"], f'{plural(total, "contribution", "contributions")} in the last year')
    out.append(f'<rect x="1" y="46" width="1198" height="258" rx="9" fill="none" stroke="{c["line"]}" stroke-width="1.5"/>')
    first = {}
    for d in days:
        first.setdefault((d.year, d.month), d)
    marks = [(column(d), d.strftime("%b")) for d in first.values()]
    for (x, name), (following, _) in zip(marks, marks[1:] + [(1190, "")]):
        if following - x > 45:
            text(x, 90, 19, c["ink"], name)
    for row, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        text(22, top + row * pitch + 15, 19, c["ink"], name)
    for d, (_, level) in days.items():
        square(column(d), top + (d - start).days % 7 * pitch, level)
    text(1015, 285, 19, c["grey"], "Less", 'text-anchor="end"')
    for level in range(5):
        square(1025 + level * pitch, 270, level)
    text(1135, 285, 19, c["grey"], "More")
    height = 308
    if repos:
        text(0, 356, 25, c["ink"], "Contribution activity")
        label = month.strftime("%B")
        out.append(f'<text x="0" y="398" font-size="20" fill="{c["ink"]}"><tspan font-weight="600">{label}</tspan>'
                   f'<tspan fill="{c["grey"]}" dx="6">{month.year}</tspan></text>')
        out.append(f'<path d="M190 391H1200" stroke="{c["line"]}" stroke-width="1.5"/>')
        commits = sum(n for _, n in repos)
        text(0, 440, 24, c["ink"], f'Created {plural(commits, "commit", "commits")} in {plural(len(repos), "repository", "repositories")}')
        for i, (name, n) in enumerate(repos[:5]):
            y = 478 + i * 36
            out.append(f'<text x="0" y="{y}" font-size="21" fill="{c["link"]}">{name}'
                       f'<tspan fill="{c["grey"]}" font-size="19" dx="14">{plural(n, "commit", "commits")}</tspan></text>')
            out.append(f'<rect x="900" y="{y - 13}" width="{max(300 * n / commits, 12):.1f}" height="12" rx="6" fill="{c["bar"]}"/>')
        height = 478 + (min(len(repos), 5) - 1) * 36 + 16
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 {height}" width="1200" height="{height}" role="img" {FONT}>\n'
            f'<title>{total} contributions in the last year</title>\n' + "\n".join(out) + "\n</svg>\n")


if __name__ == "__main__":
    user, folder = sys.argv[1], pathlib.Path(sys.argv[2])
    calendar = read_calendar(fetch(f"https://github.com/users/{user}/contributions"))
    month, repositories = read_activity(user, max(calendar))
    folder.mkdir(parents=True, exist_ok=True)
    for name, colours in (("light", LIGHT), ("dark", DARK)):
        (folder / f"contributions-{name}.svg").write_text(draw(calendar, month, repositories, colours), encoding="utf-8")
    print(sum(n for n, _ in calendar.values()), "contributions;", month, repositories)
