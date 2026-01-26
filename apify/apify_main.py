"""
ChunkHive Apify Actor - Cloud deployment of chunkhive package
Converts Git repositories into hierarchical, semantic chunks for AI training.
"""
import asyncio
import subprocess
import sys
import json
import tempfile
from pathlib import Path
from typing import Dict, Any
from apify import Actor


async def main():
    async with Actor() as actor:
        try:
            # 1. Get input from user
            actor_input = await actor.get_input()
            actor.log.info(f'Starting ChunkHive with input: {actor_input}')
            
            # 2. Validate and parse input
            repo_url = actor_input.get('repo_url')
            
            if not repo_url:
                raise ValueError("'repo_url' is required")
            
            # 3. Create temp workspace
            with tempfile.TemporaryDirectory() as temp_dir:
                temp_path = Path(temp_dir)
                
                # 4. Process repository
                result = await process_repository(actor, repo_url, actor_input, temp_path)
                
                # 5. Save summary result
                await actor.push_data(result)
                
                actor.log.info(f'✅ Processing complete: {result.get("chunks_count", 0)} chunks')
                
        except Exception as e:
            error_msg = f"Actor failed: {str(e)}"
            actor.log.error(error_msg)
            await actor.push_data({
                "status": "error",
                "error": error_msg
            })


async def process_repository(actor: Actor, repo_url: str, input_data: Dict, temp_dir: Path) -> Dict[str, Any]:
    """Process a Git repository using chunkhive CLI"""
    
    # Extract parameters
    output_name = input_data.get('output_name', 'chunks')
    extensions = input_data.get('extensions')
    max_files = input_data.get('max_files')
    
    # Create output path
    output_path = temp_dir / "output"
    output_path.mkdir(exist_ok=True)
    
    # ✅ CORRECT COMMAND: Use the installed CLI command "chunkhive"
    cmd = [
        "chunkhive", "chunk", "repo",
        repo_url,
        "--name", output_name,
        "-o", str(output_path),
        "--stats"
    ]
    
    if extensions:
        cmd.extend(["--extensions", extensions])
    if max_files:
        cmd.extend(["--max-files", str(max_files)])
    
    actor.log.info(f"Running: {' '.join(cmd)}")
    
    try:
        # Execute chunkhive CLI
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            cwd=str(temp_dir),
            timeout=7200,  # 2 hour timeout
            check=True
        )
        
        # Log chunkhive output
        if result.stdout:
            actor.log.info(f"chunkhive output: {result.stdout[:1000]}...")
        if result.stderr:
            actor.log.warning(f"chunkhive stderr: {result.stderr[:500]}...")
        
        # Find output files
        output_data = await collect_output_files(actor, output_path, output_name, repo_url)
        
        # Add processing metadata
        output_data.update({
            "status": "success",
            "repository": repo_url,
            "command": " ".join(cmd),
            "log_snippet": result.stdout[-1000:] if result.stdout else ""
        })
        
        return output_data
        
    except subprocess.TimeoutExpired:
        raise RuntimeError("Processing timed out after 2 hours")
    except subprocess.CalledProcessError as e:
        raise RuntimeError(f"chunkhive failed: {e.stderr[:500]}")
    except Exception as e:
        raise RuntimeError(f"Processing error: {str(e)}")


async def collect_output_files(actor: Actor, output_path: Path, output_name: str, repo_url: str) -> Dict[str, Any]:
    """Collect and process output files from chunkhive"""
    
    result_data = {
        "chunks_count": 0,
        "files_processed": 0,
        "output_files": []
    }
    
    # Look for chunks file
    chunks_file = None
    for pattern in ["*.jsonl", "chunks.jsonl", f"{output_name}.jsonl"]:
        matches = list(output_path.rglob(pattern))
        if matches:
            chunks_file = matches[0]
            break
    
    if not chunks_file:
        # Check if chunks file is in temp_dir root
        for pattern in ["*.jsonl"]:
            matches = list(Path(chunks_file.parent if chunks_file else output_path).glob(pattern))
            if matches:
                chunks_file = matches[0]
                break
    
    if chunks_file and chunks_file.exists():
        actor.log.info(f"Found chunks file: {chunks_file}")
        
        # Count and push chunks
        chunk_count = 0
        with open(chunks_file, 'r', encoding='utf-8') as f:
            for line_num, line in enumerate(f, 1):
                if line.strip():
                    try:
                        chunk_data = json.loads(line)
                        await actor.push_data(chunk_data)
                        chunk_count += 1
                        
                        # Log progress
                        if line_num % 1000 == 0:
                            actor.log.info(f"Processed {line_num} chunks...")
                            
                    except json.JSONDecodeError as e:
                        actor.log.warning(f"Line {line_num}: JSON error: {e}")
        
        result_data["chunks_count"] = chunk_count
        result_data["output_files"].append(str(chunks_file.name))
        
        # Look for stats and metadata files
        base_name = chunks_file.stem.replace('_chunks', '').replace('chunks', '')
        
        stats_file = chunks_file.parent / f"{base_name}_stats.json"
        if not stats_file.exists():
            stats_file = chunks_file.parent / f"{base_name}.stats.json"
        if not stats_file.exists():
            stats_file = chunks_file.parent / "stats.json"
        
        if stats_file.exists():
            with open(stats_file, 'r') as f:
                stats_data = json.load(f)
                result_data["stats"] = stats_data
                result_data["output_files"].append(str(stats_file.name))
        
        metadata_file = chunks_file.parent / f"{base_name}_metadata.json"
        if not metadata_file.exists():
            metadata_file = chunks_file.parent / f"{base_name}.metadata.json"
        if not metadata_file.exists():
            metadata_file = chunks_file.parent / "metadata.json"
        
        if metadata_file.exists():
            with open(metadata_file, 'r') as f:
                metadata = json.load(f)
                result_data["metadata"] = metadata
                result_data["output_files"].append(str(metadata_file.name))
    
    return result_data


if __name__ == '__main__':
    asyncio.run(main())