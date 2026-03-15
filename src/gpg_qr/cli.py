from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .core import (
    DEFAULT_CHUNK_SIZE,
    GpgQrError,
    build_manifest,
    collect_image_paths,
    collect_text_payloads,
    decode_payloads,
    encode_qr_image,
    make_output_stem,
    make_qr_payloads,
    normalize_output,
    parse_input,
    read_manifest,
    render_qr_pdf,
    sha256_hex,
    verify_manifest,
    write_manifest,
)


def cmd_encode(args: argparse.Namespace) -> int:
    payload = parse_input(Path(args.input), args.input_format)
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    qr_payloads = make_qr_payloads(payload.binary_data, payload.source_format, args.chunk_size)
    stem = make_output_stem(Path(args.input))
    for index, qr_payload in enumerate(qr_payloads, start=1):
        filename = f"{stem}.{index:03d}-of-{len(qr_payloads):03d}.png"
        encode_qr_image(qr_payload, output_dir / filename)
    if args.write_manifest:
        manifest = build_manifest(payload.binary_data, payload.source_format, len(qr_payloads))
        write_manifest(output_dir / "manifest.json", manifest)
    print(f"Wrote {len(qr_payloads)} QR image(s) to {output_dir}")
    print(f"SHA-256: {sha256_hex(payload.binary_data)}")
    return 0


def cmd_assemble(args: argparse.Namespace) -> int:
    payload_texts = collect_text_payloads(Path(args.input))
    payload, metadata = decode_payloads(payload_texts)
    if args.manifest:
        verify_manifest(read_manifest(Path(args.manifest)), payload)
    output_format = args.output_format if args.output_format != "auto" else payload.source_format
    data = normalize_output(payload.binary_data, output_format)
    Path(args.output).write_bytes(data)
    print(f"Wrote {output_format} key to {args.output}")
    print(f"SHA-256: {metadata.sha256}")
    return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    payload_texts = collect_text_payloads(Path(args.input))
    payload, metadata = decode_payloads(payload_texts)
    info = {
        "source_format": payload.source_format,
        "chunk_count": metadata.chunk_count,
        "original_size": metadata.original_size,
        "sha256": metadata.sha256,
        "input_payloads": len(payload_texts),
    }
    if args.manifest:
        manifest = read_manifest(Path(args.manifest))
        verify_manifest(manifest, payload)
        info["manifest_verified"] = True
    if args.json:
        print(json.dumps(info, indent=2, sort_keys=True))
        return 0
    for key, value in info.items():
        print(f"{key}: {value}")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    original = parse_input(Path(args.key), args.key_format)
    payload_texts = collect_text_payloads(Path(args.input))
    decoded, metadata = decode_payloads(payload_texts)
    if args.manifest:
        verify_manifest(read_manifest(Path(args.manifest)), decoded)
    if original.binary_data != decoded.binary_data:
        raise GpgQrError("Decoded key does not match the provided original key.")
    info = {
        "verified": True,
        "sha256": metadata.sha256,
        "source_format": decoded.source_format,
        "chunk_count": metadata.chunk_count,
    }
    if args.json:
        print(json.dumps(info, indent=2, sort_keys=True))
        return 0
    print("Verification succeeded")
    print(f"SHA-256: {metadata.sha256}")
    print(f"source_format: {decoded.source_format}")
    print(f"chunk_count: {metadata.chunk_count}")
    return 0


def cmd_export_pdf(args: argparse.Namespace) -> int:
    paths = collect_image_paths(Path(args.input))
    manifest = read_manifest(Path(args.manifest)) if args.manifest else None
    title = args.title or Path(args.input).name
    page_count = render_qr_pdf(
        paths,
        Path(args.output),
        title=title,
        manifest=manifest,
        grid=(args.columns, args.rows),
        show_filenames=not args.hide_filenames,
        show_page_numbers=args.page_numbers,
        page_size=args.page_size,
    )
    print(f"Wrote PDF backup to {args.output}")
    print(f"Pages: {page_count}")
    print(f"QR images: {len(paths)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gpg-qr",
        description="Convert GPG/OpenPGP private keys between key files, QR payloads, and printable backups.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    encode_parser = subparsers.add_parser(
        "encode",
        help="Encode a key file into one or more QR images.",
        description="Read an ASCII-armored or binary private key and write one or more QR code PNG files.",
    )
    encode_parser.add_argument("--input", required=True, help="Path to the input private key file.")
    encode_parser.add_argument(
        "--input-format",
        choices=["auto", "armor", "binary"],
        default="auto",
        help="Interpret the input as ASCII armor, binary, or auto-detect it.",
    )
    encode_parser.add_argument("--output", required=True, help="Directory where QR images will be written.")
    encode_parser.add_argument(
        "--chunk-size",
        type=int,
        default=DEFAULT_CHUNK_SIZE,
        help="Per-QR payload size before QR encoding. Smaller values create more images.",
    )
    encode_parser.add_argument(
        "--write-manifest",
        action="store_true",
        help="Write manifest.json with source format, chunk count, size, and SHA-256.",
    )
    encode_parser.set_defaults(func=cmd_encode)

    assemble_parser = subparsers.add_parser(
        "assemble",
        help="Assemble scanned QR payload text back into a key file.",
        description="Read QR payload text fragments produced by device scanning and reconstruct the original private key.",
    )
    assemble_parser.add_argument(
        "--input",
        required=True,
        help="Input text file or directory of text files containing scanned QR payloads.",
    )
    assemble_parser.add_argument("--output", required=True, help="Path for the reconstructed private key file.")
    assemble_parser.add_argument(
        "--output-format",
        choices=["auto", "armor", "binary"],
        default="auto",
        help="Write the result as ASCII armor, binary, or the original source format.",
    )
    assemble_parser.add_argument(
        "--manifest",
        help="Optional manifest.json path to verify chunk count, size, and SHA-256 before writing output.",
    )
    assemble_parser.set_defaults(func=cmd_assemble)

    inspect_parser = subparsers.add_parser(
        "inspect",
        help="Inspect scanned QR payload text without writing a key file.",
        description="Read scanned QR payload text and print metadata such as source format, chunk count, size, and SHA-256.",
    )
    inspect_parser.add_argument(
        "--input",
        required=True,
        help="Input text file or directory of text files containing scanned QR payloads.",
    )
    inspect_parser.add_argument("--manifest", help="Optional manifest.json path to verify against decoded data.")
    inspect_parser.add_argument("--json", action="store_true", help="Print inspection metadata as JSON.")
    inspect_parser.set_defaults(func=cmd_inspect)

    verify_parser = subparsers.add_parser(
        "verify",
        help="Verify scanned QR payload text against an original key file.",
        description="Assemble scanned QR payload text and compare the result with an original ASCII-armored or binary key file.",
    )
    verify_parser.add_argument(
        "--input",
        required=True,
        help="Input text file or directory of text files containing scanned QR payloads.",
    )
    verify_parser.add_argument("--key", required=True, help="Original key file to compare against.")
    verify_parser.add_argument(
        "--key-format",
        choices=["auto", "armor", "binary"],
        default="auto",
        help="Interpret the original key file as ASCII armor, binary, or auto-detect it.",
    )
    verify_parser.add_argument("--manifest", help="Optional manifest.json path to verify against decoded data.")
    verify_parser.add_argument("--json", action="store_true", help="Print verification output as JSON.")
    verify_parser.set_defaults(func=cmd_verify)

    export_pdf_parser = subparsers.add_parser(
        "export-pdf",
        help="Lay out QR images into a printable PDF backup.",
        description="Read QR images from a file or directory and render them into a paginated PDF for printing.",
    )
    export_pdf_parser.add_argument("--input", required=True, help="Input QR image path or directory of QR images.")
    export_pdf_parser.add_argument("--output", required=True, help="Path for the generated PDF file.")
    export_pdf_parser.add_argument("--manifest", help="Optional manifest.json to include source metadata in the PDF.")
    export_pdf_parser.add_argument("--title", help="Optional title shown at the top of each PDF page.")
    export_pdf_parser.add_argument("--columns", type=int, default=2, help="Number of QR columns per PDF page.")
    export_pdf_parser.add_argument("--rows", type=int, default=3, help="Number of QR rows per PDF page.")
    export_pdf_parser.add_argument(
        "--page-size",
        choices=["a4", "letter"],
        default="a4",
        help="PDF page size for layout.",
    )
    export_pdf_parser.add_argument(
        "--hide-filenames",
        action="store_true",
        help="Hide QR image filenames under each QR code.",
    )
    export_pdf_parser.add_argument(
        "--page-numbers",
        action="store_true",
        help="Show page numbers in the PDF footer.",
    )
    export_pdf_parser.set_defaults(func=cmd_export_pdf)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except GpgQrError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
