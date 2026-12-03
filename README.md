# Qiao’s Visual Archive

GitHub Actions downloads the frozen public display files during deployment and verifies every file against the pinned SHA-256 manifest. The resulting `_site/` contains 281 files (124,418,795 bytes) and is self-contained; visitors load the site and photos from GitHub Pages, with no runtime Vercel dependency.

Run `python3 download-site.py` using Python’s standard library. Downloads use at most four concurrent requests, a 30-second request timeout, exact HTTP 200 responses, same-origin redirects, byte counts and file hashes. A failure stops publication. Original photographs, administration and credentials are excluded by the exact pinned allowlist.

Publish only `_site/` with `.github/workflows/pages.yml`. Do not publish this repository root as the website.
