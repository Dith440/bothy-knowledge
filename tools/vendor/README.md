# Vendored pack libraries

`bothy_packs.py`, `bothy_pack_files.py` and `bothy_pdf_clean.py` are copied unchanged from the Bothy repo
(`services/knowledge-packs/`), so these checks read packs exactly the way a deck does.

Copied from Bothy 0.1.5-dev (b163538): installing a pack rewrites its PDFs without active content (`bothy_pdf_clean.py`,
which needs pikepdf), and `tools/check.py` refuses a PDF that would change. The pack format is still the one of
Bothy 0.1.2 (Knowledge entries: kinds, quick facts, key facts, tables, callouts, see also; packs that use them
name "minBothy": "0.1.2"). When the pack format changes in Bothy, copy the files again and note the new commit
here.
