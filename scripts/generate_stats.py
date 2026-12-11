#!/usr/bin/env python3
"""Generate a dark-themed GitHub Languages & Activity SVG card with a radar chart."""

import datetime
import json
import math
import os
import urllib.error
import urllib.request
from pathlib import Path

USERNAME = os.environ.get("GITHUB_REPOSITORY_OWNER", "emaenriquez")
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
OUTPUT_PATH = Path(__file__).resolve().parent.parent / "assets" / "languages-activity.svg"

LANGUAGE_COLORS = {
    "Python": "#3572A5",
    "JavaScript": "#f1e05a",
    "TypeScript": "#3178c6",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "Java": "#b07219",
    "C#": "#178600",
    "C++": "#f34b7d",
    "C": "#555555",
    "Go": "#00ADD8",
    "Rust": "#dea584",
    "PHP": "#4F5D95",
    "Shell": "#89e051",
    "Astro": "#ff5a03",
    "Vue": "#41b883",
    "Svelte": "#ff3e00",
}

DEFAULT_DATA = {
    "languages": [
        ("TypeScript", 38.0),
        ("Python", 28.0),
        ("JavaScript", 20.0),
        ("HTML", 14.0),
    ],
    "repos": 12,
    "commits": 145,
    "prs": 18,
    "stars": 7,
}


def fetch_graphql_stats(username: str, token: str) -> dict | None:
    """Fetch language bytes and activity counts via GitHub GraphQL API."""
    query = """
    query($login: String!) {
      user(login: $login) {
        repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
          totalCount
          nodes {
            stargazerCount
            languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
              edges {
                size
                node {
                  name
                  color
                }
              }
            }
          }
        }
        pullRequests(first: 1) {
          totalCount
        }
        contributionsCollection {
          totalCommitContributions
          restrictedContributionsCount
        }
      }
    }
    """
    payload = json.dumps({"query": query, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "readme-stats-generator",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        print(f"GraphQL request failed: {exc}")
        return None

    user = data.get("data", {}).get("user")
    if not user:
        return None

    lang_totals: dict[str, int] = {}
    stars = 0
    repos_info = user["repositories"]
    for repo in repos_info.get("nodes", []):
        stars += repo.get("stargazerCount", 0)
        for edge in repo.get("languages", {}).get("edges", []):
            name = edge["node"]["name"]
            size = edge["size"]
            lang_totals[name] = lang_totals.get(name, 0) + size
            if edge["node"].get("color") and name not in LANGUAGE_COLORS:
                LANGUAGE_COLORS[name] = edge["node"]["color"]

    total_bytes = sum(lang_totals.values())
    if total_bytes == 0:
        languages = DEFAULT_DATA["languages"]
    else:
        sorted_langs = sorted(lang_totals.items(), key=lambda x: x[1], reverse=True)[:4]
        top_sum = sum(v for _, v in sorted_langs)
        languages = [(name, round((val / top_sum) * 100, 1)) for name, val in sorted_langs]

    contrib = user["contributionsCollection"]
    commits = contrib.get("totalCommitContributions", 0) + contrib.get("restrictedContributionsCount", 0)

    return {
        "languages": languages,
        "repos": repos_info.get("totalCount", 0),
        "commits": commits,
        "prs": user["pullRequests"].get("totalCount", 0),
        "stars": stars,
    }


def polar_point(cx: float, cy: float, radius: float, index: int, total: int) -> tuple[float, float]:
    """Compute (x, y) for radar axis `index` starting at top (-90 deg)."""
    angle = -math.pi / 2 + (2 * math.pi * index / total)
    return cx + radius * math.cos(angle), cy + radius * math.sin(angle)


def escape_xml(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def render_svg(stats: dict) -> str:
    languages = stats["languages"]
    n = len(languages)
    max_pct = max((pct for _, pct in languages), default=1.0) or 1.0
    today = datetime.date.today().isoformat()

    width = 860
    height = 445

    # Radar geometry (left panel)
    rcx, rcy = 210, 200
    r_max = 82

    grid_polygons = []
    for level in (0.25, 0.5, 0.75, 1.0):
        pts = [polar_point(rcx, rcy, r_max * level, i, n) for i in range(n)]
        pts_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        grid_polygons.append(
            f'<polygon points="{pts_str}" fill="none" stroke="#26303d" stroke-width="1"/>'
        )

    axis_lines = []
    axis_labels = []
    data_pts = []
    for i, (lang, pct) in enumerate(languages):
        ox, oy = polar_point(rcx, rcy, r_max, i, n)
        axis_lines.append(
            f'<line x1="{rcx}" y1="{rcy}" x2="{ox:.1f}" y2="{oy:.1f}" stroke="#26303d" stroke-width="1"/>'
        )
        # Square-root scale as noted in subtitle
        norm = math.sqrt(pct / max_pct)
        dx, dy = polar_point(rcx, rcy, r_max * max(norm, 0.12), i, n)
        data_pts.append((dx, dy))

        # Label positioning
        lx, ly = polar_point(rcx, rcy, r_max + 20, i, n)
        anchor = "middle"
        if lx < rcx - 10:
            anchor = "end"
        elif lx > rcx + 10:
            anchor = "start"
        if abs(lx - rcx) < 10:
            ly += -4 if ly < rcy else 10
        else:
            ly += 4
        axis_labels.append(
            f'<text x="{lx:.1f}" y="{ly:.1f}" fill="#c9d1d9" font-size="12" '
            f'font-weight="500" text-anchor="{anchor}">{escape_xml(lang)}</text>'
        )

    data_pts_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in data_pts)
    data_dots = "\n    ".join(
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="#2dd4bf" stroke="#0d1117" stroke-width="1.5"/>'
        for x, y in data_pts
    )

    # Right panel: stacked bar + language rows
    bar_x, bar_y, bar_w, bar_h = 458, 78, 356, 8
    stacked_segments = []
    curr_x = float(bar_x)
    total_pct = sum(pct for _, pct in languages) or 100.0
    for idx, (lang, pct) in enumerate(languages):
        seg_w = (pct / total_pct) * bar_w
        color = LANGUAGE_COLORS.get(lang, "#2dd4bf")
        rx_attr = ' rx="4"' if idx == 0 or idx == n - 1 else ""
        stacked_segments.append(
            f'<rect x="{curr_x:.1f}" y="{bar_y}" width="{max(seg_w, 2):.1f}" height="{bar_h}" fill="{color}"{rx_attr}/>'
        )
        curr_x += seg_w

    lang_rows = []
    row_start_y = 118
    row_gap = 48
    for idx, (lang, pct) in enumerate(languages):
        y = row_start_y + idx * row_gap
        color = LANGUAGE_COLORS.get(lang, "#2dd4bf")
        fill_w = max((pct / 100.0) * bar_w, 4.0)
        lang_rows.append(
            f'''<circle cx="{bar_x + 5}" cy="{y}" r="4.5" fill="{color}"/>
    <text x="{bar_x + 18}" y="{y + 4}" fill="#e6edf3" font-size="13" font-weight="500">{escape_xml(lang)}</text>
    <text x="{bar_x + bar_w}" y="{y + 4}" fill="#2dd4bf" font-size="13" font-weight="600" text-anchor="end">{pct:.1f}%</text>
    <rect x="{bar_x}" y="{y + 13}" width="{bar_w}" height="6" rx="3" fill="#1b222c"/>
    <rect x="{bar_x}" y="{y + 13}" width="{fill_w:.1f}" height="6" rx="3" fill="{color}"/>'''
        )

    # Bottom stats bar
    stat_items = [
        ("Repositorios", str(stats["repos"])),
        ("Commits (último año)", str(stats["commits"])),
        ("Pull requests", str(stats["prs"])),
        ("Estrellas recibidas", str(stats["stars"])),
    ]
    stat_blocks = []
    box_x, box_y, box_w, box_h = 24, 344, 812, 78
    col_w = box_w / len(stat_items)
    for i, (label, value) in enumerate(stat_items):
        sx = box_x + i * col_w + 20
        if i > 0:
            div_x = box_x + i * col_w
            stat_blocks.append(
                f'<line x1="{div_x:.1f}" y1="{box_y + 14}" x2="{div_x:.1f}" y2="{box_y + box_h - 14}" stroke="#21262d" stroke-width="1"/>'
            )
        stat_blocks.append(
            f'<text x="{sx:.1f}" y="{box_y + 28}" fill="#8b949e" font-size="12">{escape_xml(label)}</text>'
            f'<text x="{sx:.1f}" y="{box_y + 58}" fill="#2dd4bf" font-size="22" font-weight="700">{escape_xml(value)}</text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none">
  <style>
    text {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }}
  </style>

  <!-- Outer Card -->
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="12" fill="#0d1117" stroke="#30363d"/>

  <!-- Left Panel: Radar -->
  <rect x="24" y="24" width="394" height="304" rx="10" fill="#0b0f14" stroke="#21262d"/>
  <text x="44" y="54" fill="#2dd4bf" font-size="14" font-weight="600">Radar de lenguajes</text>
  {"".join(grid_polygons)}
  {"".join(axis_lines)}
  <polygon points="{data_pts_str}" fill="#2dd4bf" fill-opacity="0.22" stroke="#2dd4bf" stroke-width="2" stroke-linejoin="round"/>
  {data_dots}
  {"".join(axis_labels)}
  <text x="44" y="312" fill="#8b949e" font-size="11">Proporción de código por lenguaje, escala raíz cuadrada</text>

  <!-- Right Panel: Top Languages -->
  <rect x="438" y="24" width="398" height="304" rx="10" fill="#0b0f14" stroke="#21262d"/>
  <text x="458" y="54" fill="#2dd4bf" font-size="14" font-weight="600">Principales lenguajes</text>
  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="4" fill="#1b222c"/>
  {"".join(stacked_segments)}
  {"".join(lang_rows)}
  <text x="458" y="312" fill="#8b949e" font-size="11">actualizado el {today}</text>

  <!-- Bottom Panel: Activity Stats -->
  <rect x="{box_x}" y="{box_y}" width="{box_w}" height="{box_h}" rx="10" fill="#0b0f14" stroke="#21262d"/>
  {"".join(stat_blocks)}
</svg>
'''


def main() -> None:
    stats = None
    if GITHUB_TOKEN:
        stats = fetch_graphql_stats(USERNAME, GITHUB_TOKEN)
    if stats is None:
        print("Using default fallback stats (set GITHUB_TOKEN for live GitHub GraphQL stats).")
        stats = DEFAULT_DATA

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(render_svg(stats), encoding="utf-8")
    print(f"Generated {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
