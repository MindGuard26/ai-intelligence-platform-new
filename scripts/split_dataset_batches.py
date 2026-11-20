
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = ROOT / "datasets/processed/false_only.jsonl"
OUTPUT_DIR = ROOT / "datasets/processed/false_batches_json"
MANIFEST_FILE = OUTPUT_DIR / "manifest.json"

MAX_FILE_SIZE = 8 * 1024 * 1024  # 8 MiB


def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(f"Input not found: {INPUT_FILE}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    if any(OUTPUT_DIR.glob("false_batch_*.json")) or MANIFEST_FILE.exists():
        raise FileExistsError(
            f"JSON batch output already exists in {OUTPUT_DIR}. "
            "Move or rename it before running again."
        )

    batch_number = 0
    total_records = 0
    total_bytes = 0
    batches = []

    output = None
    first_record = True
    batch_records = 0
    batch_bytes = 0

    def close_batch():
        nonlocal output

        if output is None:
            return

        output.write(b"\n]\n")
        output.close()

        batches[-1]["records"] = batch_records
        batches[-1]["size_bytes"] = batch_bytes + 3

        output = None

    def open_batch():
        nonlocal output, batch_number
        nonlocal first_record, batch_records, batch_bytes

        batch_number += 1
        filename = f"false_batch_{batch_number:04d}.json"
        filepath = OUTPUT_DIR / filename

        output = filepath.open("wb")
        output.write(b"[\n")

        first_record = True
        batch_records = 0
        batch_bytes = 2  # Opening bracket and newline

        batches.append({
            "filename": filename,
            "records": 0,
            "size_bytes": 0,
        })

    with INPUT_FILE.open("r", encoding="utf-8") as source:
        for line_number, line in enumerate(source, start=1):
            if not line.strip():
                continue

            record = json.loads(line)

            if not isinstance(record, dict):
                raise ValueError(
                    f"Expected a JSON object at line {line_number}"
                )

            serialized = json.dumps(
                record,
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8")

            separator = b"" if first_record else b",\n"
            required_size = len(separator) + len(serialized)

            # Reserve space for the closing bracket and newline.
            if output is not None and (
                batch_bytes + required_size + 3 > MAX_FILE_SIZE
            ):
                close_batch()

            if output is None:
                open_batch()
                separator = b""
                required_size = len(serialized)

            if batch_bytes + required_size + 3 > MAX_FILE_SIZE:
                raise ValueError(
                    f"Record at line {line_number} exceeds the batch limit"
                )

            output.write(separator)
            output.write(serialized)

            batch_bytes += required_size
            batch_records += 1
            total_records += 1
            total_bytes += len(serialized)

            first_record = False

    close_batch()

    manifest = {
        "input_file": str(INPUT_FILE),
        "format": "JSON array",
        "maximum_file_size_bytes": MAX_FILE_SIZE,
        "total_records": total_records,
        "total_batches": len(batches),
        "total_record_bytes": total_bytes,
        "batches": batches,
    }

    MANIFEST_FILE.write_text(
        json.dumps(manifest, indent=4),
        encoding="utf-8",
    )

    print("\n========== JSON BATCH REPORT ==========")
    print(f"Total records: {total_records}")
    print(f"Total batches: {len(batches)}")
    print(f"Maximum size: {MAX_FILE_SIZE / 1024 / 1024:.2f} MiB")

    for batch in batches:
        print(
            f"{batch['filename']} | "
            f"{batch['records']} records | "
            f"{batch['size_bytes'] / 1024 / 1024:.2f} MiB"
        )

    print(f"\nOutput directory: {OUTPUT_DIR}")
    print(f"Manifest: {MANIFEST_FILE}")


if __name__ == "__main__":
    main()
