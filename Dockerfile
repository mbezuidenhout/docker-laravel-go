ARG GO_IMAGE=golang:1-trixie
FROM ${GO_IMAGE}
LABEL maintainer="Marius Bezuidenhout <marius.bezuidenhout@gmail.com>"
ARG GO_VERSION=
ARG LARAVEL_VERSION=
ARG LARAVEL_SKELETON_TAG=
LABEL io.github.mbezuidenhout.go.version="${GO_VERSION}" \
      io.github.mbezuidenhout.laravel.version="${LARAVEL_VERSION}" \
      io.github.mbezuidenhout.laravel.skeleton="${LARAVEL_SKELETON_TAG}"

RUN bash -o pipefail -c 'curl -fsSL https://deb.nodesource.com/setup_24.x | bash -' \
    && apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        curl nodejs ca-certificates gnupg iproute2 openssl xz-utils \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd -g 1000 appuser && \
    useradd -u 1000 -g appuser -m -s /bin/bash appuser && \
    mkdir -p /laravel /opt/laravel-template /go/pkg/mod /go/bin /home/appuser/.cache/go-build && \
    chown -R appuser:appuser /laravel /opt/laravel-template /go /home/appuser/.cache

ENV HOME=/home/appuser \
    GOTOOLCHAIN=local \
    GOMODCACHE=/go/pkg/mod \
    GOCACHE=/home/appuser/.cache/go-build \
    PATH=/home/appuser/.laravel/bin:${PATH}

WORKDIR /laravel
USER appuser
RUN bash -o pipefail -c 'curl -fsSL https://laravel.com/install.sh | sh' && laravel --version

# Versioned CI builds package a starter and pin its exact Go framework module.
RUN bash -euo pipefail -c '\
    if [[ -n "$GO_VERSION" ]]; then \
        go version | grep -F "go version go$GO_VERSION "; \
    fi; \
    if [[ -n "$LARAVEL_VERSION" || -n "$LARAVEL_SKELETON_TAG" ]]; then \
        [[ "$LARAVEL_VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]; \
        [[ "$LARAVEL_SKELETON_TAG" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]; \
        curl -fsSL --retry 3 "https://github.com/laravel/go/archive/refs/tags/$LARAVEL_SKELETON_TAG.tar.gz" \
            | tar -xz --strip-components=1 -C /opt/laravel-template; \
        cd /opt/laravel-template; \
        go mod edit -require="go.laravel.com@v$LARAVEL_VERSION"; \
        go mod tidy; \
        test "$(go list -m -f "{{.Version}}" go.laravel.com)" = "v$LARAVEL_VERSION"; \
    fi'

COPY --chmod=755 entrypoint.sh /usr/local/bin/entrypoint.sh
ENTRYPOINT ["entrypoint.sh"]
CMD ["laravel"]
EXPOSE 5173 8000
