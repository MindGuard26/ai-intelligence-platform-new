
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = ROOT / "datasets/processed/false_only.jsonl"
OUTPUT_DIR = ROOT / "datasets/processed/false_batches"
MANIFEST_FILE = OUTPUT_DIR / "manifest.json"

# Keep below the assumed 10 MB upload limit.
MAX_FILE_SIZE = 8 * 1024 * 1024  # 8 MiB


def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(f"Input not found: {INPUT_FILE}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    existing_batches = list(OUTPUT_DIR.glob("false_batch_*.jsonl"))

    if existing_batches or MANIFEST_FILE.exists():
        raise FileExistsError(
            f"Batch output already exists in {OUTPUT_DIR}. "
            "Use a new output folder or move the previous generated batches."
        )

    batch_number = 0
    batch_records = 0
    batch_bytes = 0
    total_records = 0
    total_bytes = 0
    batches = []

    output = None

    def open_new_batch():
        nonlocal batch_number, batch_records, batch_bytes, output

        if output:
            output.close()

        batch_number += 1
        batch_records = 0
        batch_bytes = 0

        filename = f"false_batch_{batch_number:04d}.jsonl"
        filepath = OUTPUT_DIR / filename

        output = filepath.open("wb")
        batches.append({
            "filename": filename,
            "records": 0,
            "size_bytes": 0,
        })

    try:
        with INPUT_FILE.open("rb") as source:
            for line_number, line in enumerate(source, start=1):
                if not line.strip():
                    continue

                # Validate each JSONL record before writing.
                try:
                    json.loads(line)
                except (json.JSONDecodeError, UnicodeDecodeError) as error:
                    raise ValueError(
                        f"Invalid JSON at input line {line_number}: {error}"
                    ) from error

                line_size = len(line)

                if line_size > MAX_FILE_SIZE:
                    raise ValueError(
                        f"Record at line {line_number} is larger than "
                        f"the maximum batch size: {line_size} bytes"
                    )

                if output is None or batch_bytes + line_size > MAX_FILE_SIZE:
                    open_new_batch()

                output.write(line)

                batch_records += 1
                batch_bytes += line_size
                total_records += 1
                total_bytes += line_size

                batches[-1]["records"] = batch_records
                batches[-1]["size_bytes"] = batch_bytes

    finally:
        if output:
            output.close()

    manifest = {
        "input_file": str(INPUT_FILE),
        "maximum_file_size_bytes": MAX_FILE_SIZE,
        "total_records": total_records,
        "total_batches": len(batches),
        "total_input_bytes": total_bytes,
        "batches": batches,
    }

    MANIFEST_FILE.write_text(
        json.dumps(manifest, indent=4),
        encoding="utf-8",
    )

    print("\n========== DATASET BATCH REPORT ==========")
    print(f"Total records:       {total_records}")
    print(f"Total batches:       {len(batches)}")
    print(f"Maximum batch size:  {MAX_FILE_SIZE / 1024 / 1024:.2f} MiB")
    print(f"Total data size:     {total_bytes / 1024 / 1024:.2f} MiB")

    print("\nIndividual batches:")

    for batch in batches:
        size_mb = batch["size_bytes"] / 1024 / 1024
        print(
            f"{batch['filename']} | "
            f"{batch['records']} records | "
            f"{size_mb:.2f} MiB"
        )

    print("==========================================")
    print(f"\nOutput directory: {OUTPUT_DIR}")
    print(f"Manifest: {MANIFEST_FILE}")


if __name__ == "__main__":
    main()
