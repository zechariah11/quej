# Quej

A personal Seoul experience engine. Save anything you see (Instagram posts, posters,
captions, links), and Quej turns each save into a **time window**: when it's open, when it
ends, and how many chances you really have to go given your free time.

- **Design spec:** [`docs/SPEC.md`](docs/SPEC.md)
- **Status:** Phase 0 (*Crate*) is built: capture, extraction, venue matching, the window
  engine, Last call and the Calendar ribbon. Day planning (*Set List*) is Phase 1.

## Run it

You need Docker. On the machine that will host it:

```bash
cp .env.example .env        # then set POSTGRES_PASSWORD (any long random string)
docker compose up -d
docker compose logs app     # shows the one-time setup code
```

Open <http://localhost:8000>, enter the setup code, and create your account.

### On your iPhone

The iPhone needs **HTTPS**: Safari won't keep a secure session or install the app on the
Home Screen over plain HTTP, and the Shortcut sends your key, which shouldn't cross the
network in the clear.

1. Point a domain (e.g. `quej.example.com`) at the host and open ports 80 and 443.
2. In `.env`, set:

   ```
   QUEJ_DOMAIN=quej.example.com
   QUEJ_PUBLIC_ORIGIN=https://quej.example.com
   QUEJ_TRUST_PROXY_HEADERS=true
   ```

3. Start it with the bundled Caddy, which fetches certificates on its own:

   ```bash
   docker compose --profile https up -d
   ```

4. On the iPhone, open the site in Safari → Share → **Add to Home Screen**.
5. In Quej, open **Settings → Save from the share sheet**, create a key and follow the steps. You then
   share a screenshot or a post from Instagram straight into Quej. The key can only add
   captures, never read your crate, and you can revoke it there.

Prefer not to expose a server? A private network such as Tailscale with its HTTPS
certificates works too. Set `QUEJ_PUBLIC_ORIGIN` to the address you open.

### Optional keys

| Key | What it adds | Without it |
|---|---|---|
| `ANTHROPIC_API_KEY` | Claude reads screenshots and messy captions (structured output, quotes checked by the parser) | Text is read by the built-in parser; screenshots are kept but not read, and land in "Needs a look" |
| `QUEJ_KAKAO_REST_API_KEY` | Venues matched to Kakao Map places (address, map link, area) | The post's own place name and area are used |

Put them in `.env` and run `docker compose up -d` again.

## Develop

Requirements: Python 3.13 with [uv](https://docs.astral.sh/uv/), Node 22, Postgres 16.

```bash
# database (once)
createuser quej -P            # password: quej-dev-only, or set QUEJ_DATABASE_URL
createdb -O quej quej
createdb -O quej quej_test

# API and worker on :8000
cd server
uv sync
uv run quej migrate
QUEJ_EXTRA_ORIGINS='["http://localhost:5173"]' uv run quej serve --reload

# web app on :5173 (proxies /api to :8000)
cd web
npm install
npm run dev
```

To serve the built app from the API instead (one origin, as in production): `npm run build`
in `web/`, then start the server with `QUEJ_STATIC_DIR=../web/dist`. See
[`server/.env.example`](server/.env.example) for every setting.

Other commands: `quej create-owner <name>` and `quej reset-password <name>` (signs out
every device).

### Tests and the extraction eval

```bash
cd server
uv run pytest                 # needs the quej_test database
uv run ruff check . && uv run ruff format --check .
uv run quej eval ../eval/cases          # parser only, offline
uv run quej eval ../eval/cases --ai     # with Claude (uses API credits)
cd ../web && npm run build              # type-checks too
```

The eval measures how well saves are read, field by field, with dates as the headline.
The sample cases are a regression check; the real measure is your own screenshots in
`eval/cases/private/`, which git ignores. See [`eval/README.md`](eval/README.md).

CI runs all of the above and builds the image on every push.

## Security

Quej holds one person's data, so it's built to be safe on the open internet:

- Passwords hashed with Argon2id; sessions stored server-side in `HttpOnly`, `SameSite=Lax`
  cookies (`__Host-` prefixed and `Secure` over HTTPS); sign out everywhere.
- CSRF: double-submit token plus an `Origin` check on every write.
- The Shortcut key is scoped to adding captures and can't be combined with a session.
- Rate limits on sign-in, setup, password changes, key creation and captures; the account
  locks for 15 minutes after 10 failed sign-ins.
- First-run setup needs a one-time code from the server log.
- Strict Content Security Policy (no inline scripts or styles), HSTS over HTTPS,
  `no-store` on the API, `nosniff`, frame denial.
- Uploads are decoded and re-encoded as JPEG, which removes EXIF data such as GPS position.
  Link previews refuse private and local addresses (SSRF guard), limit size and redirects.
- The container runs as a non-root user with a read-only filesystem and no capabilities.

Report anything you find to the repository owner rather than in a public issue.

## Layout

```
server/   FastAPI service: API, capture pipeline, window engine, worker (Python, uv)
web/      the app (React, Vite, TypeScript), served by the server in production
eval/     labelled extraction cases and how to add your own
docs/     the design spec
```
