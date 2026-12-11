from __future__ import annotations

"""Single source of truth for application version and GitHub release endpoints."""

APP_VERSION = "1.4.0"
GITHUB_OWNER = "mas0829"
GITHUB_REPO = "pomodoro-app"
GITHUB_REPO_URL = f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}"
GITHUB_RELEASES_PAGE_URL = f"{GITHUB_REPO_URL}/releases"
GITHUB_RELEASES_API_URL = (
    f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest"
)
