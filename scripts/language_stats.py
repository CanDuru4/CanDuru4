"""Generate the profile's language-share cards from every repository the owner can read.

GitHub's hosted stats card only sees public repositories, so this script asks the
GitHub API (through the authenticated `gh` CLI) for the language byte counts of
every repository owned by the user, public and private, plus every repository in
the organizations the user belongs to. Only aggregate percentages are written:
no repository name ever reaches the output files.

Example:
    /usr/bin/python3 -I scripts/language_stats.py --out assets
"""

import argparse
import json
import subprocess
from collections import Counter
from pathlib import Path

EXCLUDED_REPOS = frozenset({"CanDuru4/brain-vault-backup"})
LANGUAGE_COLORS = {
    "Python": "#3572A5",
    "TypeScript": "#3178C6",
    "JavaScript": "#F1E05A",
    "Swift": "#F05138",
    "Rust": "#DEA584",
    "CSS": "#663399",
    "HTML": "#E34C26",
    "Shell": "#89E051",
    "Java": "#B07219",
    "C": "#555555",
    "Dockerfile": "#384D54",
    "Ruby": "#701516",
}
FALLBACK_COLOR = "#8B949E"
THEMES = {
    "light": {"text": "#1F2328", "muted": "#656D76", "title": "#0969DA"},
    "dark": {"text": "#E6EDF3", "muted": "#8D96A0", "title": "#58A6FF"},
}
TOP_N = 8


def gh_json(*args: str) -> object:
    """Run `gh` with the given arguments and parse its JSON output.

    Args:
        *args: Arguments passed to the `gh` executable.

    Returns:
        The decoded JSON document.

    Raises:
        subprocess.CalledProcessError: If `gh` exits with a non-zero status.
    """
    result = subprocess.run(
        ["gh", *args], check=True, capture_output=True, text=True
    )
    return json.loads(result.stdout)


def list_repos() -> list[str]:
    """List `owner/name` for every readable repository, minus the excluded ones.

    Covers the authenticated user's own repositories (public and private) and every
    repository of each organization the user belongs to. Forks are skipped so
    upstream code is never credited to the owner.

    Returns:
        Sorted, de-duplicated `owner/name` strings.
    """
    owners = [gh_json("api", "user")["login"]]
    owners += [org["login"] for org in gh_json("api", "user/orgs")]
    names: set[str] = set()
    for owner in owners:
        repos = gh_json(
            "repo", "list", owner, "--limit", "500", "--no-archived",
            "--json", "nameWithOwner,isFork",
        )
        names.update(r["nameWithOwner"] for r in repos if not r["isFork"])
    return sorted(names - EXCLUDED_REPOS)


def language_bytes(repos: list[str]) -> Counter:
    """Sum language byte counts across repositories.

    Args:
        repos: `owner/name` strings.

    Returns:
        A Counter mapping language name to total bytes.
    """
    totals: Counter = Counter()
    for repo in repos:
        totals.update(gh_json("api", f"repos/{repo}/languages"))
    return totals


def shares(totals: Counter, top_n: int = TOP_N) -> list[tuple[str, float]]:
    """Turn byte totals into percentage shares, folding the tail into "Other".

    Args:
        totals: Language name to byte count.
        top_n: How many named languages to keep.

    Returns:
        `(language, percent)` pairs, largest first, with "Other" last if any.
    """
    grand = sum(totals.values())
    ranked = totals.most_common()
    rows = [(name, 100 * count / grand) for name, count in ranked[:top_n]]
    rest = sum(count for _, count in ranked[top_n:])
    if rest:
        rows.append(("Other", 100 * rest / grand))
    return rows


def render_svg(rows: list[tuple[str, float]], theme: str) -> str:
    """Render the language card as a transparent SVG for one color theme.

    Args:
        rows: `(language, percent)` pairs from `shares`.
        theme: Key of `THEMES`.

    Returns:
        The SVG document text.
    """
    palette = THEMES[theme]
    width, bar_x, bar_w = 480, 20, 440
    parts = []
    x = float(bar_x)
    for name, pct in rows:
        w = bar_w * pct / 100
        color = LANGUAGE_COLORS.get(name, FALLBACK_COLOR)
        parts.append(f'<rect x="{x:.2f}" y="46" width="{w:.2f}" height="8" fill="{color}"/>')
        x += w
    labels = []
    for i, (name, pct) in enumerate(rows):
        col, row = divmod(i, 5)
        lx, ly = bar_x + col * 230, 86 + row * 24
        color = LANGUAGE_COLORS.get(name, FALLBACK_COLOR)
        labels.append(
            f'<circle cx="{lx + 5}" cy="{ly - 4}" r="5" fill="{color}"/>'
            f'<text x="{lx + 18}" y="{ly}" fill="{palette["text"]}" font-size="13">{name} {pct:.1f}%</text>'
        )
    height = 86 + 5 * 24 + 6
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif">'
        f'<text x="{bar_x}" y="28" fill="{palette["title"]}" font-size="18" font-weight="600">'
        f'Languages across all repositories</text>'
        f'<clipPath id="c"><rect x="{bar_x}" y="46" width="{bar_w}" height="8" rx="4"/></clipPath>'
        f'<g clip-path="url(#c)">{"".join(parts)}</g>{"".join(labels)}</svg>\n'
    )


def main() -> None:
    """Fetch language data and write one SVG per theme into the output folder."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="Output folder")
    args = parser.parse_args()
    rows = shares(language_bytes(list_repos()))
    args.out.mkdir(parents=True, exist_ok=True)
    for theme in THEMES:
        (args.out / f"languages-{theme}.svg").write_text(render_svg(rows, theme))
    for name, pct in rows:
        print(f"{name}\t{pct:.2f}%")


if __name__ == "__main__":
    main()
