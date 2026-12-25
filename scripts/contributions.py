"""Draw a commit graph in GitHub's default layout, in brand green.

Usage: python contributions.py USER "AUTHOR NAME" OUTPUT_FOLDER
Counts the author's commits on the default branch of the user's public repositories
(forks are left out). Does not need the public activity calendar of the profile.
"""
import collections
import datetime as dt
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor

FONT = "font-family=\"-apple-system,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif\""
LIGHT = dict(ink="#1F2328", grey="#59636E", line="#D1D9E0",
             levels=("#EFF2F5", "#BFDDD8", "#7DB5AC", "#2F7F73", "#1B524A"))
DARK = dict(ink="#F0F6FC", grey="#9198A1", line="#3D444D",
            levels=("#1C232C", "#1B4A43", "#2F7F73", "#4FB3A3", "#8FDDCF"))


def repositories(user):
    """Return [(name, clone address)] of the public repositories that are not forks."""
    request = urllib.request.Request(f"https://api.github.com/users/{user}/repos?type=owner&per_page=100")
    if os.environ.get("GITHUB_TOKEN"):
        request.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    with urllib.request.urlopen(request, timeout=30) as reply:
        return [(r["full_name"], r["clone_url"]) for r in json.load(reply) if not r["fork"] and not r["private"]]


def git(*arguments):
    return subprocess.run(["git", *arguments], check=True, capture_output=True, text=True, encoding="utf-8", timeout=120).stdout


def commit_days(address, author):
    """Return the local date of every commit by the author; only the history is downloaded."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        git("clone", "-q", "--bare", "--single-branch", "--filter=tree:0", address, folder)
        if not git("-C", folder, "for-each-ref"):
            return []
        lines = git("-C", folder, "log", "--format=%aI|%an").splitlines()
    return [dt.date.fromisoformat(line[:10]) for line in lines if line.split("|", 1)[1] == author]


def summarise(commits, today):
    """commits: a list of dates per repository. Return the calendar {date: (commits, level 0-4)}."""
    today = max([today] + [d for dates in commits for d in dates if d <= today + dt.timedelta(days=1)])
    start = today - dt.timedelta(days=(today.weekday() + 1) % 7 + 52 * 7)
    count = collections.Counter(d for dates in commits for d in dates if start <= d <= today)
    if not count:
        sys.exit("No commits found in the last year")
    top = max(count.values())
    days = {}
    for i in range((today - start).days + 1):
        d = start + dt.timedelta(days=i)
        days[d] = (count[d], -(-4 * count[d] // top))
    return days


def plural(n, one, many):
    return f"{n} {one if n == 1 else many}"


def draw(days, c):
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
    text(0, 26, 25, c["ink"], f'{plural(total, "commit", "commits")} in the last year')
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
    height = 306
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 {height}" width="1200" height="{height}" role="img" {FONT}>\n'
            f'<title>{total} commits in the last year</title>\n' + "\n".join(out) + "\n</svg>\n")


if __name__ == "__main__":
    user, author, folder = sys.argv[1], sys.argv[2], pathlib.Path(sys.argv[3])
    found = repositories(user)
    with ThreadPoolExecutor(4) as pool:
        dates = list(pool.map(lambda r: commit_days(r[1], author), found))
    calendar = summarise(dates, dt.datetime.now(dt.timezone.utc).date())
    folder.mkdir(parents=True, exist_ok=True)
    for name, colours in (("light", LIGHT), ("dark", DARK)):
        (folder / f"contributions-{name}.svg").write_text(draw(calendar, colours), encoding="utf-8")
    print(sum(n for n, _ in calendar.values()), "commits in", len(found), "repositories")
