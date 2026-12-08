"""List and remove downloaded language models (the Hugging Face cache).

Usage:
    tools/mt models                    list the models, their sizes, and any unused files
    tools/mt models rm NAME [--yes]    remove one model (NAME as listed, e.g. org/model)
    tools/mt models clean [--yes]      remove leftover files that no model uses

Why this exists: models are stored as big files in a shared "blobs" folder, and
each model folder only holds small pointers to them. Deleting a model folder by
hand leaves its big files behind, using disk space for nothing. Removing a model
here deletes the pointers and the big files together, and `clean` finds
leftovers from earlier hand deletes.

Nothing is deleted without a confirmation (or --yes). The model the app is set
to use is never removed unless you add --force. Files modified in the last ten
minutes are left alone so a download in progress is not disturbed.
"""

import argparse
import os
import shutil
import sys
import time
from pathlib import Path

REPO_PREFIXES = ("models--", "datasets--", "spaces--")
MIN_AGE_SECONDS = 600


def cache_dir() -> Path:
    explicit = os.environ.get("HF_HUB_CACHE")
    if explicit:
        return Path(explicit).expanduser()
    home = os.environ.get("HF_HOME")
    if home:
        return Path(home).expanduser() / "hub"
    return Path.home() / ".cache" / "huggingface" / "hub"


def format_size(num_bytes: int) -> str:
    value = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1000 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1000
    return f"{value:.1f} GB"


def repo_name(directory_name: str) -> str:
    for prefix in REPO_PREFIXES:
        if directory_name.startswith(prefix):
            return directory_name[len(prefix):].replace("--", "/")
    return directory_name


class Repo:
    def __init__(self, path: Path):
        self.path = path
        self.kind = path.name.split("--", 1)[0]
        self.name = repo_name(path.name)
        self.files = _snapshot_files(path)
        self.size = sum(_size(p) for p in self.files)


def _size(path: str) -> int:
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def _snapshot_files(repo_path: Path) -> set:
    found = set()
    snapshots = repo_path / "snapshots"
    if not snapshots.is_dir():
        return found
    for root, _dirs, files in os.walk(snapshots):
        for name in files:
            found.add(os.path.realpath(os.path.join(root, name)))
    return found


def _blob_dirs(hub: Path, repos: list) -> list:
    dirs = [hub / "blobs"]
    dirs.extend(repo.path / "blobs" for repo in repos)
    return [d for d in dirs if d.is_dir()]


def scan(hub: Path, min_age: int = MIN_AGE_SECONDS):
    """Return (repos, unused): the repos and the (path, size) of files no repo uses."""
    repos = []
    if hub.is_dir():
        for path in sorted(hub.iterdir()):
            if path.is_dir() and path.name.startswith(REPO_PREFIXES):
                repos.append(Repo(path))
    used = set()
    for repo in repos:
        used |= repo.files
    unused = []
    now = time.time()
    for blobs in _blob_dirs(hub, repos):
        for root, _dirs, files in os.walk(blobs):
            for name in files:
                full = os.path.join(root, name)
                if name.startswith(".") or os.path.realpath(full) in used:
                    continue
                try:
                    age = now - os.path.getmtime(full)
                except OSError:
                    continue
                if age < min_age:
                    continue
                unused.append((full, _size(full)))
    return repos, unused


def in_use_model():
    """The model name the app is set to use, or None if it cannot be read."""
    try:
        root = str(Path(__file__).resolve().parents[2])
        if root not in sys.path:
            sys.path.insert(0, root)
        import config
        return str(config.MLX_MODEL)
    except Exception:
        return None


def _inside(hub: Path, path) -> bool:
    try:
        Path(path).resolve().relative_to(hub.resolve())
        return True
    except ValueError:
        return False


def _prune_empty_dirs(blobs: Path) -> None:
    if not blobs.is_dir():
        return
    for root, dirs, files in os.walk(blobs, topdown=False):
        if Path(root) != blobs and not dirs and not files:
            try:
                os.rmdir(root)
            except OSError:
                pass


def list_models(hub: Path, current, out, min_age: int = MIN_AGE_SECONDS) -> int:
    repos, unused = scan(hub, min_age)
    models = [r for r in repos if r.kind == "models"]
    print(f"Downloaded models in {hub}", file=out)
    if not models:
        print("  (none)", file=out)
    for repo in sorted(models, key=lambda r: -r.size):
        tag = ""
        if current and repo.name.lower() == current.lower():
            tag = "   <- the model the app uses"
        print(f"  {format_size(repo.size):>9}  {repo.name}{tag}", file=out)
    others = [r for r in repos if r.kind != "models"]
    if others:
        print(f"  (plus {len(others)} other item(s), {format_size(sum(r.size for r in others))})", file=out)
    print(f"Total in use: {format_size(sum(r.size for r in repos))}", file=out)
    if unused:
        print(
            f"Unused files: {len(unused)} file(s), {format_size(sum(s for _, s in unused))} "
            "that no model uses (leftovers). Remove them with: tools/mt models clean",
            file=out,
        )
    else:
        print("Unused files: none", file=out)
    return 0


def _find(repos: list, name: str):
    wanted = name.strip().lower()
    for repo in repos:
        if wanted in (repo.name.lower(), repo.path.name.lower()):
            return repo
    return None


def remove_model(hub: Path, name: str, current, out, ask, yes=False, force=False) -> int:
    repos, _ = scan(hub)
    repo = _find(repos, name)
    if repo is None:
        print(f"No downloaded model named {name!r}. Run `tools/mt models` to see the names.", file=out)
        return 1
    if current and repo.name.lower() == current.lower() and not force:
        print(
            f"{repo.name} is the model the app uses now. Change the model first "
            "(or add --force to remove it anyway).",
            file=out,
        )
        return 1
    others = set()
    for other in repos:
        if other is not repo:
            others |= other.files
    own = [f for f in repo.files if f not in others and not _inside_repo(repo, f)]
    freed = repo.size - sum(_size(f) for f in repo.files if f in others)
    print(f"About to remove {repo.name} ({format_size(freed)} freed).", file=out)
    if not yes and ask("Remove it? [y/N]: ").strip().lower() not in ("y", "yes"):
        print("Cancelled. Nothing was removed.", file=out)
        return 1
    for path in own:
        if _inside(hub, path):
            try:
                os.remove(path)
            except OSError:
                pass
    if _inside(hub, repo.path):
        shutil.rmtree(repo.path, ignore_errors=True)
    for blobs in _blob_dirs(hub, []):
        _prune_empty_dirs(blobs)
    print(f"Removed {repo.name}. Freed about {format_size(freed)}.", file=out)
    return 0


def _inside_repo(repo: Repo, path: str) -> bool:
    try:
        Path(path).resolve().relative_to(repo.path.resolve())
        return True
    except ValueError:
        return False


def clean(hub: Path, out, ask, yes=False, min_age: int = MIN_AGE_SECONDS) -> int:
    _, unused = scan(hub, min_age)
    if not unused:
        print("Nothing to clean: every file belongs to a downloaded model.", file=out)
        return 0
    total = sum(size for _, size in unused)
    print(f"Found {len(unused)} unused file(s), {format_size(total)}, that no model uses.", file=out)
    if not yes and ask("Remove them? [y/N]: ").strip().lower() not in ("y", "yes"):
        print("Cancelled. Nothing was removed.", file=out)
        return 1
    removed = 0
    for path, _size_value in unused:
        if _inside(hub, path):
            try:
                os.remove(path)
                removed += 1
            except OSError:
                pass
    repos, _ = scan(hub, min_age)
    for blobs in _blob_dirs(hub, repos):
        _prune_empty_dirs(blobs)
    print(f"Removed {removed} file(s). Freed about {format_size(total)}.", file=out)
    return 0


def main(argv=None, out=None, ask=input, current=None) -> int:
    out = out or sys.stdout
    parser = argparse.ArgumentParser(
        prog="tools/mt models",
        description="List and remove downloaded language models.",
    )
    parser.add_argument("--hub", help="Model cache folder (default: the Hugging Face cache)")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("list", help="List downloaded models (the default)")
    rm = sub.add_parser("rm", help="Remove one model")
    rm.add_argument("name", help="Model as listed, e.g. org/model")
    rm.add_argument("--yes", action="store_true", help="Do not ask for confirmation")
    rm.add_argument("--force", action="store_true", help="Allow removing the model the app uses")
    cl = sub.add_parser("clean", help="Remove leftover files that no model uses")
    cl.add_argument("--yes", action="store_true", help="Do not ask for confirmation")
    args = parser.parse_args(argv)

    hub = Path(args.hub).expanduser() if args.hub else cache_dir()
    if current is None:
        current = in_use_model()
    if args.command == "rm":
        return remove_model(hub, args.name, current, out, ask, yes=args.yes, force=args.force)
    if args.command == "clean":
        return clean(hub, out, ask, yes=args.yes)
    return list_models(hub, current, out)


if __name__ == "__main__":
    sys.exit(main())
