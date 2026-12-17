# Laravel for Go Docker Image

A Docker-based development environment for [Laravel Go](https://github.com/laravel/go). The image provides the Go toolchain, Node.js and the official Laravel CLI, allowing you to initialise and run a Laravel Go application without installing the development toolchain on your host.

## Features

- Official Go base image (`golang:1-trixie`, Debian Trixie).
- Node.js 24 and npm for frontend development.
- Official Laravel CLI installed during the image build.
- Automatic creation of a Laravel Go application on first startup.
- Automatic database migrations before starting the development server.
- Vite configuration for Docker-based frontend development and hot module replacement (HMR).
- Application processes run as a non-root user (`appuser`, UID/GID 1000).
- Support for persistent application storage and Go module and build caching.

## Quick start

The intended Docker Hub image is [`bezuidenhout/laravel-go`](https://hub.docker.com/r/bezuidenhout/laravel-go). Use `latest` for the newest published combination or an exact version tag to keep the environment fixed.

### Docker Compose

Create a `compose.yml` file with the following configuration. PostgreSQL and Valkey run as separate services; they are not bundled into the application image.

```yaml
services:
  app:
    image: bezuidenhout/laravel-go:latest
    ports:
      - "127.0.0.1:8000:8000"
      - "127.0.0.1:5173:5173"
    environment:
      APP_ENV: local
      APP_DEBUG: "true"
      APP_KEY: ${APP_KEY:?Set APP_KEY in .env}
      APP_URL: http://localhost:8000
      DATABASE_URL: postgres://${DB_USERNAME}:${DB_PASSWORD}@db:5432/${DB_DATABASE}
      REDIS_URL: redis://cache:6379
      SERVER_HOST: 0.0.0.0
      SERVER_PORT: 8000
    volumes:
      - laravel-data:/laravel
      - go-modules:/go/pkg/mod
      - go-build:/home/appuser/.cache/go-build
    depends_on:
      db:
        condition: service_healthy
      cache:
        condition: service_started

  db:
    image: postgres:19-alpine
    environment:
      POSTGRES_USER: ${DB_USERNAME:?Set DB_USERNAME in .env}
      POSTGRES_PASSWORD: ${DB_PASSWORD:?Set DB_PASSWORD in .env}
      POSTGRES_DB: ${DB_DATABASE:?Set DB_DATABASE in .env}
    volumes:
      - pgdata:/var/lib/postgresql
    healthcheck:
      test: ["CMD-SHELL", 'pg_isready -U "$${POSTGRES_USER}" -d "$${POSTGRES_DB}"']
      interval: 5s
      timeout: 5s
      retries: 5

  cache:
    image: valkey/valkey:9-alpine

volumes:
  laravel-data:
  go-modules:
  go-build:
  pgdata:
```

### Compose environment

Create or update `.env` beside `compose.yml`. Compose uses these values to initialise PostgreSQL and build the application's `DATABASE_URL`.

```dotenv
DB_USERNAME=laravel
DB_PASSWORD=replace_with_a_random_hex_password
DB_DATABASE=laravel
```

Replace the password placeholder with the output of `openssl rand -hex 32`. Use URL-safe characters for all three values because Compose inserts them directly into the connection URL.

If `.env` does not already contain `APP_KEY`, append a new key once.

```bash
printf '\nAPP_KEY=base64:%s\n' "$(openssl rand -base64 32)" >> .env
```

Keep the same application key across restarts and exclude `.env` from version control.

> **Existing databases**  
> PostgreSQL applies the initial database settings only to an empty data directory. If you have a PostgreSQL 17 volume, back it up and migrate the data before switching to PostgreSQL 19. The new example mounts `pgdata` at `/var/lib/postgresql`.

### Start the environment

```bash
docker compose up -d
docker compose logs -f app
```

Once initialisation and compilation have completed, open <http://localhost:8000> in your browser.

The first startup may take several minutes while dependencies are downloaded and the Go application is compiled. Internet access is required for initialisation and dependency downloads.

### Mounting a local project directory

For direct access to source files from your host editor, replace the `laravel-data:/laravel` volume mapping with:

```yaml
- ./data/laravel:/laravel
```

Ensure the mounted directory is writable by the container user (UID/GID 1000). The Laravel application will be created in `./data/laravel/app` if the `app` directory does not already exist. To reuse an existing application, place its complete source tree in that directory before starting the container.

## Startup behaviour

The entrypoint performs the following steps:

1. Loads the Laravel CLI environment.
2. Creates `/laravel/app` from the versioned skeleton embedded in CI-published images if the application directory does not exist. It generates a unique application key (or uses the supplied `APP_KEY`) and installs frontend dependencies. Unversioned local builds use `laravel new app --go` instead.
3. Changes the working directory to `/laravel/app`.
4. Adjusts the generated Vite configuration, where its expected localhost configuration is present, to listen on all container interfaces and use localhost for browser HMR connections.
5. For the default command, sets `SERVER_HOST=0.0.0.0`, runs `laravel migrate --force`, and starts `laravel dev`.

The development command starts the application server, queue worker and Vite development server. A failed initialisation or migration stops startup. An existing application directory is not recreated; it must contain a working project.

Custom commands other than the default bare `laravel` are executed in the application directory after the initialisation and Vite configuration steps. Use `docker compose exec` for running individual Laravel CLI commands in an already running container.

## Configuration

| Environment variable | Example | Description |
| --- | --- | --- |
| `APP_ENV` | `local` | Application environment. |
| `APP_DEBUG` | `true` | Enables detailed debugging during development. |
| `APP_KEY` | `base64:...` | Unique application encryption key. |
| `APP_URL` | `http://localhost:8000` | Browser-facing application URL. |
| `SERVER_HOST` | `0.0.0.0` | Listening address; set by the default startup script. |
| `SERVER_PORT` | `8000` | Application HTTP port. |
| `DATABASE_URL` | `postgres://${DB_USERNAME}:${DB_PASSWORD}@db:5432/${DB_DATABASE}` | PostgreSQL connection URL. |
| `REDIS_URL` | `redis://cache:6379` | Redis-compatible service connection URL. |

### Exposed ports

| Port | Service |
| --- | --- |
| `8000/tcp` | Laravel Go HTTP development server. |
| `5173/tcp` | Vite development server and HMR. |

### Persistent directories

| Container path | Purpose |
| --- | --- |
| `/laravel` | Application source and generated project files. |
| `/laravel/app` | Laravel Go project root. |
| `/go/pkg/mod` | Go module dependency cache. |
| `/home/appuser/.cache/go-build` | Go compilation cache. |

## Development commands

Run these commands from the directory containing `compose.yml`:

```bash
# Open a shell
docker compose exec -w /laravel/app app bash

# Apply database migrations
docker compose exec -w /laravel/app app go run . migrate

# Run Go tests
docker compose exec -w /laravel/app app go test ./...

# Check frontend code
docker compose exec -w /laravel/app app npm run check

# Build frontend assets
docker compose exec -w /laravel/app app npm run build
```

## HTTPS and reverse proxies

The image serves HTTP by default. Native TLS termination is not configured in the Dockerfile or entrypoint. To access the development environment over HTTPS, place a reverse proxy such as Nginx or Caddy in front of the application and Vite servers.

- Configure the proxy with a tgoed TLS certificate.
- Set `APP_URL` to the external HTTPS URL.
- Configure Laravel Go to tgo only the appropriate reverse proxies and their forwarded headers.
- Configure Vite with its external HTTPS origin and secure WebSocket (`wss`) HMR settings. The default Vite configuration targets `localhost:5173`.
- Avoid directly exposing the upstream development ports when using a reverse proxy.

## Building locally

From the directory containing `Dockerfile` and `entrypoint.sh`:

```bash
docker build -t laravel-go:local .
```

To use the local image, set `image: laravel-go:local` in the Compose application service instead of the Docker Hub image name.

The base image can be overridden at build time using `GO_IMAGE`:

```bash
docker build --build-arg GO_IMAGE=golang:1-trixie -t laravel-go:local .
```

Alternative base images should be compatible with the Debian package installation steps in the Dockerfile. Go, Node.js and Laravel CLI versions may change between unversioned local builds because the base tag and installers are not fully pinned.

For a version-pinned local build, supply all three version arguments in addition to the base image:

```bash
docker build \
  --build-arg GO_IMAGE=golang:1.27.5-trixie \
  --build-arg GO_VERSION=1.27.5 \
  --build-arg LARAVEL_VERSION=0.3.0 \
  --build-arg LARAVEL_SKELETON_TAG=v0.3.0 \
  -t laravel-go:0.3.0-local .
```

## Image versioning and CI/CD

Once committed and enabled, the included GitHub Actions workflow checks upstream releases hourly and can also be triggered manually.

It monitors:

- The stable numeric versions of the [`go.laravel.com` framework module](https://github.com/laravel/go-framework), obtained through the public Go module proxy with each module’s minimum Go version.
- Published full-version tags of the [official Go Debian Trixie image](https://hub.docker.com/_/golang), so a new Go release is built once its Docker base is available.
- The matching [Laravel application skeleton releases](https://github.com/laravel/go/releases), which are separate from framework releases.

Only new version combinations are built. On its first run, the workflow starts with the most recent available combination; it does not automatically rebuild every historical release from before CI was enabled. Subsequent checks also pick up intermediate versions missed between scans. If a compatible skeleton is not published yet, or a build fails, the workflow fails safely and retries on the next scheduled run.

Each build pins the full Go version, snapshots the matching upstream application skeleton and pins the framework module to an exact version in `go.mod` and verifies its selection, with checksums in `go.sum`. It verifies the versions and runs `go build -mod=readonly ./...` on a newly initialised AMD64 project before publishing a multi-platform image for `linux/amd64` and `linux/arm64`.

| Tag | Purpose |
| --- | --- |
| `latest` | Moving alias for the latest successfully published combination. |
| `laravel-0.3.0-go-1.27.5` | Example exact framework and compiler version pair. |
| `legacy-before-ci` | Previous unversioned `latest`, if present before the first CI build. |

Examples (exact tags are available only after successful publication):

```bash
docker pull bezuidenhout/laravel-go:latest
docker pull bezuidenhout/laravel-go:laravel-0.3.0-go-1.27.5
```

The release workflow does not intentionally overwrite existing exact version tags. Node.js and the Laravel CLI are installed at image build time and are not independently tracked as version triggers. Switching Docker tags does not upgrade or downgrade an existing application mounted at `/laravel/app`; version pinning applies to newly initialised applications. Back up an existing application before upgrading its framework or toolchain.

### Maintainer setup

1. Create the public Docker Hub repository `bezuidenhout/laravel-go` and the GitHub repository `mbezuidenhout/docker-laravel-go` if they do not already exist. In [Docker Hub security settings](https://app.docker.com/settings/personal-access-tokens), create a personal access token with **Read & Write** access (no Delete permission needed).
2. Open the [GitHub repository Actions secrets settings](https://github.com/mbezuidenhout/docker-laravel-go/settings/secrets/actions) and create a repository secret named `DOCKERHUB_TOKEN` with the token as its value. The workflow already uses Docker Hub username `bezuidenhout` and image name `bezuidenhout/laravel-go`.
3. Commit and push the workflow, Dockerfile, entrypoint, release-planning scripts and README to the GitHub repository's default branch. Enable GitHub Actions if needed.
4. Open **Actions → Build and publish Laravel Go → Run workflow** and check the first build. Subsequent scheduled runs check at minute 23 of every hour (UTC).

The scheduled workflow must be on the default branch. GitHub may delay scheduled jobs, and scheduled workflows in public repositories may be disabled after 60 days without repository activity. Re-enable them in the Actions tab if that happens.

Run the local release-planning tests without contacting the registry:

```bash
python3 -B -m unittest discover -s scripts -v
bash -n entrypoint.sh
```


## Development use only

This image is intended for local development. It runs `laravel dev`, enables live development tooling and automatically applies migrations. For production, use a separately configured deployment with a compiled Go application, built frontend assets, appropriate secrets management, disabled debug mode and a production HTTP/TLS configuration.

## Maintainer

Marius Bezuidenhout

## Resources

- [Laravel Go](https://github.com/laravel/go)
- [Official Go Docker image](https://hub.docker.com/_/golang)
- [Docker Compose documentation](https://docs.docker.com/compose/)
