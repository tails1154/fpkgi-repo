#!/usr/bin/env python3
"""Manage FPKGi catalog JSON files in this repository."""

import argparse
import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
CATEGORIES = {
    "games": "GAMES.json",
    "apps": "APPS.json",
    "updates": "UPDATES.json",
    "dlc": "DLC.json",
    "demos": "DEMOS.json",
    "homebrew": "HOMEBREW.json",
    "emulators": "EMULATORS.json",
    "themes": "THEMES.json",
    "ps1": "PS1.json",
    "ps2": "PS2.json",
    "psp": "PSP.json",
    "ps5": "PS5.json",
}
FIELDS = ("title_id", "region", "name", "version", "release", "size", "min_fw", "cover_url")


def category_file(category):
    try:
        return ROOT / CATEGORIES[category.lower()]
    except KeyError as exc:
        raise SystemExit(f"Unknown category: {category}. Choose from: {', '.join(CATEGORIES)}") from exc


def load(category):
    path = category_file(category)
    if not path.exists():
        return {"DATA": {}}
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON in {path.name}: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("DATA"), dict):
        raise SystemExit(f"{path.name} must contain an object with a DATA object")
    return data


def save(category, data):
    path = category_file(category)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def find_key(entries, selector):
    if selector in entries:
        return selector
    matches = [url for url, item in entries.items() if item.get("title_id") == selector]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        raise SystemExit(f"Selector matches multiple packages; use the exact package URL: {selector}")
    raise SystemExit(f"Package not found: {selector}")


def package_from_args(args, existing=None):
    item = dict(existing or {})
    if isinstance(item.get("size"), str) and item["size"].isdigit():
        item["size"] = int(item["size"])
    for field in FIELDS:
        value = getattr(args, field, None)
        if value is not None:
            if field == "size":
                try:
                    value = int(value)
                except ValueError as exc:
                    raise SystemExit("size must be an integer number of bytes") from exc
            item[field] = value
    required = ("title_id", "name", "version", "size", "min_fw")
    missing = [field for field in required if not item.get(field)]
    if missing:
        raise SystemExit("Missing required fields: " + ", ".join(missing))
    item.setdefault("region", None)
    item.setdefault("release", None)
    item.setdefault("cover_url", None)
    return item


def cmd_add(args):
    data = load(args.category)
    if args.url in data["DATA"] and not args.replace:
        raise SystemExit("That URL already exists; use --replace to overwrite it")
    data["DATA"][args.url] = package_from_args(args)
    save(args.category, data)
    print(f"Saved {args.category}: {args.url}")


def cmd_remove(args):
    data = load(args.category)
    key = find_key(data["DATA"], args.selector)
    del data["DATA"][key]
    save(args.category, data)
    print(f"Removed {args.category}: {key}")


def cmd_edit(args):
    data = load(args.category)
    old_key = find_key(data["DATA"], args.selector)
    item = package_from_args(args, data["DATA"][old_key])
    new_key = args.url or old_key
    if new_key != old_key and new_key in data["DATA"]:
        raise SystemExit("The replacement URL already exists")
    if new_key != old_key:
        del data["DATA"][old_key]
    data["DATA"][new_key] = item
    save(args.category, data)
    print(f"Updated {args.category}: {new_key}")


def cmd_list(args):
    data = load(args.category)
    for url, item in data["DATA"].items():
        print(f"{item.get('title_id', '?'):14} {item.get('name', '?')} | {url}")


def cmd_validate(args):
    categories = [args.category] if args.category else list(CATEGORIES)
    errors = 0
    for category in categories:
        data = load(category)
        for url, item in data["DATA"].items():
            for field in ("title_id", "name", "version", "size", "min_fw"):
                if not item.get(field):
                    print(f"{category}: {url}: missing {field}", file=sys.stderr)
                    errors += 1
            size = item.get("size")
            if not isinstance(size, int) and not (isinstance(size, str) and size.isdigit()):
                print(f"{category}: {url}: size must be an integer", file=sys.stderr)
                errors += 1
        print(f"{category}: {len(data['DATA'])} package(s) checked")
    if errors:
        raise SystemExit(f"Validation failed with {errors} error(s)")


def cmd_publish(args):
    cmd_validate(argparse.Namespace(category=None))
    subprocess.run(["git", "add", *[CATEGORIES[c] for c in CATEGORIES]], cwd=ROOT, check=True)
    status = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT)
    if status.returncode == 0:
        print("Nothing to publish")
        return
    subprocess.run(["git", "commit", "-m", args.message], cwd=ROOT, check=True)
    subprocess.run(["git", "push", "origin", "main"], cwd=ROOT, check=True)
    print("Published to GitHub Pages")


def add_fields(parser, required=False):
    parser.add_argument("--url", required=required, help="Direct package URL")
    for field in FIELDS:
        parser.add_argument(f"--{field.replace('_', '-')}", dest=field, help=f"Package {field}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    add = sub.add_parser("add", help="Add a package")
    add.add_argument("category")
    add_fields(add, required=True)
    add.add_argument("--replace", action="store_true")
    add.set_defaults(func=cmd_add)

    remove = sub.add_parser("remove", help="Remove a package by URL or title ID")
    remove.add_argument("category")
    remove.add_argument("selector")
    remove.set_defaults(func=cmd_remove)

    edit = sub.add_parser("edit", help="Edit a package by URL or title ID")
    edit.add_argument("category")
    edit.add_argument("selector")
    add_fields(edit)
    edit.set_defaults(func=cmd_edit)

    listing = sub.add_parser("list", help="List packages")
    listing.add_argument("category")
    listing.set_defaults(func=cmd_list)

    validate = sub.add_parser("validate", help="Validate catalogs")
    validate.add_argument("category", nargs="?")
    validate.set_defaults(func=cmd_validate)

    publish = sub.add_parser("publish", help="Validate, commit, and push catalog changes")
    publish.add_argument("-m", "--message", default="Update FPKGi catalogs")
    publish.set_defaults(func=cmd_publish)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
