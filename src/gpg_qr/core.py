from __future__ import annotations

import base64
import hashlib
import json
import math
import re
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import qrcode
from PIL import Image, ImageDraw, ImageFont


ARMOR_HEADER = "-----BEGIN PGP PRIVATE KEY BLOCK-----"
ARMOR_FOOTER = "-----END PGP PRIVATE KEY BLOCK-----"
CRC24_INIT = 0xB704CE
CRC24_POLY = 0x1864CFB
DEFAULT_CHUNK_SIZE = 800
SUPPORTED_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".webp"}
SUPPORTED_TEXT_SUFFIXES = {".txt", ".json", ".log"}
PDF_PAGE_SIZES = {
    "a4": (2480, 3508),
    "letter": (2550, 3300),
}
PDF_MARGIN = 140
PDF_GRID = (2, 3)


class GpgQrError(Exception):
    """Raised when key or QR processing fails."""


@dataclass
class Payload:
    source_format: str
    binary_data: bytes


@dataclass
class PayloadMetadata:
    source_format: str
    chunk_count: int
    sha256: str
    original_size: int


@dataclass
class Manifest:
    version: int
    kind: str
    source_format: str
    encoding: str
    chunk_count: int
    original_size: int
    sha256: str


def crc24(data: bytes) -> int:
    crc = CRC24_INIT
    for byte in data:
        crc ^= byte << 16
        for _ in range(8):
            crc <<= 1
            if crc & 0x1000000:
                crc ^= CRC24_POLY
    return crc & 0xFFFFFF


def armor_to_binary(text: str) -> bytes:
    if ARMOR_HEADER not in text or ARMOR_FOOTER not in text:
        raise GpgQrError("Input does not look like an ASCII-armored OpenPGP private key.")

    lines = [line.strip() for line in text.strip().splitlines()]
    try:
        start = lines.index(ARMOR_HEADER) + 1
        end = lines.index(ARMOR_FOOTER)
    except ValueError as exc:
        raise GpgQrError("ASCII armor header/footer is malformed.") from exc

    body_lines = []
    saw_blank_after_headers = False
    checksum = None
    for line in lines[start:end]:
        if not line and not saw_blank_after_headers:
            saw_blank_after_headers = True
            continue
        if not line:
            continue
        if not saw_blank_after_headers and ":" in line:
            continue
        saw_blank_after_headers = True
        if line.startswith("="):
            checksum = line[1:]
            continue
        body_lines.append(line)

    if not body_lines:
        raise GpgQrError("ASCII armor payload is empty.")

    try:
        binary = base64.b64decode("".join(body_lines), validate=True)
    except Exception as exc:
        raise GpgQrError("ASCII armor payload is not valid base64.") from exc

    if checksum is not None:
        expected = base64.b64encode(crc24(binary).to_bytes(3, "big")).decode("ascii")
        if checksum != expected:
            raise GpgQrError("ASCII armor CRC24 checksum does not match.")

    return binary


def binary_to_armor(data: bytes) -> str:
    encoded = base64.b64encode(data).decode("ascii")
    wrapped = "\n".join(encoded[i : i + 64] for i in range(0, len(encoded), 64))
    checksum = base64.b64encode(crc24(data).to_bytes(3, "big")).decode("ascii")
    return f"{ARMOR_HEADER}\n\n{wrapped}\n={checksum}\n{ARMOR_FOOTER}\n"


def parse_input(path: Path, input_format: str) -> Payload:
    raw = path.read_bytes()
    if input_format == "binary":
        return Payload(source_format="binary", binary_data=raw)
    if input_format == "armor":
        return Payload(source_format="armor", binary_data=armor_to_binary(raw.decode("utf-8")))
    if b"-----BEGIN PGP PRIVATE KEY BLOCK-----" in raw:
        return Payload(source_format="armor", binary_data=armor_to_binary(raw.decode("utf-8")))
    return Payload(source_format="binary", binary_data=raw)


def normalize_output(data: bytes, output_format: str) -> bytes:
    if output_format == "binary":
        return data
    if output_format == "armor":
        return binary_to_armor(data).encode("utf-8")
    raise GpgQrError(f"Unsupported output format: {output_format}")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def build_manifest(data: bytes, source_format: str, chunk_count: int) -> Manifest:
    return Manifest(
        version=1,
        kind="gpg-private-key",
        source_format=source_format,
        encoding="zlib+base64",
        chunk_count=chunk_count,
        original_size=len(data),
        sha256=sha256_hex(data),
    )


def manifest_to_dict(manifest: Manifest) -> dict[str, object]:
    return {
        "version": manifest.version,
        "kind": manifest.kind,
        "source_format": manifest.source_format,
        "encoding": manifest.encoding,
        "chunk_count": manifest.chunk_count,
        "original_size": manifest.original_size,
        "sha256": manifest.sha256,
    }


def write_manifest(path: Path, manifest: Manifest) -> None:
    path.write_text(json.dumps(manifest_to_dict(manifest), indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_manifest(path: Path) -> Manifest:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise GpgQrError(f"Failed to parse manifest: {path}") from exc
    required = {"version", "kind", "source_format", "encoding", "chunk_count", "original_size", "sha256"}
    if not required.issubset(raw):
        raise GpgQrError(f"Manifest is missing required fields: {path}")
    if raw["version"] != 1 or raw["kind"] != "gpg-private-key":
        raise GpgQrError(f"Manifest format is not supported: {path}")
    return Manifest(
        version=raw["version"],
        kind=raw["kind"],
        source_format=raw["source_format"],
        encoding=raw["encoding"],
        chunk_count=raw["chunk_count"],
        original_size=raw["original_size"],
        sha256=raw["sha256"],
    )


def verify_manifest(manifest: Manifest, payload: Payload) -> None:
    if manifest.source_format != payload.source_format:
        raise GpgQrError("Manifest source format does not match decoded payload.")
    if manifest.original_size != len(payload.binary_data):
        raise GpgQrError("Manifest original size does not match decoded payload.")
    if manifest.sha256 != sha256_hex(payload.binary_data):
        raise GpgQrError("Manifest SHA-256 does not match decoded payload.")


def make_qr_payloads(data: bytes, source_format: str, chunk_size: int = DEFAULT_CHUNK_SIZE) -> list[str]:
    compressed = zlib.compress(data, level=9)
    payload = base64.b64encode(compressed).decode("ascii")
    total = max(1, math.ceil(len(payload) / chunk_size))
    chunks = [payload[i * chunk_size : (i + 1) * chunk_size] for i in range(total)]
    result = []
    for index, chunk in enumerate(chunks, start=1):
        packet = {
            "v": 1,
            "kind": "gpg-private-key",
            "fmt": source_format,
            "enc": "zlib+base64",
            "sha256": sha256_hex(data),
            "size": len(data),
            "index": index,
            "total": total,
            "data": chunk,
        }
        result.append(json.dumps(packet, separators=(",", ":"), sort_keys=True))
    return result


def encode_qr_image(payload_text: str, path: Path) -> None:
    image = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=16,
        border=4,
    )
    image.add_data(payload_text)
    image.make(fit=True)
    rendered = image.make_image(fill_color="black", back_color="white")
    rendered.save(path)


def decode_payloads(payload_texts: Iterable[str]) -> tuple[Payload, PayloadMetadata]:
    packets = []
    for text in payload_texts:
        try:
            packet = json.loads(text)
        except json.JSONDecodeError as exc:
            raise GpgQrError("QR payload is not valid JSON.") from exc
        required = {"v", "kind", "fmt", "enc", "index", "total", "data"}
        if not required.issubset(packet):
            raise GpgQrError("QR payload is missing required fields.")
        if packet["kind"] != "gpg-private-key" or packet["v"] != 1:
            raise GpgQrError("QR payload format is not supported.")
        packets.append(packet)

    if not packets:
        raise GpgQrError("No QR payloads provided.")

    total = packets[0]["total"]
    source_format = packets[0]["fmt"]
    packet_sha256 = packets[0].get("sha256")
    packet_size = packets[0].get("size")
    if any(packet["total"] != total for packet in packets):
        raise GpgQrError("QR payload chunk counts do not match.")
    if any(packet["fmt"] != source_format for packet in packets):
        raise GpgQrError("QR payload source formats do not match.")
    if packet_sha256 is not None and any(packet.get("sha256") != packet_sha256 for packet in packets):
        raise GpgQrError("QR payload SHA-256 metadata does not match across chunks.")
    if packet_size is not None and any(packet.get("size") != packet_size for packet in packets):
        raise GpgQrError("QR payload size metadata does not match across chunks.")

    by_index = {packet["index"]: packet for packet in packets}
    expected = set(range(1, total + 1))
    if set(by_index) != expected:
        missing = sorted(expected - set(by_index))
        raise GpgQrError(f"QR payload chunks are incomplete: missing {missing}")

    merged = "".join(by_index[i]["data"] for i in range(1, total + 1))
    try:
        binary = zlib.decompress(base64.b64decode(merged))
    except Exception as exc:
        raise GpgQrError("QR payload data could not be reconstructed.") from exc
    actual_sha256 = sha256_hex(binary)
    if packet_sha256 is not None and packet_sha256 != actual_sha256:
        raise GpgQrError("QR payload SHA-256 does not match reconstructed data.")
    if packet_size is not None and packet_size != len(binary):
        raise GpgQrError("QR payload size does not match reconstructed data.")
    return Payload(source_format=source_format, binary_data=binary), PayloadMetadata(
        source_format=source_format,
        chunk_count=total,
        sha256=actual_sha256,
        original_size=len(binary),
    )


def collect_image_paths(input_path: Path) -> list[Path]:
    if input_path.is_dir():
        images = sorted([p for p in input_path.iterdir() if p.suffix.lower() in SUPPORTED_IMAGE_SUFFIXES])
        if not images:
            raise GpgQrError(f"No supported image files found in {input_path}")
        return images
    return [input_path]


def collect_text_payloads(input_path: Path) -> list[str]:
    if input_path.is_dir():
        files = sorted(
            [
                p
                for p in input_path.iterdir()
                if p.is_file()
                and p.name != "manifest.json"
                and (p.suffix.lower() in SUPPORTED_TEXT_SUFFIXES or p.suffix == "")
            ]
        )
        if not files:
            raise GpgQrError(f"No supported text payload files found in {input_path}")
        payloads = [file.read_text(encoding="utf-8").strip() for file in files]
        return [payload for payload in payloads if payload]

    text = input_path.read_text(encoding="utf-8")
    stripped = text.strip()
    if not stripped:
        raise GpgQrError(f"No payload text found in {input_path}")

    # Allow either one payload per file or one payload per non-empty line.
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) == 1 and lines[0] == stripped:
        return [stripped]
    return lines


def make_output_stem(input_path: Path) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", input_path.stem) or "gpg-key"


def render_qr_pdf(
    image_paths: list[Path],
    output_path: Path,
    title: str,
    manifest: Manifest | None = None,
    grid: tuple[int, int] = PDF_GRID,
    show_filenames: bool = True,
    show_page_numbers: bool = False,
    page_size: str = "a4",
) -> int:
    if not image_paths:
        raise GpgQrError("No QR images provided for PDF export.")
    cols, rows = grid
    if cols < 1 or rows < 1:
        raise GpgQrError("PDF grid must have at least one column and one row.")
    if page_size not in PDF_PAGE_SIZES:
        raise GpgQrError(f"Unsupported PDF page size: {page_size}")

    page_width, page_height = PDF_PAGE_SIZES[page_size]
    margin = PDF_MARGIN
    header_height = 260
    gutter_x = 80
    gutter_y = 90
    cell_width = (page_width - (2 * margin) - ((cols - 1) * gutter_x)) // cols
    cell_height = (page_height - (2 * margin) - header_height - ((rows - 1) * gutter_y)) // rows
    label_height = 56 if show_filenames else 0
    qr_size = min(cell_width, cell_height - label_height)
    font = ImageFont.load_default()
    pages: list[Image.Image] = []
    total_pages = math.ceil(len(image_paths) / (cols * rows))

    for start in range(0, len(image_paths), cols * rows):
        page_index = (start // (cols * rows)) + 1
        page = Image.new("RGB", (page_width, page_height), "white")
        draw = ImageDraw.Draw(page)
        draw.text((margin, 70), title, fill="black", font=font)
        subtitle = f"QR codes {start + 1}-{min(start + cols * rows, len(image_paths))} of {len(image_paths)}"
        draw.text((margin, 110), subtitle, fill="black", font=font)
        if manifest is not None:
            meta = (
                f"Format: {manifest.source_format}  "
                f"Chunks: {manifest.chunk_count}  "
                f"Bytes: {manifest.original_size}"
            )
            draw.text((margin, 150), meta, fill="black", font=font)
            draw.text((margin, 190), f"SHA-256: {manifest.sha256}", fill="black", font=font)

        for offset, image_path in enumerate(image_paths[start : start + cols * rows]):
            row = offset // cols
            col = offset % cols
            x = margin + col * (cell_width + gutter_x)
            y = margin + header_height + row * (cell_height + gutter_y)
            image = Image.open(image_path).convert("RGB")
            image.thumbnail((qr_size, qr_size))
            image_x = x + (cell_width - image.width) // 2
            page.paste(image, (image_x, y))
            if show_filenames:
                label_y = y + qr_size + 14
                draw.text((x, label_y), image_path.name, fill="black", font=font)

        if show_page_numbers:
            page_label = f"Page {page_index}/{total_pages}"
            draw.text((page_width - margin - 120, page_height - margin + 20), page_label, fill="black", font=font)

        pages.append(page)

    first_page, rest = pages[0], pages[1:]
    first_page.save(output_path, "PDF", resolution=300.0, save_all=True, append_images=rest)
    return len(pages)
