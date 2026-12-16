
import csv
import json
import re
import math

from pathlib import Path
from datetime import datetime
from collections import Counter
from time import perf_counter


# ==================================================
# 1. PROJECT CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parent

DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"
REJECTED_DIR = OUTPUT_DIR / "rejected"

# Reject rows with missing values in any column
REQUIRE_ALL_COLUMNS = True

# Maximum rejection messages displayed per file
MAX_WARNINGS = 5

# Automatically recognize common missing values
NULL_VALUES = {
    "",
    "null",
    "none",
    "n/a",
    "nan"
}

# Minimum valid email ratio for detecting email columns
EMAIL_INFERENCE_THRESHOLD = 0.60

WIDTH = 75


# ==================================================
# 2. VALIDATION PATTERNS
# ==================================================

INT_PATTERN = re.compile(
    r"[+-]?(?:0|[1-9][0-9]*)"
)

FLOAT_PATTERN = re.compile(
    r"[+-]?(?:0|[1-9][0-9]*)"
    r"(?:\.[0-9]+)?"
    r"(?:[eE][+-]?[0-9]+)?"
)

DATE_PATTERN = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
)

EMAIL_LOCAL_PATTERN = re.compile(
    r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+"
)

DOMAIN_LABEL_PATTERN = re.compile(
    r"[A-Za-z0-9]"
    r"(?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
)


# ==================================================
# 3. DETECT MISSING VALUES
# ==================================================

def is_missing(value):

    if value is None:
        return True

    return str(value).strip().casefold() in NULL_VALUES


# ==================================================
# 4. VALIDATE EMAIL
# ==================================================

def is_valid_email(value):

    if is_missing(value):
        return False

    value = value.strip()

    if len(value) > 254:
        return False

    if value.count("@") != 1:
        return False

    local, domain = value.rsplit("@", 1)

    if not local or len(local) > 64:
        return False

    if not EMAIL_LOCAL_PATTERN.fullmatch(local):
        return False

    if (
        local.startswith(".")
        or local.endswith(".")
        or ".." in local
    ):
        return False

    labels = domain.split(".")

    if len(labels) < 2:
        return False

    if not all(
        DOMAIN_LABEL_PATTERN.fullmatch(label)
        for label in labels
    ):
        return False

    extension = labels[-1]

    return (
        len(extension) >= 2
        and (
            extension.isalpha()
            or extension.lower().startswith("xn--")
        )
    )


# ==================================================
# 5. NORMALIZE COLUMN NAMES FOR ANALYSIS
# ==================================================

def column_words(column):

    # customerId -> customer Id
    column = re.sub(
        r"([a-z0-9])([A-Z])",
        r"\1 \2",
        column
    )

    # customer_id -> customer id
    # CUSTOMER-ID -> customer id
    return re.findall(
        r"[a-z0-9]+",
        column.lower()
    )


# ==================================================
# 6. DETECT EMAIL COLUMNS
# ==================================================

def is_email_column(column):

    words = column_words(column)

    joined = "".join(words)

    # Avoid treating metadata columns as emails
    metadata_words = {
        "verified",
        "status",
        "count",
        "flag",
        "enabled",
        "consent",
        "domain",
        "subject",
        "body",
        "hash",
        "type"
    }

    has_email = (
        "email" in words
        or "email" in joined
    )

    return (
        has_email
        and not metadata_words.intersection(words)
    )


# ==================================================
# 7. DETECT IDENTIFIER COLUMNS
# ==================================================

def is_identifier_column(column):

    words = column_words(column)

    if not words:
        return False

    identifier_words = {
        "id",
        "identifier",
        "uuid",
        "guid"
    }

    return (
        words[-1] in identifier_words
        or words == ["id", "number"]
    )


# ==================================================
# 8. PROTECT IDENTIFIER-LIKE VALUES
# ==================================================

def is_code_column(column):

    words = set(column_words(column))

    code_words = {
        "code",
        "barcode",
        "sku",
        "ean",
        "upc",
        "isbn",
        "phone",
        "postal",
        "zip"
    }

    return bool(words.intersection(code_words))


# ==================================================
# 9. DETECT UNIQUE IDENTIFIER
# ==================================================

def detect_unique_column(headers):

    candidates = [
        column
        for column in headers
        if is_identifier_column(column)
    ]

    # One identifier column
    if len(candidates) == 1:

        return candidates[0], candidates

    # Prefer an explicit generic primary identifier
    explicit = [
        column
        for column in candidates
        if column_words(column) in (
            ["id"],
            ["primary", "id"],
            ["primary", "identifier"]
        )
    ]

    if len(explicit) == 1:

        return explicit[0], candidates

    # Multiple ambiguous identifiers:
    # do not assume foreign keys must be unique
    return None, candidates


# ==================================================
# 10. DETECT INDIVIDUAL VALUE TYPE
# ==================================================

def detect_type(value):

    if is_missing(value):
        return "null"

    value = value.strip()

    # Boolean
    if value.lower() in ("true", "false"):
        return "boolean"

    # Integer
    if INT_PATTERN.fullmatch(value):
        return "int"

    # Float
    if FLOAT_PATTERN.fullmatch(value):

        try:

            if math.isfinite(float(value)):
                return "float"

        except (ValueError, OverflowError):
            pass

    # Email
    if is_valid_email(value):
        return "email"

    # Date
    if DATE_PATTERN.fullmatch(value):

        try:

            datetime.strptime(
                value,
                "%Y-%m-%d"
            )

            return "date"

        except ValueError:
            pass

    # Default
    return "string"


# ==================================================
# 11. INFER DYNAMIC COLUMN TYPE
# ==================================================

def infer_column_type(column, values):

    # Email columns retain email validation even
    # when some or all values are invalid.
    if is_email_column(column):
        return "email"

    # Preserve identifiers and codes as strings.
    # Prevent leading-zero and float precision loss.
    if (
        is_identifier_column(column)
        or is_code_column(column)
    ):

        return "string"

    non_empty_values = [
        value
        for value in values
        if not is_missing(value)
    ]

    if not non_empty_values:
        return "string"

    type_counts = Counter(
        detect_type(value)
        for value in non_empty_values
    )

    total_values = len(non_empty_values)

    # Detect email columns using actual values,
    # even when the column name is unfamiliar.
    email_ratio = (
        type_counts.get("email", 0)
        / total_values
    )

    if email_ratio >= EMAIL_INFERENCE_THRESHOLD:
        return "email"

    detected_types = set(type_counts)

    # All values have the same type
    if len(detected_types) == 1:

        return next(iter(detected_types))

    # Compatible numeric types
    if detected_types.issubset({"int", "float"}):

        return "float"

    # Preserve incompatible mixed types
    return "string"


# ==================================================
# 12. READ CSV FILE
# ==================================================

def read_csv(input_file):

    rows = []
    rejected = []

    with input_file.open(
        "r",
        encoding="utf-8-sig",
        newline=""
    ) as file:

        reader = csv.reader(
            file,
            strict=True
        )

        # Read header
        headers = next(reader, None)

        if not headers:

            raise ValueError(
                "CSV file is empty or missing headers"
            )

        headers = [
            header.strip()
            for header in headers
        ]

        # Reject empty header names
        if any(not header for header in headers):

            raise ValueError(
                "Empty column name found"
            )

        # Reject duplicate headers
        normalized_headers = [
            header.casefold()
            for header in headers
        ]

        if len(normalized_headers) != len(
            set(normalized_headers)
        ):

            raise ValueError(
                "Duplicate column headers found"
            )

        # Read records
        for values in reader:

            line_number = reader.line_num

            # Check missing or additional CSV fields
            if len(values) != len(headers):

                rejected.append({
                    "line": line_number,
                    "errors": [
                        f"Expected {len(headers)} fields, "
                        f"found {len(values)}"
                    ],
                    "record": values
                })

                continue

            row = dict(zip(headers, values))

            rows.append(
                (line_number, row)
            )

    return headers, rows, rejected


# ==================================================
# 13. GENERATE AUTOMATIC SCHEMA
# ==================================================

def generate_schema(headers, rows):

    columns = {}

    for column in headers:

        values = [
            row.get(column)
            for _, row in rows
        ]

        columns[column] = infer_column_type(
            column,
            values
        )

    unique_column, identifier_candidates = (
        detect_unique_column(headers)
    )

    # Strict missing-value validation
    if REQUIRE_ALL_COLUMNS:

        required = list(headers)

    else:

        # Require detected emails and the selected ID
        required = [
            column
            for column in headers
            if columns[column] == "email"
            or column == unique_column
        ]

    return {
        "columns": columns,
        "required": required,
        "unique": unique_column,
        "identifier_candidates": identifier_candidates
    }


# ==================================================
# 14. CONVERT AND VALIDATE VALUES
# ==================================================

def convert_value(value, data_type):

    if is_missing(value):
        return None

    value = value.strip()

    # Integer
    if data_type == "int":

        if not INT_PATTERN.fullmatch(value):

            raise ValueError(
                "Invalid integer"
            )

        return int(value)

    # Float
    elif data_type == "float":

        if not FLOAT_PATTERN.fullmatch(value):

            raise ValueError(
                "Invalid numeric value"
            )

        number = float(value)

        if not math.isfinite(number):

            raise ValueError(
                "Non-finite numeric value"
            )

        return number

    # Email
    elif data_type == "email":

        if not is_valid_email(value):

            raise ValueError(
                "Invalid email"
            )

        return value.lower()

    # Date
    elif data_type == "date":

        if not DATE_PATTERN.fullmatch(value):

            raise ValueError(
                "Invalid date format"
            )

        return datetime.strptime(
            value,
            "%Y-%m-%d"
        ).date().isoformat()

    # Boolean
    elif data_type == "boolean":

        if value.lower() not in (
            "true",
            "false"
        ):

            raise ValueError(
                "Invalid boolean"
            )

        return value.lower() == "true"

    # String
    return value


# ==================================================
# 15. CLEAN AND VALIDATE INDIVIDUAL ROW
# ==================================================

def clean_row(row, schema):

    cleaned = {}
    errors = []

    required = set(
        schema.get("required", [])
    )

    for column, data_type in schema["columns"].items():

        value = row.get(column)

        # Check required values
        if is_missing(value):

            if column in required:

                errors.append(
                    f"{column}: Missing required value"
                )

            cleaned[column] = None

            continue

        # Convert and validate data type
        try:

            cleaned[column] = convert_value(
                value,
                data_type
            )

        except (
            ValueError,
            TypeError,
            OverflowError
        ) as error:

            errors.append(
                f"{column}: {error}"
            )

    return cleaned, errors


# ==================================================
# 16. CLEAN RECORDS AND REJECT DUPLICATE IDS
# ==================================================

def clean_records(rows, schema):

    valid_records = []
    rejected_records = []

    seen_ids = set()

    unique_column = schema.get("unique")

    for line_number, row in rows:

        cleaned, errors = clean_row(
            row,
            schema
        )

        # Only check duplicates for valid records
        if not errors and unique_column:

            unique_value = cleaned.get(
                unique_column
            )

            if unique_value is not None:

                if unique_value in seen_ids:

                    errors.append(
                        f"{unique_column}: "
                        f"Duplicate identifier "
                        f"'{unique_value}'"
                    )

        # Save rejected records
        if errors:

            rejected_records.append({
                "line": line_number,
                "errors": errors,
                "record": row
            })

            continue

        # Register identifier only after validation
        if unique_column:

            unique_value = cleaned.get(
                unique_column
            )

            if unique_value is not None:

                seen_ids.add(unique_value)

        # Save valid record
        valid_records.append(cleaned)

    return valid_records, rejected_records


# ==================================================
# 17. SAVE JSON FILE
# ==================================================

def save_json(data, output_file):

    output_file.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    # Write to a temporary file first
    temp_file = output_file.with_name(
        output_file.name + ".tmp"
    )

    try:

        with temp_file.open(
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                data,
                file,
                indent=4,
                ensure_ascii=False,
                allow_nan=False
            )

        # Replace existing output safely
        temp_file.replace(output_file)

    finally:

        if temp_file.exists():

            temp_file.unlink()


# ==================================================
# 18. DISPLAY REJECTION WARNINGS
# ==================================================

def display_warnings(rejected_records):

    if not rejected_records:
        return

    print("  Validation warnings:")

    # Display limited warnings in the terminal
    for record in rejected_records[:MAX_WARNINGS]:

        errors = "; ".join(
            record["errors"]
        )

        print(
            f"    Row {record['line']}: {errors}"
        )

    # Full details are saved in rejected JSON
    remaining = (
        len(rejected_records)
        - MAX_WARNINGS
    )

    if remaining > 0:

        print(
            f"    ... {remaining} additional "
            f"rejected records"
        )

    print()


# ==================================================
# 19. PROCESS EACH CSV FILE
# ==================================================

def process_file(input_file, index, total_files):

    start = perf_counter()

    print(
        f"\n[{index}/{total_files}] "
        f"{input_file.name}"
    )

    print("-" * WIDTH)

    # Read CSV
    headers, rows, malformed = read_csv(
        input_file
    )

    # Generate dynamic schema
    schema = generate_schema(
        headers,
        rows
    )

    # Clean and validate records
    valid_records, rejected = clean_records(
        rows,
        schema
    )

    # Combine all rejected records
    rejected_records = sorted(
        malformed + rejected,
        key=lambda item: item["line"]
    )

    # Dynamic filenames
    output_file = OUTPUT_DIR / (
        input_file.stem + "_json.json"
    )

    rejected_file = REJECTED_DIR / (
        input_file.stem + "_rejected.json"
    )

    # Save accepted records
    save_json(
        valid_records,
        output_file
    )

    # Save rejected records and reasons
    save_json(
        rejected_records,
        rejected_file
    )

    # Calculate counts
    valid_count = len(valid_records)

    rejected_count = len(rejected_records)

    total_count = valid_count + rejected_count

    # Calculate acceptance rate
    acceptance_rate = (
        valid_count / total_count * 100
        if total_count
        else 0
    )

    # Summarize schema
    type_counts = Counter(
        schema["columns"].values()
    )

    type_summary = ", ".join(
        f"{data_type}={count}"
        for data_type, count in sorted(
            type_counts.items()
        )
    )

    # Calculate processing time
    duration = perf_counter() - start

    # Status
    status = (
        "WARNING"
        if rejected_count
        else "SUCCESS"
    )

    # Display identifier ambiguity
    if (
        not schema["unique"]
        and len(schema["identifier_candidates"]) > 1
    ):

        print(
            "  WARNING: Multiple possible identifier "
            "columns found."
        )

        print(
            "  Duplicate checking skipped because "
            "the unique key is ambiguous."
        )

        print()

        status = "WARNING"

    # Display rejection warnings
    display_warnings(rejected_records)

    # File processing summary
    print(
        f"  {'Columns':22}: "
        f"{len(headers)}"
    )

    print(
        f"  {'Data types':22}: "
        f"{type_summary}"
    )

    print(
        f"  {'Required columns':22}: "
        f"{len(schema['required'])}"
    )

    print(
        f"  {'Unique identifier':22}: "
        f"{schema['unique'] or 'Not detected'}"
    )

    print(
        f"  {'Total records':22}: "
        f"{total_count}"
    )

    print(
        f"  {'Valid records':22}: "
        f"{valid_count}"
    )

    print(
        f"  {'Rejected records':22}: "
        f"{rejected_count}"
    )

    print(
        f"  {'Acceptance rate':22}: "
        f"{acceptance_rate:.2f}%"
    )

    print(
        f"  {'Output file':22}: "
        f"{output_file.name}"
    )

    print(
        f"  {'Rejected file':22}: "
        f"{rejected_file.name}"
    )

    print(
        f"  {'Processing time':22}: "
        f"{duration:.3f}s"
    )

    print(
        f"  {'Status':22}: "
        f"{status}"
    )

    # Return processing information
    return {
        "filename": input_file.name,
        "schema": schema,
        "total": total_count,
        "valid": valid_count,
        "rejected": rejected_count,
        "status": status,
        "duration": duration
    }


# ==================================================
# 20. FINAL PROCESSING SUMMARY
# ==================================================

def print_summary(
    results,
    failed_files,
    duration,
    schema_saved
):

    filename_width = max(
        [25] + [
            len(item["filename"])
            for item in results
        ]
    )

    width = max(
        WIDTH,
        filename_width + 40
    )

    total_valid = sum(
        item["valid"]
        for item in results
    )

    total_rejected = sum(
        item["rejected"]
        for item in results
    )

    total_records = (
        total_valid + total_rejected
    )

    successful = sum(
        item["status"] == "SUCCESS"
        for item in results
    )

    warnings = sum(
        item["status"] == "WARNING"
        for item in results
    )

    acceptance_rate = (
        total_valid / total_records * 100
        if total_records
        else 0
    )

    print("\n" + "=" * width)

    print(
        "FINAL PROCESSING SUMMARY".center(width)
    )

    print("=" * width)

    # Table header
    print(
        f"{'File Name':<{filename_width}}"
        f"{'Total':>8}"
        f"{'Valid':>8}"
        f"{'Rejected':>10}"
        f"{'Status':>14}"
    )

    print("-" * width)

    # File results
    for result in results:

        print(
            f"{result['filename']:<{filename_width}}"
            f"{result['total']:>8}"
            f"{result['valid']:>8}"
            f"{result['rejected']:>10}"
            f"{result['status']:>14}"
        )

    print("-" * width)

    # Total records
    print(
        f"{'TOTAL':<{filename_width}}"
        f"{total_records:>8}"
        f"{total_valid:>8}"
        f"{total_rejected:>10}"
    )

    print("=" * width)

    # Overall processing details
    print(
        f"\n  {'Files processed':25}: "
        f"{len(results)}"
    )

    print(
        f"  {'Successful files':25}: "
        f"{successful}"
    )

    print(
        f"  {'Files with warnings':25}: "
        f"{warnings}"
    )

    print(
        f"  {'Failed files':25}: "
        f"{len(failed_files)}"
    )

    print(
        f"\n  {'Total records':25}: "
        f"{total_records}"
    )

    print(
        f"  {'Valid records':25}: "
        f"{total_valid}"
    )

    print(
        f"  {'Rejected records':25}: "
        f"{total_rejected}"
    )

    print(
        f"  {'Acceptance rate':25}: "
        f"{acceptance_rate:.2f}%"
    )

    print(
        f"  {'Total execution time':25}: "
        f"{duration:.3f}s"
    )

    schema_status = (
        "output/schemas.json"
        if schema_saved
        else "NOT SAVED"
    )

    print(
        f"  {'Generated schema':25}: "
        f"{schema_status}"
    )

    print(
        f"  {'Rejected records folder':25}: "
        f"output/rejected/"
    )

    # Failed files
    if failed_files:

        print("\nFAILED FILES")
        print("-" * width)

        for item in failed_files:

            print(
                f"  File  : {item['filename']}"
            )

            print(
                f"  Error : {item['error']}"
            )

    print("\n" + "=" * width)

    if failed_files or not schema_saved:

        message = "COMPLETED WITH ERRORS"

    elif warnings:

        message = "COMPLETED WITH WARNINGS"

    else:

        message = "ALL FILES PROCESSED SUCCESSFULLY"

    print(message.center(width))

    print("=" * width)


# ==================================================
# 21. MAIN APPLICATION
# ==================================================

def main():

    start = perf_counter()

    try:

        # Automatically create project directories
        DATA_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        OUTPUT_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        REJECTED_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        # Automatically detect CSV files
        csv_files = sorted(
            file_path
            for file_path in DATA_DIR.iterdir()
            if file_path.is_file()
            and file_path.suffix.lower() == ".csv"
        )

        schemas = {}
        results = []
        failed_files = []

        # Application heading
        print("\n" + "=" * WIDTH)

        print(
            "DYNAMIC CSV VALIDATOR & JSON CLEANER"
            .center(WIDTH)
        )

        print("=" * WIDTH)

        print(
            "  Started       : "
            + datetime.now().strftime(
                "%Y-%m-%d %H:%M:%S"
            )
        )

        print(
            f"  Input folder  : {DATA_DIR.name}"
        )

        print(
            f"  Output folder : {OUTPUT_DIR.name}"
        )

        print(
            f"  Total files   : {len(csv_files)}"
        )

        print("=" * WIDTH)

        # Check input folder
        if not csv_files:

            print(
                "\nNo CSV files found in data folder."
            )

            return

        # Process all CSV files
        for index, input_file in enumerate(
            csv_files,
            start=1
        ):

            try:

                result = process_file(
                    input_file,
                    index,
                    len(csv_files)
                )

                results.append(result)

                schemas[input_file.stem] = (
                    result["schema"]
                )

            except (
                OSError,
                ValueError,
                csv.Error,
                OverflowError
            ) as error:

                failed_files.append({
                    "filename": input_file.name,
                    "error": str(error)
                })

                print("  Status : FAILED")

                print(f"  Error  : {error}")

        # Automatically save generated schemas
        schema_saved = False

        try:

            save_json(
                schemas,
                OUTPUT_DIR / "schemas.json"
            )

            schema_saved = True

        except (OSError, ValueError) as error:

            print(
                f"Schema save failed: {error}"
            )

        # Calculate total execution time
        duration = perf_counter() - start

        # Display final processing report
        print_summary(
            results,
            failed_files,
            duration,
            schema_saved
        )

    except OSError as error:

        print(
            f"Application error: {error}"
        )


# ==================================================
# 22. START PROGRAM
# ==================================================

if __name__ == "__main__":

    main()
