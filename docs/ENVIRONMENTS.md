# Environments

Hosted on Coolify (one server). No secrets here; env vars live in Bitwarden.

| Env  | Frontend                  | API                          | Git branch | Coolify app (frontend / backend)                         |
|------|---------------------------|------------------------------|------------|----------------------------------------------------------|
| dev  | https://dev.clipcoba.com  | https://api-dev.clipcoba.com | `dev`      | `xg0o00k8gwoo88ckc00s8wow` / `gw8c0s04woss04wksw44cc0w`  |
| prod | https://clipcoba.com      | https://api.clipcoba.com     | `master`   | `tokcw48ggswo000os4g0gokw` / `wo0sc0o40888sgg8oo404wks`  |

API docs (dev): https://api-dev.clipcoba.com/docs (`/health` is not a route).

## Checking dev pages

The frontend is an SPA, so `curl` returning 200 proves nothing. Use a headless browser and read the rendered text
(Playwright, `waitUntil: 'networkidle'`, then `innerText('body')`).

Last check (2026-12-08): `/`, `/terms`, `/privacy`, `/support`, `/register` all render real content on dev, no page errors.
Terms and privacy still carry "Draft, not yet reviewed" and owner-fill placeholders for the legal entity and address.
