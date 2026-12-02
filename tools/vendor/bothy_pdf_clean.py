"""PDFs without active content: what a Bothy keeps of every PDF that comes into a pack.

A PDF can carry JavaScript, actions that run when it opens or when a page or field is touched, files inside it,
media, and links to programs or other files. None of that is needed to read a book or a manual, and a Bothy opens
pack PDFs on its own address, so all of it is taken out when a pack is installed (from a pack file or the community
collection) and when a PDF is added in the editor. The community site and the collection's checks do the same.

    python3 bothy_pdf_clean.py FILE.pdf ...     clean files in place and say what was removed
    python3 -I bothy_pdf_clean.py < in > out    what clean_bytes runs: its own process, with memory and CPU limits

Exit codes of the second form: 0 cleaned (the PDF on stdout, what was removed on the last line of stderr), 2 password-protected,
3 not a readable PDF, 4 pikepdf (python3-pikepdf) isn't installed.
"""
import io
import os
import subprocess
import sys

MEMORY = 512 * 1024 ** 2
CPU_SECONDS = 60
TIMEOUT = 120

# Actions that run something, open another file or send data. Links to web pages stay (only http, https and mailto).
ACTIONS_OUT = {"/JavaScript", "/Launch", "/ImportData", "/SubmitForm", "/ResetForm", "/RichMediaExecute",
               "/Rendition", "/Movie", "/Sound", "/GoToE", "/GoToR", "/GoTo3DView", "/Hide"}
# Keys whose value is a script, an action that runs by itself, a file inside the PDF or a form that needs code.
KEYS_OUT = {"/JS", "/JavaScript", "/AA", "/OpenAction", "/EmbeddedFiles", "/EF", "/XFA",
            "/RichMediaContent", "/RichMediaSettings", "/3DD", "/Movie", "/Sound"}
LINK_SCHEMES = ("http://", "https://", "mailto:")
REMOVED = "removed: "  # the filter's last line on stderr

# What the removed names mean, for people.
WHAT = {"/JS": "scripts", "/JavaScript": "scripts", "/AA": "automatic actions", "/OpenAction": "automatic actions",
        "/EmbeddedFiles": "attached files", "/EF": "attached files", "/FileAttachment": "attached files",
        "/XFA": "a scripted form", "/Launch": "links to programs", "/GoToR": "links to other files",
        "/GoToE": "links to other files", "/URI": "unsafe links"}


class PdfProblem(ValueError):
    """A PDF a Bothy can't take, with the reason in words."""


def describe(removed):
    """["/JS", "/OpenAction", ...] as "scripts, automatic actions"."""
    words = []
    for name in removed:
        word = WHAT.get(name, "media and other active content")
        if word not in words:
            words.append(word)
    return ", ".join(words)


def clean(raw):
    """The PDF in `raw` rewritten without active content, and the names of what was taken out (in this process)."""
    import pikepdf
    removed = set()
    with pikepdf.open(io.BytesIO(raw)) as pdf:
        # Every indirect object, and every dictionary and array written directly inside one.
        todo = [obj for obj in pdf.objects if isinstance(obj, (pikepdf.Dictionary, pikepdf.Array, pikepdf.Stream))]
        todo.append(pdf.trailer)
        while todo:
            obj = todo.pop()
            if isinstance(obj, pikepdf.Array):
                children = list(obj)
            else:
                action = obj.get("/S")
                uri = obj.get("/URI")
                unsafe_link = (action == "/URI" and not (isinstance(uri, pikepdf.String)
                               and str(uri).strip().lower().startswith(LINK_SCHEMES)))
                if isinstance(action, pikepdf.Name) and (str(action) in ACTIONS_OUT or unsafe_link):
                    removed.add(str(action))
                    for key in list(obj.keys()):
                        del obj[key]
                    continue
                for key in list(obj.keys()):
                    if key in KEYS_OUT:
                        removed.add(key)
                        del obj[key]
                if obj.get("/Subtype") == "/FileAttachment" and "/FS" in obj:
                    removed.add("/FileAttachment")
                    del obj["/FS"]
                children = [obj[key] for key in obj.keys()]
            todo.extend(child for child in children
                        if isinstance(child, (pikepdf.Dictionary, pikepdf.Array)) and not child.is_indirect)
        out = io.BytesIO()
        # Streams are copied as they are (never unpacked), objects nothing points at any more are left out, and the
        # same file always gives the same result. Encryption, if any, is removed.
        pdf.save(out, stream_decode_level=pikepdf.StreamDecodeLevel.none, encryption=False,
                 deterministic_id=True, fix_metadata_version=False)
    return out.getvalue(), sorted(removed)


def clean_bytes(raw, name="The PDF"):
    """clean(), in its own process with memory and CPU limits. Returns (data, removed); raises PdfProblem."""
    try:
        done = subprocess.run([sys.executable, "-I", "-B", os.path.abspath(__file__)], input=raw,
                              capture_output=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        raise PdfProblem(f"{name} took too long to check")
    if done.returncode == 2:
        raise PdfProblem(f"{name} is password-protected; save it without the password first")
    if done.returncode == 4:
        raise PdfProblem("this Bothy can't check PDFs yet: python3-pikepdf is missing (updating Bothy installs it)")
    if done.returncode != 0 or not done.stdout.startswith(b"%PDF-"):
        raise PdfProblem(f"{name} isn't a readable PDF")
    lines = done.stderr.decode("ascii", "replace").splitlines()  # warnings may come first; the last line is ours
    return done.stdout, [w for w in (lines[-1] if lines else "").removeprefix(REMOVED).split() if w.startswith("/")]


def clean_file(path):
    """Clean the PDF at `path` in place. Returns what was removed (empty: the file is unchanged)."""
    with open(path, "rb") as fh:
        raw = fh.read()
    data, removed = clean_bytes(raw, os.path.basename(path))
    if removed:
        tmp = path + ".clean"
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)
    return removed


def _limit():
    try:
        import resource
    except ImportError:  # Windows, where only checks run
        return
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    resource.setrlimit(resource.RLIMIT_CPU, (CPU_SECONDS, CPU_SECONDS))


def _filter():
    _limit()
    try:
        import pikepdf
    except ImportError:
        return 4
    raw = sys.stdin.buffer.read()
    try:
        data, removed = clean(raw)
    except pikepdf.PasswordError:
        return 2
    except (pikepdf.PdfError, ValueError, RecursionError, MemoryError):
        return 3
    sys.stdout.buffer.write(data)
    sys.stderr.write("\n" + REMOVED + " ".join(removed) + "\n")
    return 0


def main(paths):
    problems = 0
    for path in paths:
        try:
            removed = clean_file(path)
        except (PdfProblem, OSError) as exc:
            print(f"{path}: {exc}")
            problems += 1
            continue
        print(f"{path}: removed {describe(removed)}" if removed else f"{path}: nothing to remove")
    return min(problems, 100)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]) if len(sys.argv) > 1 else _filter())
