#!/usr/bin/env python3
"""
🐉 Hayula Agent Dashboard Server
Full-featured dashboard with API endpoints
Run: python3 dashboard_server.py  →  http://localhost:5050
"""
import http.server, json, os, sys, subprocess, yaml, shutil
from pathlib import Path
from urllib.parse import urlparse

INSTALL_DIR = Path.home() / "hayula-agents"
CONFIG_PATH = INSTALL_DIR / "config.yaml"
OUTPUT_DIR = Path.home() / "hayula-output"
PORT = 5050

def read_config():
    if CONFIG_PATH.exists():
        with open(CONFIG_PATH) as f:
            return yaml.safe_load(f) or {}
    return {}

def write_config(cfg):
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(CONFIG_PATH, 'w') as f:
        yaml.dump(cfg, f, default_flow_style=False, allow_unicode=True)
    return True

def shell(cmd, timeout=10):
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
        return {"ok": r.returncode == 0, "stdout": r.stdout, "stderr": r.stderr, "code": r.returncode}
    except subprocess.TimeoutExpired:
        return {"ok": False, "stdout": "", "stderr": "Timeout"}
    except Exception as e:
        return {"ok": False, "stdout": "", "stderr": str(e)}

def check_service(url):
    try:
        import urllib.request
        r = urllib.request.urlopen(url, timeout=2)
        return "online" if r.status == 200 else "error"
    except: return "offline"

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_GET(self):
        path = urlparse(self.path).path
        if path == '/api/config':
            self.json(read_config())
        elif path == '/api/status':
            self.json({
                "agent": "configured" if CONFIG_PATH.exists() else "unconfigured",
                "ollama": check_service("http://localhost:11434"),
                "python": sys.version.split()[0],
                "uptime": shell("uptime -p").get("stdout","").strip()
            })
        elif path == '/api/skills':
            self.json(self.get_skills())
        elif path == '/api/logs':
            logs = []
            if OUTPUT_DIR.exists():
                files = sorted(OUTPUT_DIR.glob("*.txt"), key=os.path.getmtime, reverse=True)[:5]
                logs = [{"name": f.name, "time": os.path.getmtime(f)} for f in files]
            self.json({"logs": logs})
        elif path.startswith('/api/log/'):
            name = path.split('/')[-1]
            file = OUTPUT_DIR / name
            if file.exists():
                self.text(file.read_text(errors='ignore')[-2000:])
            else:
                self.json({"error": "not found"}, 404)
        else:
            # Static file server
            file = INSTALL_DIR / path.lstrip('/')
            if not file.exists() or not file.is_file():
                file = INSTALL_DIR / "index.html"
            if file.exists():
                content = file.read_bytes()
                ext = file.suffix.lower()
                types = {'.html': 'text/html', '.css': 'text/css', '.js': 'application/javascript',
                         '.png': 'image/png', '.jpg': 'image/jpeg', '.svg': 'image/svg+xml'}
                self.send_response(200)
                self.send_header('Content-Type', types.get(ext, 'application/octet-stream'))
                self.send_header('Content-Length', len(content))
                self.send_header('Access-Control-Allow-Origin', '*')
                self.end_headers()
                self.wfile.write(content)
            else:
                self.send_error(404)

    def do_POST(self):
        path = urlparse(self.path).path
        length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(length).decode() if length else '{}'
        data = json.loads(body) if body else {}

        if path == '/api/config':
            write_config(data)
            self.json({"ok": True})
        elif path == '/api/task':
            task = data.get("task", "")
            cmd = f'cd {INSTALL_DIR} && source venv/bin/activate && python hayula_agents.py "{task}"'
            result = shell(cmd, timeout=30)
            self.json(result)
        elif path == '/api/setup':
            # Check if provider in data, save partial config
            if "provider" in data:
                cfg = read_config()
                cfg.setdefault("model", {})["provider"] = data["provider"]
                if "api_key" in data:
                    cfg["model"]["api_key"] = data["api_key"]
                if "model_name" in data:
                    cfg["model"]["model"] = data["model_name"]
                write_config(cfg)
            self.json({"ok": True})
        elif path == '/api/shell':
            cmd = data.get("cmd", "")
            if cmd.startswith("cd ") or "&&" in cmd or "|" in cmd:
                result = shell(f'cd {INSTALL_DIR} && {cmd}', timeout=30)
            else:
                result = shell(cmd, timeout=15)
            self.json(result)
        elif path == '/api/update':
            result = shell(f'cd {INSTALL_DIR} && git pull 2>/dev/null || curl -sfL https://git.hayula.xyz/y7/hayula-agents/raw/branch/main/install.sh | bash', timeout=30)
            self.json(result)
        else:
            self.json({"error": "unknown endpoint"}, 404)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()

    def json(self, data, code=200):
        body = json.dumps(data, ensure_ascii=False, default=str).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', len(body))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(body)

    def text(self, content, code=200):
        body = content.encode()
        self.send_response(code)
        self.send_header('Content-Type', 'text/plain; charset=utf-8')
        self.send_header('Content-Length', len(body))
        self.end_headers()
        self.wfile.write(body)

    def get_skills(self):
        # List available hayula tools
        tools_dir = INSTALL_DIR / "tools"
        all_skills = []
        # Read from config
        cfg = read_config()
        tools_cfg = cfg.get("tools", {})
        for tool, enabled in tools_cfg.items():
            all_skills.append({"name": tool, "enabled": enabled, "source": "config"})
        return all_skills

if __name__ == '__main__':
    print(f"\n  🐉 Hayula Agent Dashboard")
    print(f"  ────────────────────────")
    print(f"  Local:   http://localhost:{PORT}")
    print(f"  Network: http://0.0.0.0:{PORT}")
    print(f"  Stop:    Ctrl+C\n")
    server = http.server.HTTPServer(('0.0.0.0', PORT), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n  Dashboard stopped.\n")
