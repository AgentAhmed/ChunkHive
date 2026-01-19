from pathlib import Path

# Root directory (run script from project root)
ROOT = Path.cwd()

STRUCTURE = {
    "config":{
        "chunking.yaml": None,
        
    },
    "scripts":{
        "__init__.py": None,
        "local_pipeline.py": None,
        "repo_pipeline.py": None,
    },

    "src": {
        
            "chunking": {
                "__init__.py": None,
                "ast_parser.py": None,
                "ts_parser.py": None,
                "hybrid_parser.py": None,
                "schema.py": None,
                "text_parser.py":None,
                "repo_parser.py":None,
            },
            "ingestion": {
                "__init__.py": None,
                "repo_crawler.py": None,
               
            },
            "export": {
                "__init__.py": None,
                "local_exporter.py": None,
                "repo_exporter.py": None,
            },
            
            "metadata": {
                "__init__.py": None,
                "chunk_stats.py": None,
                  "repo_metadata":None,
                  "chunk_metadata.py": None,
            },
            "pipelines": {
                "__init__.py": None,
                
              
            },
           
    }
}


def create_structure(base: Path, tree: dict):
    for name, content in tree.items():
        path = base / name

        if content is None:
            # Create empty file
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch(exist_ok=True)
        else:
            # Create directory
            path.mkdir(parents=True, exist_ok=True)
            if isinstance(content, dict):
                create_structure(path, content)


if __name__ == "__main__":
    print("Creating project structure...")
    create_structure(ROOT, STRUCTURE)
    print("✅ Folder structure created successfully.")
