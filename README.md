# PDF to EPUB

PDF to EPUB is a local Python CLI that converts PDFs into readable EPUB files by rendering PDF pages locally and sending them to GLM-OCR running on Ollama.

## Local install

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
```

If you pulled new changes to the OCR client or dependencies, rerun `pip install -e .` in the active virtual environment before testing again.

Before running the CLI locally, make sure Ollama is running and the model is installed:

```powershell
ollama pull glm-ocr:latest
ollama serve
```

## Required environment

```powershell
$env:OLLAMA_BASE_URL="http://127.0.0.1:11434"
$env:OLLAMA_MODEL="glm-ocr:latest"
$env:PDF2EPUB_MAX_PDF_BYTES="536870912"
$env:PDF2EPUB_OCR_MAX_CHUNK_PAGES="30"
$env:PDF2EPUB_OCR_MAX_CHUNK_BYTES="7340032"
$env:PDF2EPUB_OCR_TIMEOUT_MS="300000"
$env:PDF2EPUB_OCR_RENDER_DPI="144"
$env:PDF2EPUB_OCR_PROMPT="Text Recognition:"
```

`OLLAMA_BASE_URL` defaults to `http://127.0.0.1:11434`. `OLLAMA_MODEL` defaults to `glm-ocr:latest`. `PDF2EPUB_OCR_RENDER_DPI` controls the PDF-to-image render resolution before each page is sent to Ollama. `PDF2EPUB_OCR_PROMPT` defaults to `Text Recognition:` because that is the documented GLM-OCR recognition prompt.

## CLI usage

The current CLI is a single-command app, so use `pdf2epub <pdf-path>` and do not include a `convert` subcommand.

```powershell
pdf2epub .\book.pdf --out .\downloads
pdf2epub .\book.pdf --out .\downloads --title "My Book" --author "Author Name"
pdf2epub .\book.pdf --out .\downloads --chunk-pages 30 --max-chunk-bytes 7340032
```

If `pdf2epub` is not on your `PATH`, run the installed executable directly:

```powershell
.\.venv\Scripts\pdf2epub.exe .\book.pdf --out .\downloads
```

The converter writes:

- an EPUB file
- an optional Markdown file
- an optional JSON manifest with chunk metadata and confidence summaries

## Large PDFs

Large PDFs are processed in chunks locally before OCR. Each chunk is rasterized page by page and each page image is sent to Ollama. The CLI splits the source PDF into multiple temporary sub-PDFs, each capped by:

- a maximum page count, default `30`
- a maximum PDF chunk size, default `7 MiB`

This is intended for books in the `400` to `500` page range where a single OCR request would exceed the documented partner-model limits.

The default input size limit is `512 MiB`. If your PDFs are larger than that, raise `PDF2EPUB_MAX_PDF_BYTES`.

