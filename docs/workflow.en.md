# Verification Workflow

[中文](workflow.md) | [English](workflow.en.md)

This document shows how to generate a test GPG key, convert it to QR codes, restore it, and verify the result.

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

The following commands generate a key pair in batch mode for testing only:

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
```

Confirm the file is ASCII armor:

```bash
head -n 5 /tmp/privatekey.asc
```

## 3. Convert the Key to QR Codes

```bash
mkdir -p /tmp/gpg-qr-images
gpg-qr encode --input /tmp/privatekey.asc --output /tmp/gpg-qr-images --write-manifest
```

`manifest.json` is only an optional verification artifact; the QR images alone are enough for recovery. Multiple QR images do not need to be named or supplied in order.

If the key is large, the output directory will contain multiple QR images, for example:

```bash
ls -1 /tmp/gpg-qr-images
```

## 4. Restore the Key from QR Codes

```bash
gpg-qr decode --input /tmp/gpg-qr-images --output /tmp/restored.asc --output-format armor --manifest /tmp/gpg-qr-images/manifest.json
```

Without `manifest.json`, you can still restore directly:

```bash
gpg-qr decode --input /tmp/gpg-qr-images --output /tmp/restored.asc --output-format armor
```

## 5. Verify the Restored Output

Run a text diff:

```bash
diff -u /tmp/privatekey.asc /tmp/restored.asc
```

You can also do a byte-for-byte check with `cmp`:

```bash
cmp /tmp/privatekey.asc /tmp/restored.asc
```

You can also let the project verify the result directly:

```bash
gpg-qr verify --input /tmp/gpg-qr-images --key /tmp/privatekey.asc --manifest /tmp/gpg-qr-images/manifest.json
```

For a printable cold backup, you can also export a PDF:

```bash
gpg-qr export-pdf --input /tmp/gpg-qr-images --output /tmp/gpg-qr-backup.pdf --manifest /tmp/gpg-qr-images/manifest.json --title "GPG Cold Backup"
```

## 6. Verify the Binary Format Path

If you also want to verify binary export and restore:

```bash
gpg --export-secret-keys FINGERPRINT_OR_LONG_KEY_ID > /tmp/privatekey.gpg
mkdir -p /tmp/gpg-qr-binary-images
gpg-qr encode --input /tmp/privatekey.gpg --input-format binary --output /tmp/gpg-qr-binary-images
gpg-qr decode --input /tmp/gpg-qr-binary-images --output /tmp/restored.gpg --output-format binary
cmp /tmp/privatekey.gpg /tmp/restored.gpg
```

## Notes

- `%no-protection` creates an unprotected test key and should only be used for temporary local verification
- Do not share screenshots or QR images of real private keys
- Large private keys being split into multiple QR images is expected
