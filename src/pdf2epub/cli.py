from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any

import httpx
import typer
from dotenv import load_dotenv


app = typer.Typer(help="Submit and manage PDF to EPUB conversion jobs.")
load_dotenv()


def _api_url(value: str | None) -> str:
    base_url = value or os.getenv("PDF2EPUB_API_URL", "")
    if not base_url:
        raise typer.BadParameter("set PDF2EPUB_API_URL or pass --api-url")
    return base_url.rstrip("/")


def _print_json(payload: Any) -> None:
    typer.echo(json.dumps(payload, indent=2, sort_keys=True))


def _identity_token(base_url: str) -> str:
    command = ["gcloud", "auth", "print-identity-token", f"--audiences={base_url}"]
    try:
        return subprocess.check_output(command, text=True).strip()
    except subprocess.CalledProcessError as exc:
        raise typer.Exit(code=1) from exc


def _client(base_url: str) -> httpx.Client:
    token = _identity_token(base_url)
    return httpx.Client(
        base_url=base_url,
        headers={"Authorization": f"Bearer {token}"},
        timeout=300.0,
        follow_redirects=True,
    )


def _resolve_output_path(out: Path | None, job_id: str, title: str | None, suffix: str) -> Path:
    if out is None:
        name = (title or job_id).replace("/", "-")
        return Path.cwd() / f"{name}{suffix}"
    if out.exists() and out.is_dir():
        name = (title or job_id).replace("/", "-")
        return out / f"{name}{suffix}"
    return out


@app.command()
def convert(
    pdf_path: Path = typer.Argument(..., exists=True, dir_okay=False, readable=True),
    wait: bool = typer.Option(False, "--wait", help="Wait for the conversion to complete."),
    out: Path | None = typer.Option(None, "--out", help="Download directory or target file when used with --wait."),
    title: str | None = typer.Option(None, "--title"),
    author: str | None = typer.Option(None, "--author"),
    api_url: str | None = typer.Option(None, "--api-url"),
    poll_interval: int = typer.Option(5, "--poll-interval", min=1),
) -> None:
    base_url = _api_url(api_url)
    with _client(base_url) as client, pdf_path.open("rb") as handle:
        response = client.post(
            "/jobs",
            files={"pdf": (pdf_path.name, handle, "application/pdf")},
            data={key: value for key, value in {"title": title, "author": author}.items() if value},
        )
        response.raise_for_status()
        created = response.json()
        _print_json(created)

    job_id = created["job_id"]
    if not wait:
        return

    while True:
        status_response = status(job_id=job_id, api_url=base_url, emit=False)
        state = status_response["status"]
        if state in {"succeeded", "failed"}:
            break
        time.sleep(poll_interval)

    if state != "succeeded":
        raise typer.Exit(code=1)

    download(job_id=job_id, out=out, api_url=base_url)


@app.command()
def status(
    job_id: str,
    api_url: str | None = typer.Option(None, "--api-url"),
    emit: bool = True,
) -> dict[str, Any]:
    base_url = _api_url(api_url)
    with _client(base_url) as client:
        response = client.get(f"/jobs/{job_id}")
        response.raise_for_status()
        payload = response.json()
    if emit:
        _print_json(payload)
    return payload


@app.command()
def download(
    job_id: str,
    out: Path | None = typer.Option(None, "--out"),
    api_url: str | None = typer.Option(None, "--api-url"),
    kind: str = typer.Option("epub", "--kind", help="epub, markdown, or manifest"),
) -> None:
    base_url = _api_url(api_url)
    manifest = status(job_id=job_id, api_url=base_url, emit=False)
    suffix = ".epub" if kind == "epub" else ".md" if kind == "markdown" else ".json"
    output_path = _resolve_output_path(out, job_id, manifest.get("title"), suffix)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with _client(base_url) as client:
        response = client.get(f"/jobs/{job_id}/artifact/{kind}")
        response.raise_for_status()
        output_path.write_bytes(response.content)

    typer.echo(str(output_path))


@app.command()
def deploy(
    project: str = typer.Option(..., "--project"),
    region: str = typer.Option("northamerica-northeast2", "--region"),
) -> None:
    script = Path(__file__).resolve().parents[2] / "scripts" / "deploy.sh"
    subprocess.run(
        ["bash", str(script)],
        check=True,
        env={
            **os.environ,
            "PROJECT_ID": project,
            "REGION": region,
        },
    )


if __name__ == "__main__":
    app()
