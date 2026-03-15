# Verification Workflow

[中文](workflow.md) | [English](workflow.en.md)

This document shows how to generate a test GPG key, convert it to QR codes, display or print them, scan them into text fragments, then assemble and verify the result.

## Prerequisites

- `gpg` installed
- This project installed
- `diff` or `cmp` available

If the project is not installed yet:

```bash
cd /path/to/gpg-qr
python -m pip install -e .
```

## 1. Generate a Test Key

```bash
cat > /tmp/gpg-qr-batch.txt <<'EOF'
%no-protection
Key-Type: RSA
Key-Length: 2048
Subkey-Type: RSA
Subkey-Length: 2048
Name-Real: gpg-qr test
Name-Email: gpg-qr-test@example.com
Expire-Date: 0
EOF

gpg --batch --generate-key /tmp/gpg-qr-batch.txt
```

List the generated key:

```bash
gpg --list-secret-keys --keyid-format long
```

Note the long key ID from the output, or the fingerprint:

```text
sec   rsa2048/43E1CB346FDB1D22 2026-03-14 [SC]
      0A5D68CCA2E80D15D70DA4E243E1CB346FDB1D22
uid                 [ultimate] gpg-qr test <gpg-qr-test@example.com>
```

- `43E1CB346FDB1D22` is the long key ID
- `0A5D68CCA2E80D15D70DA4E243E1CB346FDB1D22` is the fingerprint

## 2. Export an ASCII-Armored Private Key

```bash
gpg --export-secret-keys --armor FINGERPRINT_OR_LONG_KEY_ID > /tmp/privatekey.asc
head -n 5 /tmp/privatekey.asc
```

## 3. Convert the Key to QR Codes

```bash
mkdir -p /tmp/gpg-qr-images
gpg-qr encode --input /tmp/privatekey.asc --output /tmp/gpg-qr-images --write-manifest
ls -1 /tmp/gpg-qr-images
```

`manifest.json` is only an optional verification artifact.

## 4. Display or Print the QR Codes

Open the generated QR images on your computer screen, or print them on paper. Using a phone to scan the QR codes from your screen is a perfectly valid manual end-to-end test.
If those images or any exported PDF only exist for printing onto paper, delete them from the computer as soon as printing is complete.

## 5. Scan the QR Codes with a Device

Use a phone, computer, or another device to scan the QR codes and save each scanned text fragment.
Those scan results are JSON text; files such as `payload-001.txt` simply store one JSON string returned by one scan.

For example, store one scanned payload per file:

```text
/tmp/scanned-payloads/
├── payload-001.txt
├── payload-002.txt
└── payload-003.txt
```

These payload files do not need to be named or supplied in order; the full set is enough.

## 6. Assemble the Key

```bash
gpg-qr assemble --input /tmp/scanned-payloads --output /tmp/restored.asc --output-format armor --manifest /tmp/gpg-qr-images/manifest.json
```

Without `manifest.json`:

```bash
gpg-qr assemble --input /tmp/scanned-payloads --output /tmp/restored.asc --output-format armor
```

## 7. Verify the Restored Output

```bash
diff -u /tmp/privatekey.asc /tmp/restored.asc
cmp /tmp/privatekey.asc /tmp/restored.asc
gpg-qr verify --input /tmp/scanned-payloads --key /tmp/privatekey.asc --manifest /tmp/gpg-qr-images/manifest.json
```

For a printable cold backup PDF:

```bash
gpg-qr export-pdf --input /tmp/gpg-qr-images --output /tmp/gpg-qr-backup.pdf --manifest /tmp/gpg-qr-images/manifest.json --title "GPG Cold Backup"
```

## 8. Verify the Binary Format Path

```bash
gpg --export-secret-keys FINGERPRINT_OR_LONG_KEY_ID > /tmp/privatekey.gpg
mkdir -p /tmp/gpg-qr-binary-images
gpg-qr encode --input /tmp/privatekey.gpg --input-format binary --output /tmp/gpg-qr-binary-images
gpg-qr assemble --input /tmp/scanned-payloads-binary --output /tmp/restored.gpg --output-format binary
cmp /tmp/privatekey.gpg /tmp/restored.gpg
```

## Notes

- `%no-protection` creates an unprotected test key and should only be used for temporary local verification
- Do not share screenshots or QR images of real private keys
- If QR images, PDFs, or exported key files are only intermediate artifacts, delete them when you are done
- Large private keys being split into multiple QR images is expected
