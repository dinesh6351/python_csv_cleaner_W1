# Python guide for the Data Cleaning Script mini capstone

Build a command-line program that turns a customer CSV into clean JSON. This is a beginner project for someone who already knows variables, loops, conditions, and functions. The same workflow comes up when a spreadsheet export needs to feed an API, database, or agent.

**Working result.** Give the program a CSV and a destination path. It checks the header, reads rows, validates each customer, logs skipped rows, and writes a JSON array. The included sample produces three customer objects.

**Tools and cost.** Use Python 3.12 and any text editor. The built-in `csv`, `json`, `logging`, and `unittest` modules handle parsing, export, messages, and tests. You can run everything locally at no tool or hosting cost, with no account, API key, or package installation. [Download Python](https://www.python.org/downloads/)

## Learning roadmap

| Topic | Why it matters | What you'll learn | What you'll build | How it is proved | Done when | Mini capstone | Capstone mission | What to submit | Capstone checks | Prerequisite |
|---|---|---|---|---|---|---|---|---|---|---|
| Python | Clean, validate, and hand off data safely for APIs and agents. | Lists, dictionaries and sets, memory basics, classes and methods, exceptions, and file I/O. | A `CustomerCleaner` class and a command-line CSV-to-JSON script. | Code review, test run, and a 10-minute live fix. | Three bad-input files pass and you score at least 3 out of 4 on the rubric. | Data Cleaning Script | Read customer CSV rows, reject invalid records, and export clean JSON. | Source code, generated JSON, and README. | Bad rows are skipped with a reason, and the output parses as JSON. | Basic programming |

## 1. Run the sample

Extract the project ZIP, then open a terminal in the extracted `python_csv_cleaner` folder. This folder contains `cleaner.py`, `test_cleaner.py`, `cleaned_customers.json`, and `data/` with the example inputs. The command line accepts the input and output paths as its two arguments.

**Windows (PowerShell)**

```powershell
py -3 --version
py -3 cleaner.py data/customers.csv cleaned_customers.json
py -3 -m json.tool cleaned_customers.json
py -3 -m unittest -v
```

If `py` is unavailable, try `python --version`. If it reports Python 3.12, replace `py -3` with `python` in the commands. If neither command runs, install Python and reopen PowerShell. [Python on Windows](https://docs.python.org/3.12/using/windows.html)

**macOS or Linux**

```bash
python3 --version
python3 cleaner.py data/customers.csv cleaned_customers.json
python3 -m json.tool cleaned_customers.json
python3 -m unittest -v
```

Look for three `WARNING` lines and `INFO Kept 3, skipped 3. Wrote cleaned_customers.json`. The `json.tool` command confirms that Python can parse the output. The tests also check which records were kept, since valid JSON can still contain incorrect data. If the script or input file is missing, check that the terminal is in the extracted project folder. If the output path names a missing folder, create that folder or use a filename in the project folder. [Python JSON command-line documentation](https://docs.python.org/3.12/library/json.html#command-line-interface)

## 2. Understand the input rules

Save input as comma-separated UTF-8 with exactly these three header fields. The columns may appear in any order. The names and addresses in the supplied files are synthetic examples.

| Field | Rule | Example |
|---|---|---|
| `customer_id` | After trimming, must be digits with a value greater than zero. The first valid row for each ID wins. IDs are compared and saved as text, so `001` and `1` are distinct. | `001` |
| `name` | Must contain something after trimming surrounding whitespace. | `Asha` |
| `email` | Must pass a basic shape check with one `@`, a dotted domain, and no whitespace. | `asha@example.com` |

Each row must have exactly three cells. An invalid row is skipped and produces a warning with its ending line number and rejection reason. Completely blank lines are ignored. A header-only file or a file with all rows rejected produces `[]`. A wrong header, unreadable file, or CSV syntax error raised by the parser ends the run with exit code `1`. A completed export returns `0`, including when some rows were skipped.

## 3. Rebuild the script in five passes

| Pass | Code to focus on | Check your work |
|---|---|---|
| 1. Open and parse | Use `with` to close the file automatically. Read the header and each row with `csv.reader`. Open as `utf-8-sig` with `newline=""` to accept an optional UTF-8 byte-order marker and let the CSV parser handle line endings. | `"Dev, Kumar"` stays in one cell because the CSV parser understands quotes. |
| 2. Validate one row | Use `clean_row()` to check the number of fields, pair the header with row values in a dictionary, trim values, and validate the three fields. The method raises `ValueError` with a short reason for bad data. | A blank name raises `ValueError`. A valid row returns a dictionary with three keys. |
| 3. Clean the whole file | Put the source path in a `CustomerCleaner` object. In `read_customers()`, catch each row's validation error, log the line number and reason, then continue. Keep accepted rows in a list and track their IDs in a set. | The first valid `003` is accepted, the later `003` is skipped, and the program still exports the earlier rows. |
| 4. Export safely | Write the customer list with `json.dump()`. Finish writing to a temporary file in the destination folder, then replace the destination. | A malformed CSV leaves any previous output in place. A complete run produces valid JSON and preserves Tamil characters. |
| 5. Add a command-line entry point | In `main()`, read the two paths with `argparse`, handle file-level errors, and return an exit code. | A missing input prints an error and exits with code `1`. The supplied example exits with code `0`. |

The CSV reader handles one row at a time. The list retains every accepted customer until export, and the set retains every accepted ID for duplicate checks. As the number of accepted rows grows, both take more memory. Open the source with `csv.reader` as shown in the program so quoted fields are parsed correctly. [Python CSV documentation](https://docs.python.org/3.12/library/csv.html)

## 4. Prove it works

The automated suite executes the script as a learner would from the command line. It checks that the output contains the right records, that expected warnings appear, and that file-level errors do not replace good output. Run `python3 -m unittest -v` or `py -3 -m unittest -v` on Windows. The three supplied bad-input files are also suitable for manual demos.

| Input | Expected result |
|---|---|
| `data/customers.csv` | Keeps `001`, `003`, and `005`. Skips three rows. Preserves the quoted comma and Tamil name. |
| `data/bad_values.csv` | Keeps `103`. Skips three rows with invalid field values. |
| `data/bad_width.csv` | Keeps `203`. Skips the short and long rows and reads the reordered header. |
| `data/duplicate_ids.csv` | Keeps `301` and `0301`. Skips the invalid email and the later valid duplicate. |
| Header-only or all-invalid CSV | Exports `[]`. |
| CSV with an unclosed quotation after a valid row | Exits with code `1` and preserves previous output. |

**Verified with Python 3.12.16 on Linux.** Nine automated tests passed, including all three bad-input fixtures. The generated sample JSON passed `json.tool`. Windows and macOS commands are provided for local use and were not executed for this guide.

## 5. Complete the 10-minute live fix

**Prompt.** Extend the cleaner so `Asha@EXAMPLE.COM` is saved as `Asha@example.com`. Preserve the characters before `@`. The starter keeps the supplied casing.

1. **Minutes 0–2.** Add a test with `Asha@EXAMPLE.COM` as input. Expect `Asha@example.com` in the JSON and run the suite to see the new test fail.
2. **Minutes 2–6.** Find the email validation in `clean_row()`. After validation, split the email into its two parts, lowercase the domain, then join them.
3. **Minutes 6–10.** Rerun every test. Explain where the new rule belongs, why the existing validation still runs, and what the new test proves.

### Capstone rubric

| One point per check | Evidence |
|---|---|
| Correct output | Sample JSON parses and contains exactly the three intended customers. |
| Robust input handling | All three bad-input files produce the expected IDs and warnings. |
| Readable, reproducible code | In review, explain the class, list, dictionary, set, and exception handling. The reviewer can follow the README and rerun the program. |
| Live fix | Demonstrate the rule change in 10 minutes with a new passing test and a green suite. |

The capstone is done when the three bad-input cases pass and the reviewer awards **at least 3 out of 4**. Submit your source code, generated JSON, and README. Bring the test output for the review. The automated checks support the rubric, while the code review and live fix are assessed with the learner present.

## 6. Run it as a repeatable batch job

For a recurring import on a local machine, keep the script in a versioned folder and first run it manually with full paths to the input and output. Then schedule that same command with Windows Task Scheduler or a Linux scheduler. Configure one run per destination at a time. Capture standard error, check the exit code, and monitor the totals of accepted and skipped rows. Set aside a copy of the last verified output if you need to restore it after a successful run overwrites the destination. Restrict access to customer files and share only synthetic data for the capstone.

The cleaner is designed for modest files and checks email format only. For very large customer exports, measure memory use on a representative synthetic file before relying on it in a scheduled job. Review your organization's rules for where real customer records can be stored and who can access them.
