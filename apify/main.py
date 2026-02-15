"""
ChunkHive Apify Actor - Cloud deployment of chunkhive package
Converts Git repositories OR pasted code into hierarchical, semantic chunks.
"""

import asyncio
import subprocess
import json
import tempfile
import textwrap
from pathlib import Path
from typing import Dict, Any

from apify import Actor


async def main():
    async with Actor() as actor:
        try:
            # 1️⃣ Read input
            actor_input = await actor.get_input() or {}
            actor.log.info(f"Starting ChunkHive with input: {actor_input}")

            # 2️⃣ Normalize inputs
            repo_url = (actor_input.get("repo_url") or "").strip()
            code_text = (actor_input.get("code_text") or "").strip()

            extensions = actor_input.get("extensions")
            max_files = actor_input.get("maxFiles") or actor_input.get("max_files")
            output_name = actor_input.get("output_name", "chunks")

            # 3️⃣ Decide mode
            if code_text:
                mode = "paste"
            elif repo_url:
                mode = "repo"
            else:
                raise ValueError(
                    "You must provide either 'repo_url' (repository mode) "
                    "or 'code_text' (paste code mode)."
                )

            # 4️⃣ Temporary workspace
            with tempfile.TemporaryDirectory() as temp_dir:
                temp_path = Path(temp_dir)

                if mode == "repo":
                    result = await process_repository(
                        actor=actor,
                        repo_url=repo_url,
                        output_name=output_name,
                        extensions=extensions,
                        max_files=max_files,
                        temp_dir=temp_path,
                    )
                else:
                    result = await process_pasted_code(
                        actor=actor,
                        code_text=code_text,
                        output_name=output_name,
                        temp_dir=temp_path,
                    )

                # 5️⃣ Store summary (KV store, not dataset)
                await actor.set_value("run_summary", result)

                actor.log.info(
                    f"✅ Processing complete — {result.get('chunks_count', 0)} chunks created"
                )

        except Exception as e:
            error_msg = f"Actor failed: {str(e)}"
            actor.log.error(error_msg)
            await actor.set_value(
                "run_error",
                {
                    "status": "error",
                    "message": error_msg,
                },
            )


async def process_repository(
    actor: Actor,
    repo_url: str,
    output_name: str,
    extensions: str | None,
    max_files: int | None,
    temp_dir: Path,
) -> Dict[str, Any]:
    """Run chunkhive CLI in repository mode"""

    output_path = temp_dir / "output"
    output_path.mkdir(exist_ok=True)

    cmd = [
        "chunkhive",
        "chunk",
        "repo",
        repo_url,
        "--name",
        output_name,
        "-o",
        str(output_path),
        "--stats",
    ]

    if extensions:
        cmd.extend(["--extensions", extensions])
    if max_files:
        cmd.extend(["--max-files", str(max_files)])

    actor.log.info(f"Running command: {' '.join(cmd)}")

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=str(temp_dir),
            timeout=7200,
            check=True,
        )

        if result.stdout:
            actor.log.info(result.stdout[:1000])
        if result.stderr:
            actor.log.warning(result.stderr[:500])

        summary = await collect_and_push_chunks(
            actor=actor,
            output_path=output_path,
            output_name=output_name,
        )

        summary.update(
            {
                "status": "success",
                "mode": "repo",
                "repository": repo_url,
                "command": " ".join(cmd),
            }
        )

        return summary

    except subprocess.TimeoutExpired:
        raise RuntimeError("Chunking timed out after 2 hours")
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"chunkhive failed: {e.stderr[:500]}")


async def process_pasted_code(
    actor: Actor,
    code_text: str,
    output_name: str,
    temp_dir: Path,
) -> Dict[str, Any]:
    """Chunk pasted code by writing it as a virtual single file"""

    repo_dir = temp_dir / "pasted_repo"
    repo_dir.mkdir(parents=True, exist_ok=True)

    file_path = repo_dir / "pasted_code.py"
    file_path.write_text(
        textwrap.dedent(code_text),
        encoding="utf-8",
    )

    output_path = temp_dir / "output"
    output_path.mkdir(exist_ok=True)

    cmd = [
        "chunkhive",
        "chunk",
        "local",
        str(repo_dir),
        "--name",
        output_name,
        "-o",
        str(output_path),
        "--stats",
    ]

    actor.log.info(f"Running paste-mode command: {' '.join(cmd)}")

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        cwd=str(temp_dir),
        timeout=1800,
        check=True,
    )

    if result.stdout:
        actor.log.info(result.stdout[:1000])
    if result.stderr:
        actor.log.warning(result.stderr[:500])

    summary = await collect_and_push_chunks(
        actor=actor,
        output_path=output_path,
        output_name=output_name,
    )

    summary.update(
        {
            "status": "success",
            "mode": "paste",
            "virtual_file": "pasted_code.py",
            "command": " ".join(cmd),
        }
    )

    return summary


async def collect_and_push_chunks(
    actor: Actor,
    output_path: Path,
    output_name: str,
) -> Dict[str, Any]:
    """Push chunk rows to dataset and collect metadata"""

    chunks_file = None
    for pattern in [f"{output_name}.jsonl", "chunks.jsonl", "*.jsonl"]:
        matches = list(output_path.rglob(pattern))
        if matches:
            chunks_file = matches[0]
            break

    if not chunks_file or not chunks_file.exists():
        raise RuntimeError("No chunks file produced by chunkhive")

    actor.log.info(f"Using chunks file: {chunks_file}")

    chunk_count = 0
    with open(chunks_file, "r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                chunk = json.loads(line)
                await actor.push_data(chunk)
                chunk_count += 1

                if line_no % 1000 == 0:
                    actor.log.info(f"Pushed {line_no} chunks")

            except json.JSONDecodeError as e:
                actor.log.warning(f"Line {line_no}: invalid JSON ({e})")

    summary: Dict[str, Any] = {
        "chunks_count": chunk_count,
        "output_files": [chunks_file.name],
    }

    stats_candidates = [
        chunks_file.parent / f"{output_name}_stats.json",
        chunks_file.parent / "stats.json",
    ]

    for stats_file in stats_candidates:
        if stats_file.exists():
            with open(stats_file, "r") as f:
                summary["stats"] = json.load(f)
                summary["output_files"].append(stats_file.name)
            break

    return summary


if __name__ == "__main__":
    asyncio.run(main())