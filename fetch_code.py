import urllib.request
import json
import os

API_URL = "https://api.github.com/repos/AAA2026/VIGIL/git/trees/main?recursive=1"
RAW_BASE_URL = "https://raw.githubusercontent.com/AAA2026/VIGIL/main/"
WORKSPACE = r"s:\GRAD PROJECT\VIGIL"

print("Fetching tree...")
req = urllib.request.Request(API_URL, headers={'User-Agent': 'Mozilla/5.0'})
with urllib.request.urlopen(req) as response:
    tree_data = json.loads(response.read().decode())

def is_text_file(path):
    exts = ('.py', '.ini', '.ps1', '.json', '.md', '.txt', '.js', '.jsx', '.ts', '.tsx', '.css', '.html', '.env.example')
    return any(path.endswith(ext) for ext in exts)

for item in tree_data.get('tree', []):
    if item['type'] == 'blob':
        path = item['path']
        if is_text_file(path) and ("models/" not in path) and ("data/" not in path) and ("node_modules/" not in path):
            # We specifically want backend/, alembic/, and root level config
            if path.startswith("backend/") or path.startswith("alembic/") or '/' not in path:
                print(f"Downloading {path}...")
                file_url = RAW_BASE_URL + path
                local_path = os.path.join(WORKSPACE, path)
                os.makedirs(os.path.dirname(local_path), exist_ok=True)
                
                try:
                    req_file = urllib.request.Request(file_url, headers={'User-Agent': 'Mozilla/5.0'})
                    with urllib.request.urlopen(req_file) as res:
                        with open(local_path, 'wb') as f:
                            f.write(res.read())
                except Exception as e:
                    print(f"Failed to download {path}: {e}")

print("Done downloading text files.")
