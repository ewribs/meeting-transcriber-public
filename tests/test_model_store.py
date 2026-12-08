import json
import os
import tempfile
import unittest
from pathlib import Path

import model_store as ms


def _make_repo(hub, name, files, config=None):
    """Create a fake downloaded model. files: names inside the snapshot."""
    directory = hub / ("models--" + name.replace("/", "--"))
    snap = directory / "snapshots" / "rev1"
    blobs = hub / "blobs"
    blobs.mkdir(parents=True, exist_ok=True)
    snap.mkdir(parents=True, exist_ok=True)
    for index, file_name in enumerate(files):
        blob = blobs / f"{name.replace('/', '_')}_{index}"
        if file_name == "config.json" and config is not None:
            blob.write_text(json.dumps(config))
        else:
            blob.write_bytes(b"x" * 100)
        old = 1_000_000_000
        os.utime(blob, (old, old))
        os.symlink(blob, snap / file_name)


MLX_FILES = ["config.json", "model.safetensors", "tokenizer.json"]


class ModelStoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.hub = Path(self._tmp.name) / "hub"
        self.hub.mkdir()

    def names(self, hub=None):
        return [m["name"] for m in ms.installed_mlx_models(hub or self.hub)]

    def test_finds_mlx_language_models_by_name(self):
        _make_repo(self.hub, "mlx-community/Some-Model-4bit", MLX_FILES, {"model_type": "qwen3"})
        _make_repo(self.hub, "Qwen/Other-MLX-6bit", MLX_FILES, {"model_type": "qwen3_moe"})
        self.assertEqual(sorted(self.names()), ["Qwen/Other-MLX-6bit", "mlx-community/Some-Model-4bit"])

    def test_a_quantization_setting_also_counts_as_mlx(self):
        _make_repo(self.hub, "someone/Converted", MLX_FILES, {"model_type": "llama", "quantization": {"bits": 4}})
        self.assertEqual(self.names(), ["someone/Converted"])

    def test_plain_models_without_mlx_markers_are_left_out(self):
        _make_repo(self.hub, "someone/Plain", MLX_FILES, {"model_type": "llama"})
        self.assertEqual(self.names(), [])

    def test_voice_and_speech_models_are_left_out(self):
        _make_repo(self.hub, "pyannote/segmentation-3.0", ["config.yaml", "pytorch_model.bin"])
        _make_repo(self.hub, "mlx-community/whisper-small-mlx", MLX_FILES, {"model_type": "whisper"})
        self.assertEqual(self.names(), [])

    def test_missing_tokenizer_or_weights_or_config_is_left_out(self):
        _make_repo(self.hub, "mlx-community/NoTok", ["config.json", "model.safetensors"], {"model_type": "x"})
        _make_repo(self.hub, "mlx-community/NoWeights", ["config.json", "tokenizer.json"], {"model_type": "x"})
        _make_repo(self.hub, "mlx-community/NoType", MLX_FILES, {"other": 1})
        self.assertEqual(self.names(), [])

    def test_unreadable_config_does_not_break_the_scan(self):
        _make_repo(self.hub, "mlx-community/Broken", MLX_FILES, None)  # config.json is not JSON
        self.assertEqual(self.names(), [])

    def test_missing_cache_folder_gives_an_empty_list(self):
        self.assertEqual(ms.installed_mlx_models(Path(self._tmp.name) / "nope"), [])

    def test_choices_put_the_current_model_first_and_mark_tested(self):
        _make_repo(self.hub, "Qwen/Qwen3-30B-A3B-MLX-6bit", MLX_FILES, {"model_type": "qwen3_moe"})
        _make_repo(self.hub, "mlx-community/Zeta-4bit", MLX_FILES, {"model_type": "x"})
        _make_repo(self.hub, "mlx-community/Alpha-4bit", MLX_FILES, {"model_type": "x"})
        choices = ms.mlx_model_choices("mlx-community/Zeta-4bit", self.hub)
        self.assertEqual(
            [c["name"] for c in choices],
            ["mlx-community/Zeta-4bit", "mlx-community/Alpha-4bit", "Qwen/Qwen3-30B-A3B-MLX-6bit"],
        )
        self.assertTrue(choices[0]["in_use"])
        self.assertFalse(choices[1]["in_use"])
        self.assertTrue(choices[2]["tested"])
        self.assertFalse(choices[1]["tested"])
        self.assertEqual(
            choices[2]["label"],
            "Qwen/Qwen3-30B-A3B-MLX-6bit (%s, tested)" % ms.format_size(choices[2]["size_bytes"]),
        )
        self.assertGreater(choices[2]["size_bytes"], 0)

    def test_a_configured_model_that_is_not_downloaded_is_still_listed(self):
        _make_repo(self.hub, "mlx-community/Alpha-4bit", MLX_FILES, {"model_type": "x"})
        choices = ms.mlx_model_choices("mlx-community/Missing-4bit", self.hub)
        self.assertEqual(choices[0]["name"], "mlx-community/Missing-4bit")
        self.assertFalse(choices[0]["installed"])
        self.assertTrue(choices[0]["in_use"])
        self.assertIn("not downloaded", choices[0]["label"])
        self.assertEqual(choices[1]["name"], "mlx-community/Alpha-4bit")

    def test_name_matching_ignores_letter_case(self):
        _make_repo(self.hub, "Qwen/Qwen3-30B-A3B-MLX-6bit", MLX_FILES, {"model_type": "x"})
        choices = ms.mlx_model_choices("qwen/qwen3-30b-a3b-mlx-6bit", self.hub)
        self.assertEqual(len(choices), 1)
        self.assertTrue(choices[0]["in_use"])

    def test_no_current_model_and_nothing_downloaded(self):
        self.assertEqual(ms.mlx_model_choices("", self.hub), [])


if __name__ == "__main__":
    unittest.main()
