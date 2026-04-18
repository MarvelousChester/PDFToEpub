# PDF to EPUB

PDF to EPUB is a Python service and CLI for converting PDFs into readable EPUB files by running Mistral OCR behind private Google Cloud Run services.

## Architecture

- `pdf2epub-api`: private Cloud Run service for job submission, status, and artifact download.
- `pdf2epub-worker`: private Cloud Run service invoked by Cloud Tasks for OCR and EPUB generation.
- `GCS`: stores source PDFs, job manifests, normalized markdown, and final EPUB artifacts.
- `Mistral OCR`: extracts structured markdown from uploaded PDFs.
- `CLI`: uploads a local PDF, polls job state, and downloads the EPUB with `gcloud` identity tokens.

## Local install

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
```

## Required environment

Server-side:

```bash
export GOOGLE_CLOUD_PROJECT="your-project-id"
export GCP_REGION="northamerica-northeast2"
export PDF2EPUB_BUCKET="your-project-id-pdf2epub"
export PDF2EPUB_QUEUE="pdf2epub-jobs"
export PDF2EPUB_WORKER_URL="https://pdf2epub-worker-xxxxx-uc.a.run.app"
export PDF2EPUB_TASKS_INVOKER_SERVICE_ACCOUNT="pdf2epub-tasks-invoker@your-project-id.iam.gserviceaccount.com"
export MISTRAL_API_KEY="..."
```

CLI-side:

```bash
export PDF2EPUB_API_URL="https://pdf2epub-api-xxxxx-uc.a.run.app"
```

## CLI usage

```bash
pdf2epub convert ./book.pdf --wait --out ./downloads
pdf2epub status <job-id>
pdf2epub download <job-id> --out ./downloads/book.epub
pdf2epub deploy --project your-project-id --region northamerica-northeast2
```

## Deployment

The repo includes `gcloud` scripts under `scripts/`:

- `scripts/bootstrap_gcp.sh`: enables APIs, creates the bucket, queue, service accounts, Artifact Registry repository, and Secret Manager secret.
- `scripts/deploy.sh`: builds the container with Cloud Build and deploys both Cloud Run services.

If `MISTRAL_API_KEY` is set in your shell when running either script, the key is added as the latest version of the Secret Manager secret.

