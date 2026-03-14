# Capacity Notes

[中文](capacity.md) | [English](capacity.en.md)

This document explains roughly how much data a single QR code can carry and why real GPG/OpenPGP private keys often need to be split across multiple QR images.

## 1. Theoretical Capacity of a Single QR Code

QR code capacity depends on:

- QR version, from Version 1 to Version 40
- Error correction level: `L`, `M`, `Q`, or `H`
- Encoding mode, such as numeric, alphanumeric, or byte mode

This project handles arbitrary text and binary data, so the relevant model is **byte mode**.

For a maximum-size `Version 40` QR code, the approximate byte-mode theoretical limits are:

- `L`: 2953 bytes
- `M`: 2331 bytes
- `Q`: 1663 bytes
- `H`: 1273 bytes

This project currently uses `M` error correction, so the single-QR theoretical limit is close to `2331 bytes`.
To leave room for JSON metadata, Base64 expansion, and encoder behavior, the project uses a more conservative default chunk size.

## 2. Why Theoretical Capacity Is Not the Same as Key Size

The theoretical QR capacity is not the same as the amount of original key data you can store directly, because the project adds overhead:

- The QR stores a structured payload rather than raw bytes
- The payload includes JSON metadata such as chunk index, total chunks, and format markers
- The compressed payload is then Base64-encoded

So even if a QR can theoretically hold `2331 bytes`, the usable space for original private key material is lower.

## 3. Why ASCII Armor Exceeds a Single QR More Easily

ASCII armor is not raw OpenPGP binary. It is:

- Binary key material
- Base64-encoded
- Wrapped with headers, footers, and a checksum

For the same key:

- A binary export is usually smaller
- An ASCII-armored export is usually larger

As a rough rule, ASCII armor typically increases size by about one third relative to raw binary, plus line breaks and wrapper text.

## 4. Typical GPG Private Key Sizes

GPG/OpenPGP private keys do not have a fixed size. The result depends on:

- Primary key algorithm and size
- Whether subkeys are included
- Number of user IDs
- Number of self-signatures, binding signatures, and other packets

Typical rough ranges:

- Smaller ASCII-armored private keys: about `2 KB` to `4 KB`
- Common full private key exports: about `4 KB` to `10 KB`
- More complex key material: `10 KB` to `20 KB+`

The binary form is usually smaller than the matching ASCII-armored export, but many real private keys still exceed the practical single-QR limit.

## 5. Why This Project Uses Multi-QR Output by Default

In real usage, these are common:

- One primary key plus one or more subkeys
- ASCII-armored exports
- A need for meaningful error correction instead of an extremely low QR protection level

That means “a single QR is enough” is not a reliable assumption. Multi-part output is the practical default.

This project:

- Converts the input to an internal binary representation
- Compresses and chunks it
- Writes an ordered set of QR PNG files

For example:

```text
key.001-of-003.png
key.002-of-003.png
key.003-of-003.png
```

## 6. Practical Advice

- If you want fewer QR images, prefer binary input
- If you want traditional readable key exchange, use ASCII armor
- Do not assume a real private key will fit in a single QR code
- For backup workflows, multiple QR images are expected and normal
