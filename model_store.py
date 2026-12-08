"""Find the language models downloaded to this Mac (the Hugging Face cache).

Used by the app's Local AI preferences (to offer the downloaded MLX models in a
dropdown) and by `tools/mt models` (to list and remove them).

Models are stored as big files in a shared "blobs" folder; each model folder
holds small pointers (links) to them. This module reads that layout without
changing anything.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

REPO_PREFIXES = ("models--", "datasets--", "spaces--")
MIN_AGE_SECONDS = 600

# MLX models that have been run through the benchmark on real meetings. Other
# models can be chosen too, but they are not labelled "tested".
TESTED_MLX_MODELS = (
    "Qwen/Qwen3-30B-A3B-MLX-6bit",
    "mlx-community/Qwen3.6-35B-A3B-OptiQ-4bit",
    "mlx-community/Qwen3.8-27B-4bit",
)

# Model types that have weights and a config but are not text models.
_NOT_LANGUAGE_MODELS = frozenset({"whisper"})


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


def _size(path: str) -> int:
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def _snapshot_entries(repo_path: Path) -> dict:
    """Map each file in the model's snapshots (relative name) to its real file."""
    found = {}
    snapshots = repo_path / "snapshots"
    if not snapshots.is_dir():
        return found
    for revision in sorted(snapshots.iterdir()):
        if not revision.is_dir():
            continue
        for root, _dirs, files in os.walk(revision):
            for name in files:
                full = os.path.join(root, name)
                found[os.path.relpath(full, revision)] = os.path.realpath(full)
    return found


class Repo:
    def __init__(self, path: Path):
        self.path = path
        self.kind = path.name.split("--", 1)[0]
        self.name = repo_name(path.name)
        self.entries = _snapshot_entries(path)
        self.files = set(self.entries.values())
        self.size = sum(_size(p) for p in self.files)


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


# ------------------------------------------------------------- MLX models


def _read_config(repo: Repo):
    real = repo.entries.get("config.json")
    if not real:
        return None
    try:
        data = json.loads(Path(real).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def is_mlx_language_model(repo: Repo) -> bool:
    """True for a downloaded MLX text model (not a voice or speech model)."""
    if repo.kind != "models":
        return False
    names = [name.lower() for name in repo.entries]
    if not any(name.endswith(".safetensors") for name in names):
        return False
    if not any(os.path.basename(name) in ("tokenizer.json", "tokenizer_config.json") for name in names):
        return False
    config = _read_config(repo)
    if not config or not config.get("model_type"):
        return False
    if str(config["model_type"]).lower() in _NOT_LANGUAGE_MODELS:
        return False
    return "mlx" in repo.name.lower() or "quantization" in config


def installed_mlx_models(hub=None) -> list:
    """The downloaded MLX language models: [{name, size_bytes}]."""
    hub = Path(hub) if hub is not None else cache_dir()
    repos, _unused = scan(hub)
    return [
        {"name": repo.name, "size_bytes": repo.size}
        for repo in repos
        if is_mlx_language_model(repo)
    ]


def mlx_model_choices(configured: str, hub=None) -> list:
    """Choices for the MLX model dropdown.

    The model currently in settings always comes first, even if it is not
    downloaded (it is then marked installed: false). The others follow by name.
    Each choice has name, label, size_bytes, installed, tested and in_use.
    """
    configured = (configured or "").strip()
    tested = {name.lower() for name in TESTED_MLX_MODELS}
    found = {item["name"].lower(): item for item in installed_mlx_models(hub)}

    choices = []
    for item in sorted(found.values(), key=lambda i: i["name"].lower()):
        choices.append(_choice(item["name"], item["size_bytes"], True, configured, tested))
    if configured and configured.lower() not in found:
        choices.append(_choice(configured, 0, False, configured, tested))

    choices.sort(key=lambda c: (not c["in_use"], c["name"].lower()))
    return choices


def _choice(name: str, size_bytes: int, installed: bool, configured: str, tested: set) -> dict:
    is_tested = name.lower() in tested
    notes = []
    if installed:
        notes.append(format_size(size_bytes))
    else:
        notes.append("not downloaded")
    if is_tested:
        notes.append("tested")
    return {
        "name": name,
        "label": f"{name} ({', '.join(notes)})",
        "size_bytes": size_bytes,
        "installed": installed,
        "tested": is_tested,
        "in_use": name.lower() == configured.lower(),
    }
