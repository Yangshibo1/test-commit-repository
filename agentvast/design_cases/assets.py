"""Fetch bounded public evidence without running third-party code."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import urllib.request


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def fetch(url, path, limit=20 * 1024 * 1024, pdf=False):
    path = Path(path)
    record = {"url": url, "path": str(path), "checked_at": datetime.now(timezone.utc).isoformat()}
    try:
        if path.exists():
            content = path.read_bytes()
        else:
            request = urllib.request.Request(url, headers={"User-Agent": "AgentVAST-design-cases/0.4"})
            with urllib.request.urlopen(request, timeout=35) as response:
                content = response.read(limit + 1)
                record["resolved_url"] = response.url
            if len(content) > limit:
                raise ValueError("resource exceeds configured byte limit")
            if pdf and not content.startswith(b"%PDF"):
                raise ValueError("resource is not a PDF")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        if pdf and not content.startswith(b"%PDF"):
            raise ValueError("cached resource is not a PDF")
        record.update(status="downloaded", bytes=len(content), sha256=hashlib.sha256(content).hexdigest())
    except Exception as error:
        record.update(status="failed", error=str(error)[:300])
    return record


def fetch_papers(source, destination):
    destination = Path(destination)
    cases = read_jsonl(source)
    def one(case):
        result = fetch(case["paper_pdf_url"], destination / "evidence" / case["case_id"] / "paper.pdf", pdf=True)
        result.update(case_id=case["case_id"], kind="paper_pdf")
        if result["status"] == "downloaded":
            import fitz
            folder = Path(result["path"]).parent
            try:
                with fitz.open(result["path"]) as document:
                    pages = []
                    for index, page in enumerate(document):
                        text = page.get_text(sort=True)
                        text_path = folder / f"page-{index+1}.txt"
                        text_path.write_text(text, encoding="utf-8")
                        image_path = folder / f"page-{index+1}.png"
                        page.get_pixmap(matrix=fitz.Matrix(1.25, 1.25), alpha=False).save(image_path)
                        pages.append({"page": index+1, "text_path": str(text_path.relative_to(destination)), "image_path": str(image_path.relative_to(destination))})
                    result.update(pages=pages, local_parse_status="parsed")
            except Exception as error:
                result.update(local_parse_status="failed", parse_error=str(error))
        result["path"] = str(Path(result["path"]).relative_to(destination))
        return result
    with ThreadPoolExecutor(max_workers=4) as pool:
        papers = list(pool.map(one, [case for case in cases if case.get("paper_pdf_url")]))
    write_json(destination / "data/assets.json", papers)
    return papers


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    records = fetch_papers(args.source, args.output)
    for record in records:
        print(record["case_id"], record["status"], record.get("error", record.get("local_parse_status")))
