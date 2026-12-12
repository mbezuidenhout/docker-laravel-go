#!/usr/bin/env python3
"""Plan immutable Docker tags from published upstream versions."""
import json
import os
import re
import urllib.request

IMAGE = "bezuidenhout/laravel-go"
SEMVER = re.compile(r"\d+\.\d+\.\d+")
PAIR = re.compile(r"laravel-(\d+\.\d+\.\d+)-go-(\d+\.\d+\.\d+)")


def version(text):
    return tuple(map(int, text.split(".")))


def get(url):
    headers = {"User-Agent": "docker-laravel-go-release-monitor/1.0"}
    if url.startswith("https://api.github.com/"):
        headers["Accept"] = "application/vnd.github+json"
        if os.getenv("GH_TOKEN"):
            headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as response:
        return response.read()


def hub_tags(repo, query=""):
    url = f"https://hub.docker.com/v2/repositories/{repo}/tags/?page_size=100{query}"
    tags = {}
    while url:
        page = json.loads(get(url))
        tags.update({item["name"]: item for item in page["results"]})
        url = page["next"]
    return tags


def framework_versions():
    # The application starter is laravel/go, but the framework is a Go module.
    base = "https://proxy.golang.org/go.laravel.com/@v/"
    versions = {
        tag[1:] for tag in get(base + "list").decode().splitlines()
        if re.fullmatch(r"v\d+\.\d+\.\d+", tag)
    }
    frameworks = {}
    for v in versions:
        mod = get(base + f"v{v}.mod").decode()
        minimum = re.search(r"^go\s+(\d+\.\d+(?:\.\d+)?)\s*$", mod, re.M)
        if not minimum:
            raise ValueError(f"Missing Go version requirement for Laravel {v}")
        frameworks[v] = {"go_version": minimum.group(1)}
    return frameworks


def skeleton_versions():
    releases = []
    page = 1
    while True:
        items = json.loads(get(
            f"https://api.github.com/repos/laravel/go/releases?per_page=100&page={page}"
        ))
        for item in items:
            tag = item["tag_name"]
            if not item["draft"] and not item["prerelease"] and re.fullmatch(r"v\d+\.\d+\.\d+", tag):
                releases.append(tag)
        if len(items) < 100:
            return releases
        page += 1


def compatible_skeleton(framework, skeletons):
    # A skeleton patch may differ from the framework patch. Stay on the
    # corresponding framework major/minor release line.
    matching = [tag for tag in skeletons if version(tag[1:])[:2] == version(framework)[:2]]
    not_newer = [tag for tag in matching if version(tag[1:]) <= version(framework)]
    if not matching:
        raise ValueError(f"No published application skeleton for Laravel {framework}; retry later.")
    return max(not_newer, key=lambda tag: version(tag[1:])) if not_newer else min(
        matching, key=lambda tag: version(tag[1:])
    )


def make_plan(frameworks, gos, skeletons, existing):
    if not frameworks or not gos:
        raise ValueError("No eligible framework or Go releases were found.")
    latest_framework = max(frameworks, key=version)
    latest_go = max(gos, key=version)

    def supports(framework, go):
        minimum = frameworks[framework].get("go_version")
        if minimum:
            parts = minimum.split(".")
            return version(go) >= tuple(map(int, parts + ["0"] * (3 - len(parts))))
        return True

    def tag(framework, go):
        return f"laravel-{framework}-go-{go}"

    published = [match.groups() for name in existing if (match := PAIR.fullmatch(name))]
    pending = {(latest_framework, latest_go)}
    if published:
        seen_frameworks, seen_gos = map(set, zip(*published))
        # Catch releases missed between polls, starting at the first managed
        # versions. Do not backfill the entire pre-CI upstream history.
        for framework in frameworks:
            if version(framework) >= min(map(version, seen_frameworks)) and framework not in seen_frameworks:
                pending.add((framework, latest_go))
        for go in gos:
            if version(go) >= min(map(version, seen_gos)) and go not in seen_gos:
                compatible = [f for f in frameworks if supports(f, go)]
                if not compatible:
                    raise ValueError(f"No compatible framework found for Go {go}")
                pending.add((max(compatible, key=version), go))

    builds = []
    for framework, go in sorted(pending, key=lambda pair: (version(pair[0]), version(pair[1]))):
        if tag(framework, go) in existing:
            continue
        if not supports(framework, go):
            raise ValueError(f"Laravel {framework} needs a newer Go release; retry later.")
        builds.append({
            "framework": framework,
            "go": go,
            "skeleton": compatible_skeleton(framework, skeletons),
            "tag": tag(framework, go),
        })

    latest_tag = tag(latest_framework, latest_go)
    latest = existing.get("latest", {}).get("digest")
    versioned = existing.get(latest_tag, {}).get("digest")
    return {
        "matrix": {"include": builds},
        "has_builds": bool(builds),
        "latest_tag": latest_tag,
        "promote": latest_tag not in existing or not versioned or latest != versioned,
        "preserve_legacy": "latest" in existing and not published and "legacy-before-ci" not in existing,
    }


def main():
    frameworks = framework_versions()
    gos = {
        match.group(1)
        for name in hub_tags("library/golang", "&name=-trixie")
        if (match := re.fullmatch(r"(\d+\.\d+\.\d+)-trixie", name))
    }
    existing = hub_tags(IMAGE)
    plan = make_plan(frameworks, gos, skeleton_versions(), existing)
    print(json.dumps(plan, indent=2))
    with open(os.environ["GITHUB_OUTPUT"], "a") as output:
        for key, value in plan.items():
            output.write(f"{key}={value if isinstance(value, str) else json.dumps(value)}\n")


if __name__ == "__main__":
    main()
