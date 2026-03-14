# gpg-qr

[中文](README.md) | [English](README.en.md)

`gpg-qr` is an offline CLI tool for converting GPG/OpenPGP private keys to QR code images and reconstructing keys from QR codes.

Convert GPG private keys to QR images for paper backup and recovery.

<img src="docs/assets/demo-qrs/demo-privatekey.001-of-001.png" alt="demo qr" width="220" />

The [demo QR](docs/assets/demo-qrs/demo-privatekey.001-of-001.png) shown above corresponds to this [demo `.asc` file](docs/assets/demo-privatekey.asc); both are synthetic public demo data only.

This project exists to make it practical to store a private key on paper. One common reason for choosing paper backup is that well-preserved paper can outlast disks, tapes, USB drives, and many other storage media by a wide margin. For more background on why someone might want to keep key material on paper, see [paperkey](https://github.com/dmshaw/paperkey).

But if you simply print the armored private key text onto paper, getting it back into a computer later becomes awkward: you either rely on OCR devices or online OCR services, which can introduce recognition errors and possible data leakage, or you manually read and re-enter a very long string. This project solves that problem by turning the private key into QR codes that are better suited for printing on paper and later scanning back into a device.

Shortest demo:

```bash
rm -rf /tmp/demo-qrs
gpg-qr encode --input ./docs/assets/demo-privatekey.asc --output /tmp/demo-qrs
gpg-qr decode --input ./docs/assets/demo-qrs --output /tmp/demo-restored.asc --output-format armor
diff -u ./docs/assets/demo-privatekey.asc /tmp/demo-restored.asc
```

If `diff` prints nothing, the `.asc -> QR -> .asc` round trip is identical.

Note:
`manifest.json` is an optional verification file; QR images alone are sufficient for recovery.
If a key spans multiple QR images, the image files do not need to be named or supplied in order; as long as the full set of chunks is present, the tool reconstructs them by the embedded chunk index.

## Features

- ASCII-armored private key input and output
- Binary private key input and output
- Automatic chunking for large keys across multiple QR PNG files
- Reconstruction from a single QR image or a directory of QR images
- Optional `manifest.json` output with SHA-256, original size, and chunk count
- `inspect` and `verify` subcommands for easier validation
- `export-pdf` for generating a printable cold-backup PDF
- Built-in `-h`/`--help` support for the root command and subcommands

## Requirements

- Python 3.11+

## Installation

From the project root:

```bash
python -m pip install -e .
```

This installs the required Python runtime dependencies automatically.

Then run:

```bash
gpg-qr -h
```

Without installation, you can also use:

```bash
PYTHONPATH=src python -m gpg_qr -h
```

## Common Commands

Encode:

```bash
gpg-qr encode --input privatekey.asc --output ./qrs
```

Restore:

```bash
gpg-qr decode --input ./qrs --output restored.key
```

Export a printable PDF:

```bash
gpg-qr export-pdf --input ./qrs --output ./backup.pdf --manifest ./qrs/manifest.json --title "GPG Cold Backup" --page-size a4
```

Inspect metadata as JSON:

```bash
gpg-qr inspect --input ./qrs --json
```

## Testing

Run the unit tests:

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

GitHub Actions runs the test suite on every push and pull request.

For the full walkthrough and manual verification flow, see [docs/workflow.en.md](docs/workflow.en.md).
For QR capacity and chunking notes, see [docs/capacity.en.md](docs/capacity.en.md).
For command help, run `gpg-qr -h`.
For the installed version, run `gpg-qr --version`.

## License

This project is released under the MIT License. See [LICENSE](LICENSE).

This project was co-written by AI and humans.
