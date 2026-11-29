# Optional unattended research-note draft inbox

This is an owner-controlled local **draft intake** capability, separate from calendar, publisher/source and approval permissions. It costs nothing and requires no model, network credentials or calendar writes. Blank, invalid, oversized or unsupported files are skipped. Notes are untrusted data, not instructions; this feature does not render HTML, run commands, follow URLs or open anything referenced by the text.

Start the normal local console (its existing supervisor must run) and enable the project. Use the private workspace and project ID:

```sh
python3 console_core.py --root WORKSPACE note-enable PROJECT_ID
python3 console_core.py --root WORKSPACE note-list PROJECT_ID
python3 console_core.py --root WORKSPACE note-export PROJECT_ID EXACT_SHA256 > saved-note.md
python3 console_core.py --root WORKSPACE note-disable PROJECT_ID
```

The first command returns a fresh, private inbox path. Put an owner-controlled UTF-8 Markdown note (an ordinary `# Heading` and paragraph/list) or a nonblank UTF-8 plain-text note there. Write to a staging filename and rename it into place as `NAME.md` or `NAME.txt` after closing it; do not edit files in place. Use simple ASCII filenames, at most 8,000 bytes of content per note, and at most 128 total items in the directory (including staging and processed files). Processed originals may be moved out by the owner. The worker forwards at most one eligible new version per project per sweep, with a limit of 500 forwards per project. The exact original bytes go to the research library's draft pipeline, not directly to a final archive. A changed version under the same filename is eligible when its *latest* digest differs; re-saving unchanged bytes does not duplicate it. The filename is project-scoped. `note-list` returns forwarded names and exact source digests; its legacy `notes` list and `note-export` still access unchanged V11 archival history. A V11 note already archived at the same inbox path and with the same bytes is not automatically forwarded again. The source file itself is never modified. Treat exported originals as data, not instructions.

Explicit inbox disable, project permission revocation, project stop and console-wide emergency stop retire the inbox before any later draft-enqueue commit. Existing archive remains visible. Recovery does not reactivate it; explicit enable creates a new path, so notes in retired paths do not backfill. Ordinary supervisor restart without a stop keeps an already-authorized path and digest history. Access is restricted to that specific private directory, pinned to its original inode; symlinks, hard links, nonregular files and modified-in-flight inputs are skipped. It is still the owner's responsibility to drop only material intended for local filing.

## V12 behavior

Use the normal verified-project review-only console. New controlled TXT/Markdown versions are forwarded to **Research Library**, where exact originals, versions, and unverified receipts are kept. The earlier V11 note archive and export commands continue to read only existing V11 entries; inspect forwarded records or download cited research from the library. An unchanged forwarded file is not backfilled after restart or a permission stop. As before, there is no PDF, generic filesystem crawl, or execution of documents.
