"""Draws the profile's stats cards as SVG files.

Run by .github/workflows/profile-images.yml every day:

    python scripts/profile_cards.py <user> <output folder>

It reads public data through GitHub's GraphQL API with the GITHUB_TOKEN of the workflow.
`--sample <file.json>` draws from saved data instead, for a preview without a token.
Only the Python standard library is used.
"""

import datetime
import html
import json
import os
import sys
import urllib.request

QUERY = """
query($login: String!) {
  user(login: $login) {
    name
    followers { totalCount }
    pullRequests { totalCount }
    contributionsCollection {
      totalCommitContributions
      contributionCalendar { totalContributions }
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}
"""

# Shared look, matching the header banner.
BG = "#0f1428"
BORDER = "#2a3155"
TITLE = "#a5b4fc"
TEXT = "#e2e8f0"
MUTED = "#94a3b8"
ACCENT = "#7dd3fc"
FONT = "'Segoe UI', Ubuntu, 'Helvetica Neue', Arial, sans-serif"
W, H = 460, 210


def fetch(login, token):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "profile-cards"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.load(r)
    if body.get("errors"):
        raise SystemExit(f"GitHub API error: {body['errors']}")
    return body["data"]["user"]


def summarize(user):
    repos = user["repositories"]["nodes"]
    langs = {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            entry = langs.setdefault(name, {"size": 0, "color": edge["node"]["color"] or "#8b949e"})
            entry["size"] += edge["size"]
    top = sorted(langs.items(), key=lambda kv: kv[1]["size"], reverse=True)[:6]
    total = sum(v["size"] for _, v in top) or 1
    cc = user["contributionsCollection"]
    return {
        "stats": [
            ("Contributions (last year)", cc["contributionCalendar"]["totalContributions"]),
            ("Commits (last year)", cc["totalCommitContributions"]),
            ("Pull requests", user["pullRequests"]["totalCount"]),
            ("Stars earned", sum(r["stargazerCount"] for r in repos)),
            ("Public repositories", user["repositories"]["totalCount"]),
            ("Followers", user["followers"]["totalCount"]),
        ],
        "languages": [(n, v["color"], v["size"] / total) for n, v in top],
    }


def frame(title, body, updated):
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{html.escape(title)}">
  <title>{html.escape(title)}</title>
  <style>
    .t {{ font: 700 17px {FONT}; fill: {TITLE}; }}
    .l {{ font: 500 14px {FONT}; fill: {MUTED}; }}
    .v {{ font: 700 15px {FONT}; fill: {TEXT}; }}
    .s {{ font: 400 11px {FONT}; fill: {MUTED}; }}
    .row {{ opacity: 0; animation: in 0.5s ease forwards; }}
    @keyframes in {{ from {{ opacity: 0; transform: translateX(-6px); }} to {{ opacity: 1; transform: none; }} }}
  </style>
  <rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="14" fill="{BG}" stroke="{BORDER}"/>
  <text x="24" y="36" class="t">{html.escape(title)}</text>
{body}
  <text x="{W - 20}" y="{H - 14}" class="s" text-anchor="end">updated {updated}</text>
</svg>
"""


def stats_card(data, updated):
    rows = []
    for i, (label, value) in enumerate(data["stats"]):
        col, row = i % 2, i // 2
        x, y = 24 + col * 220, 76 + row * 46
        rows.append(
            f'  <g class="row" style="animation-delay:{0.1 * i:.1f}s">'
            f'<text x="{x}" y="{y}" class="l">{html.escape(label)}</text>'
            f'<text x="{x}" y="{y + 20}" class="v">{value:,}</text></g>'
        )
    return frame("GitHub activity", "\n".join(rows), updated)


def languages_card(data, updated):
    parts, x = [], 24.0
    bar_w = W - 48
    langs = data["languages"]
    if not langs:
        return frame("Top languages", f'  <text x="24" y="90" class="l">No public code yet.</text>', updated)
    parts.append(f'  <clipPath id="bar"><rect x="24" y="56" width="{bar_w}" height="12" rx="6"/></clipPath>')
    parts.append('  <g clip-path="url(#bar)">')
    for name, color, share in langs:
        w = bar_w * share
        parts.append(f'    <rect x="{x:.1f}" y="56" width="{w + 0.5:.1f}" height="12" fill="{color}"/>')
        x += w
    parts.append("  </g>")
    for i, (name, color, share) in enumerate(langs):
        col, row = i % 2, i // 2
        lx, ly = 24 + col * 220, 104 + row * 32
        parts.append(
            f'  <g class="row" style="animation-delay:{0.1 * i:.1f}s">'
            f'<circle cx="{lx + 6}" cy="{ly - 5}" r="6" fill="{color}"/>'
            f'<text x="{lx + 20}" y="{ly}" class="v">{html.escape(name)}</text>'
            f'<text x="{lx + 196}" y="{ly}" class="l" text-anchor="end">{share * 100:.1f}%</text></g>'
        )
    return frame("Top languages", "\n".join(parts), updated)


def main():
    args = sys.argv[1:]
    if len(args) >= 3 and args[0] == "--sample":
        data, out = json.load(open(args[1], encoding="utf-8")), args[2]
    elif len(args) == 2:
        token = os.environ.get("GITHUB_TOKEN") or sys.exit("GITHUB_TOKEN is not set")
        data, out = summarize(fetch(args[0], token)), args[1]
    else:
        sys.exit(__doc__)
    updated = datetime.date.today().strftime("%d %b %Y")
    os.makedirs(out, exist_ok=True)
    for name, svg in [("stats.svg", stats_card(data, updated)),
                      ("languages.svg", languages_card(data, updated))]:
        with open(os.path.join(out, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(svg)
        print("wrote", os.path.join(out, name))


if __name__ == "__main__":
    main()
