from __future__ import annotations

import subprocess
import sys
import unittest
import json
import os
import random
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from gpg_qr import armor_to_binary, binary_to_armor, build_manifest, decode_payloads, make_qr_payloads


SAMPLE_BINARY = bytes(range(256)) * 8
PROJECT_ROOT = Path(__file__).resolve().parents[1]
GPG_BIN = shutil.which("gpg")


def merge_env(extra: dict[str, str]) -> dict[str, str]:
    env = os.environ.copy()
    env.update(extra)
    return env


def write_payload_texts(directory: Path, payloads: list[str], shuffle: bool = False) -> None:
    items = list(payloads)
    if shuffle:
        random.Random(7).shuffle(items)
    for index, payload in enumerate(items, start=1):
        (directory / f"payload-{index:03d}.txt").write_text(payload + "\n", encoding="utf-8")


class GpgQrTests(unittest.TestCase):
    def test_cli_version(self) -> None:
        result = subprocess.run(
            [sys.executable, "-m", "gpg_qr", "--version"],
            cwd=PROJECT_ROOT,
            env={"PYTHONPATH": str(PROJECT_ROOT / "src")},
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("gpg-qr 0.2.0", result.stdout)

    def test_armor_roundtrip(self) -> None:
        armored = binary_to_armor(SAMPLE_BINARY)
        self.assertEqual(armor_to_binary(armored), SAMPLE_BINARY)

    def test_chunk_roundtrip(self) -> None:
        payloads = make_qr_payloads(SAMPLE_BINARY, "armor", chunk_size=100)
        decoded, metadata = decode_payloads(payloads)
        self.assertEqual(decoded.binary_data, SAMPLE_BINARY)
        self.assertEqual(decoded.source_format, "armor")
        self.assertEqual(metadata.original_size, len(SAMPLE_BINARY))

    def test_manifest_roundtrip(self) -> None:
        manifest = build_manifest(SAMPLE_BINARY, "binary", chunk_count=3)
        self.assertEqual(manifest.source_format, "binary")
        self.assertEqual(manifest.original_size, len(SAMPLE_BINARY))
        self.assertEqual(len(manifest.sha256), 64)

    def test_decode_payloads_fails_on_missing_chunk(self) -> None:
        payloads = make_qr_payloads(SAMPLE_BINARY, "armor", chunk_size=50)
        with self.assertRaisesRegex(Exception, "missing"):
            decode_payloads(payloads[:-1])

    def test_decode_payloads_fails_on_mixed_sets(self) -> None:
        left = make_qr_payloads(SAMPLE_BINARY * 2, "armor", chunk_size=120)
        right = make_qr_payloads(SAMPLE_BINARY[::-1] * 2, "armor", chunk_size=120)
        with self.assertRaisesRegex(Exception, "SHA-256 metadata does not match"):
            decode_payloads([left[0], right[1]])

    def test_decode_payloads_fails_on_duplicate_chunk(self) -> None:
        payloads = make_qr_payloads(SAMPLE_BINARY * 2, "armor", chunk_size=120)
        with self.assertRaisesRegex(Exception, "incomplete"):
            decode_payloads([payloads[0], payloads[0]])

    def test_cli_encode_assemble_roundtrip(self) -> None:
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            key_path = tmp_path / "key.asc"
            qr_dir = tmp_path / "qrs"
            payload_dir = tmp_path / "payloads"
            output_path = tmp_path / "assembled.asc"
            manifest_path = qr_dir / "manifest.json"
            key_path.write_text(binary_to_armor(SAMPLE_BINARY), encoding="utf-8")
            payload_dir.mkdir()

            env = {"PYTHONPATH": str(PROJECT_ROOT / "src")}
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "gpg_qr",
                    "encode",
                    "--input",
                    str(key_path),
                    "--output",
                    str(qr_dir),
                    "--write-manifest",
                ],
                cwd=PROJECT_ROOT,
                check=True,
                env=env,
            )
            payloads = make_qr_payloads(SAMPLE_BINARY, "armor")
            write_payload_texts(payload_dir, payloads)
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "gpg_qr",
                    "assemble",
                    "--input",
                    str(payload_dir),
                    "--output",
                    str(output_path),
                    "--output-format",
                    "armor",
                    "--manifest",
                    str(manifest_path),
                ],
                cwd=PROJECT_ROOT,
                check=True,
                env=env,
            )

            self.assertEqual(output_path.read_text(encoding="utf-8"), key_path.read_text(encoding="utf-8"))
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["source_format"], "armor")
            self.assertGreaterEqual(manifest["chunk_count"], 1)

    def test_cli_assemble_roundtrip_from_single_multiline_payload_file(self) -> None:
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            key_path = tmp_path / "key.asc"
            payload_file = tmp_path / "payloads.txt"
            output_path = tmp_path / "assembled.asc"
            key_path.write_text(binary_to_armor(SAMPLE_BINARY * 2), encoding="utf-8")
            payloads = make_qr_payloads(SAMPLE_BINARY * 2, "armor", chunk_size=100)
            payload_file.write_text("\n".join(payloads) + "\n", encoding="utf-8")

            env = {"PYTHONPATH": str(PROJECT_ROOT / "src")}
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "gpg_qr",
                    "assemble",
                    "--input",
                    str(payload_file),
                    "--output",
                    str(output_path),
                    "--output-format",
                    "armor",
                ],
                cwd=PROJECT_ROOT,
                check=True,
                env=env,
            )

            self.assertEqual(output_path.read_text(encoding="utf-8"), key_path.read_text(encoding="utf-8"))

    def test_cli_assemble_ignores_manifest_and_unrelated_files(self) -> None:
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            key_path = tmp_path / "key.asc"
            payload_dir = tmp_path / "payloads"
            output_path = tmp_path / "assembled.asc"
            key_path.write_text(binary_to_armor(SAMPLE_BINARY * 2), encoding="utf-8")
            payload_dir.mkdir()

            payloads = make_qr_payloads(SAMPLE_BINARY * 2, "armor", chunk_size=100)
            write_payload_texts(payload_dir, payloads)
            (payload_dir / "manifest.json").write_text("{\"ignored\":true}\n", encoding="utf-8")
            (payload_dir / "notes.md").write_text("ignore me\n", encoding="utf-8")

            env = {"PYTHONPATH": str(PROJECT_ROOT / "src")}
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "gpg_qr",
                    "assemble",
                    "--input",
                    str(payload_dir),
                    "--output",
                    str(output_path),
                    "--output-format",
                    "armor",
                ],
                cwd=PROJECT_ROOT,
                check=True,
                env=env,
            )

            self.assertEqual(output_path.read_text(encoding="utf-8"), key_path.read_text(encoding="utf-8"))

    def test_cli_binary_encode_assemble_roundtrip(self) -> None:
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            key_path = tmp_path / "key.gpg"
            payload_dir = tmp_path / "payloads"
            output_path = tmp_path / "assembled.gpg"
            payload_dir.mkdir()
            key_path.write_bytes(SAMPLE_BINARY * 2)
            payloads = make_qr_payloads(SAMPLE_BINARY * 2, "binary", chunk_size=100)
            write_payload_texts(payload_dir, payloads, shuffle=True)

            env = {"PYTHONPATH": str(PROJECT_ROOT / "src")}
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "gpg_qr",
                    "assemble",
                    "--input",
                    str(payload_dir),
                    "--output",
                    str(output_path),
                    "--output-format",
                    "binary",
                ],
                cwd=PROJECT_ROOT,
                check=True,
                env=env,
            )

            self.assertEqual(output_path.read_bytes(), key_path.read_bytes())

    def test_cli_inspect_and_verify(self) -> None:
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            key_path = tmp_path / "key.asc"
            qr_dir = tmp_path / "qrs"
            manifest_path = qr_dir / "manifest.json"
            payload_dir = tmp_path / "payloads"
            key_path.write_text(binary_to_armor(SAMPLE_BINARY), encoding="utf-8")
            payload_dir.mkdir()

            env = {"PYTHONPATH": str(PROJECT_ROOT / "src")}
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "gpg_qr",
                    "encode",
                    "--input",
                    str(key_path),
                    "--output",
                    str(qr_dir),
                    "--write-manifest",
                ],
                cwd=PROJECT_ROOT,
                check=True,
                env=env,
            )
            payloads = make_qr_payloads(SAMPLE_BINARY, "armor")
            write_payload_texts(payload_dir, payloads)
            inspect = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "gpg_qr",
                    "inspect",
                    "--input",
                    str(payload_dir),
                    "--manifest",
                    str(manifest_path),
                ],
                cwd=PROJECT_ROOT,
                check=True,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertIn("manifest_verified: True", inspect.stdout)
            inspect_json = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "gpg_qr",
                    "inspect",
                    "--input",
                    str(payload_dir),
                    "--manifest",
                    str(manifest_path),
                    "--json",
                ],
                cwd=PROJECT_ROOT,
                check=True,
                env=env,
                capture_output=True,
                text=True,
            )
            inspect_data = json.loads(inspect_json.stdout)
            self.assertEqual(inspect_data["source_format"], "armor")
            self.assertEqual(inspect_data["manifest_verified"], True)
            verify = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "gpg_qr",
                    "verify",
                    "--input",
                    str(payload_dir),
                    "--key",
                    str(key_path),
                    "--manifest",
                    str(manifest_path),
                ],
                cwd=PROJECT_ROOT,
                check=True,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertIn("Verification succeeded", verify.stdout)
            verify_json = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "gpg_qr",
                    "verify",
                    "--input",
                    str(payload_dir),
                    "--key",
                    str(key_path),
                    "--manifest",
                    str(manifest_path),
                    "--json",
                ],
                cwd=PROJECT_ROOT,
                check=True,
                env=env,
                capture_output=True,
                text=True,
            )
            verify_data = json.loads(verify_json.stdout)
            self.assertEqual(verify_data["verified"], True)
            self.assertEqual(verify_data["source_format"], "armor")

    def test_cli_export_pdf(self) -> None:
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            key_path = tmp_path / "key.asc"
            qr_dir = tmp_path / "qrs"
            manifest_path = qr_dir / "manifest.json"
            payload_dir = tmp_path / "payloads"
            pdf_path = tmp_path / "backup.pdf"
            key_path.write_text(binary_to_armor(SAMPLE_BINARY), encoding="utf-8")
            payload_dir.mkdir()

            env = {"PYTHONPATH": str(PROJECT_ROOT / "src")}
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "gpg_qr",
                    "encode",
                    "--input",
                    str(key_path),
                    "--output",
                    str(qr_dir),
                    "--write-manifest",
                ],
                cwd=PROJECT_ROOT,
                check=True,
                env=env,
            )
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "gpg_qr",
                    "export-pdf",
                    "--input",
                    str(qr_dir),
                    "--output",
                    str(pdf_path),
                    "--manifest",
                    str(manifest_path),
                    "--title",
                    "Cold Backup Test",
                    "--columns",
                    "1",
                    "--rows",
                    "2",
                    "--page-size",
                    "letter",
                    "--hide-filenames",
                    "--page-numbers",
                ],
                cwd=PROJECT_ROOT,
                check=True,
                env=env,
            )

            self.assertTrue(pdf_path.exists())
            self.assertGreater(pdf_path.stat().st_size, 0)

    def test_cli_assemble_fails_with_corrupted_manifest(self) -> None:
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            key_path = tmp_path / "key.asc"
            qr_dir = tmp_path / "qrs"
            payload_dir = tmp_path / "payloads"
            output_path = tmp_path / "assembled.asc"
            manifest_path = qr_dir / "manifest.json"
            key_path.write_text(binary_to_armor(SAMPLE_BINARY), encoding="utf-8")
            payload_dir.mkdir()

            env = {"PYTHONPATH": str(PROJECT_ROOT / "src")}
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "gpg_qr",
                    "encode",
                    "--input",
                    str(key_path),
                    "--output",
                    str(qr_dir),
                    "--write-manifest",
                ],
                cwd=PROJECT_ROOT,
                check=True,
                env=env,
            )
            payloads = make_qr_payloads(SAMPLE_BINARY, "armor")
            write_payload_texts(payload_dir, payloads)
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["sha256"] = "0" * 64
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "gpg_qr",
                    "assemble",
                    "--input",
                    str(payload_dir),
                    "--output",
                    str(output_path),
                    "--output-format",
                    "armor",
                    "--manifest",
                    str(manifest_path),
                ],
                cwd=PROJECT_ROOT,
                env=env,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Manifest SHA-256 does not match", result.stderr)

    def test_cli_verify_fails_for_wrong_key(self) -> None:
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            key_path = tmp_path / "key.asc"
            wrong_key_path = tmp_path / "wrong.asc"
            qr_dir = tmp_path / "qrs"
            payload_dir = tmp_path / "payloads"
            manifest_path = qr_dir / "manifest.json"
            key_path.write_text(binary_to_armor(SAMPLE_BINARY), encoding="utf-8")
            wrong_key_path.write_text(binary_to_armor(SAMPLE_BINARY[::-1]), encoding="utf-8")
            payload_dir.mkdir()

            env = {"PYTHONPATH": str(PROJECT_ROOT / "src")}
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "gpg_qr",
                    "encode",
                    "--input",
                    str(key_path),
                    "--output",
                    str(qr_dir),
                    "--write-manifest",
                ],
                cwd=PROJECT_ROOT,
                check=True,
                env=env,
            )
            payloads = make_qr_payloads(SAMPLE_BINARY, "armor")
            write_payload_texts(payload_dir, payloads)

            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "gpg_qr",
                    "verify",
                    "--input",
                    str(payload_dir),
                    "--key",
                    str(wrong_key_path),
                    "--manifest",
                    str(manifest_path),
                ],
                cwd=PROJECT_ROOT,
                env=env,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Decoded key does not match", result.stderr)
            verify_json = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "gpg_qr",
                    "verify",
                    "--input",
                    str(payload_dir),
                    "--key",
                    str(wrong_key_path),
                    "--manifest",
                    str(manifest_path),
                    "--json",
                ],
                cwd=PROJECT_ROOT,
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(verify_json.returncode, 0)
            self.assertIn("Decoded key does not match", verify_json.stderr)

    def test_cli_assemble_fails_when_payload_chunk_missing(self) -> None:
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            key_path = tmp_path / "key.asc"
            payload_dir = tmp_path / "payloads"
            output_path = tmp_path / "assembled.asc"
            key_path.write_text(binary_to_armor(SAMPLE_BINARY * 3), encoding="utf-8")
            payload_dir.mkdir()

            env = {"PYTHONPATH": str(PROJECT_ROOT / "src")}
            payloads = make_qr_payloads(SAMPLE_BINARY * 3, "armor", chunk_size=100)
            write_payload_texts(payload_dir, payloads)
            txts = sorted(payload_dir.glob("*.txt"))
            self.assertGreater(len(txts), 1)
            txts[-1].unlink()

            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "gpg_qr",
                    "assemble",
                    "--input",
                    str(payload_dir),
                    "--output",
                    str(output_path),
                ],
                cwd=PROJECT_ROOT,
                env=env,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("missing", result.stderr)

    def test_cli_assemble_succeeds_with_renamed_shuffled_payloads(self) -> None:
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            key_path = tmp_path / "key.asc"
            payload_dir = tmp_path / "payloads"
            shuffled_dir = tmp_path / "shuffled"
            output_path = tmp_path / "assembled.asc"
            key_path.write_text(binary_to_armor(SAMPLE_BINARY * 3), encoding="utf-8")
            payload_dir.mkdir()
            shuffled_dir.mkdir()

            env = {"PYTHONPATH": str(PROJECT_ROOT / "src")}
            payloads = make_qr_payloads(SAMPLE_BINARY * 3, "armor", chunk_size=100)
            write_payload_texts(payload_dir, payloads, shuffle=True)
            txts = sorted(payload_dir.glob("*.txt"))
            for index, txt in enumerate(txts, start=1):
                txt.rename(shuffled_dir / f"renamed-{index:03d}.txt")

            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "gpg_qr",
                    "assemble",
                    "--input",
                    str(shuffled_dir),
                    "--output",
                    str(output_path),
                    "--output-format",
                    "armor",
                ],
                cwd=PROJECT_ROOT,
                check=True,
                env=env,
            )

            self.assertEqual(output_path.read_text(encoding="utf-8"), key_path.read_text(encoding="utf-8"))

    def test_cli_assemble_fails_with_mixed_payload_sets(self) -> None:
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            payload_dir = tmp_path / "payloads"
            output_path = tmp_path / "assembled.asc"
            payload_dir.mkdir()

            left = make_qr_payloads(SAMPLE_BINARY * 2, "armor", chunk_size=120)
            right = make_qr_payloads(SAMPLE_BINARY[::-1] * 2, "armor", chunk_size=120)
            (payload_dir / "left-1.txt").write_text(left[0] + "\n", encoding="utf-8")
            (payload_dir / "right-2.txt").write_text(right[1] + "\n", encoding="utf-8")

            env = {"PYTHONPATH": str(PROJECT_ROOT / "src")}
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "gpg_qr",
                    "assemble",
                    "--input",
                    str(payload_dir),
                    "--output",
                    str(output_path),
                ],
                cwd=PROJECT_ROOT,
                env=env,
                capture_output=True,
                text=True,
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertIn("SHA-256 metadata does not match", result.stderr)

    @unittest.skipUnless(GPG_BIN is not None, "gpg is required for real-key integration test")
    def test_real_gpg_private_key_roundtrip(self) -> None:
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            gnupg_home = tmp_path / "gnupg-home"
            gnupg_home.mkdir(mode=0o700)
            batch_path = tmp_path / "gpg-batch.txt"
            original_key_path = tmp_path / "real-key.asc"
            restored_key_path = tmp_path / "restored-real-key.asc"
            qr_dir = tmp_path / "real-key-qrs"
            manifest_path = qr_dir / "manifest.json"
            payload_dir = tmp_path / "payloads"

            batch_path.write_text(
                "\n".join(
                    [
                        "%no-protection",
                        "Key-Type: RSA",
                        "Key-Length: 2048",
                        "Subkey-Type: RSA",
                        "Subkey-Length: 2048",
                        "Name-Real: gpg-qr test",
                        "Name-Email: gpg-qr-test@example.com",
                        "Expire-Date: 0",
                        "",
                    ]
                ),
                encoding="utf-8",
            )

            gpg_env = merge_env({"GNUPGHOME": str(gnupg_home)})
            subprocess.run(
                [GPG_BIN, "--batch", "--generate-key", str(batch_path)],
                check=True,
                env=gpg_env,
                capture_output=True,
                text=True,
            )
            key_list = subprocess.run(
                [GPG_BIN, "--list-secret-keys", "--with-colons"],
                check=True,
                env=gpg_env,
                capture_output=True,
                text=True,
            )
            fingerprints = [line.split(":")[9] for line in key_list.stdout.splitlines() if line.startswith("fpr:")]
            self.assertTrue(fingerprints, "expected at least one generated key fingerprint")
            fingerprint = fingerprints[0]
            export = subprocess.run(
                [GPG_BIN, "--export-secret-keys", "--armor", fingerprint],
                check=True,
                env=gpg_env,
                capture_output=True,
                text=True,
            )
            original_key_path.write_text(export.stdout, encoding="utf-8")

            tool_env = merge_env({"PYTHONPATH": str(PROJECT_ROOT / "src")})
            payload_dir.mkdir()
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "gpg_qr",
                    "encode",
                    "--input",
                    str(original_key_path),
                    "--output",
                    str(qr_dir),
                    "--write-manifest",
                ],
                cwd=PROJECT_ROOT,
                check=True,
                env=tool_env,
            )
            payloads = make_qr_payloads(armor_to_binary(original_key_path.read_text(encoding="utf-8")), "armor")
            write_payload_texts(payload_dir, payloads, shuffle=True)
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "gpg_qr",
                    "assemble",
                    "--input",
                    str(payload_dir),
                    "--output",
                    str(restored_key_path),
                    "--output-format",
                    "armor",
                    "--manifest",
                    str(manifest_path),
                ],
                cwd=PROJECT_ROOT,
                check=True,
                env=tool_env,
            )
            verify = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "gpg_qr",
                    "verify",
                    "--input",
                    str(payload_dir),
                    "--key",
                    str(original_key_path),
                    "--manifest",
                    str(manifest_path),
                ],
                cwd=PROJECT_ROOT,
                check=True,
                env=tool_env,
                capture_output=True,
                text=True,
            )

            self.assertEqual(
                restored_key_path.read_text(encoding="utf-8"),
                original_key_path.read_text(encoding="utf-8"),
            )
            self.assertIn("Verification succeeded", verify.stdout)


if __name__ == "__main__":
    unittest.main()
