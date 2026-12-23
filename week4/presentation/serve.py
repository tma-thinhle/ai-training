"""Serve the presentation and its public references on localhost."""
import argparse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[2]


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def send_head(self):
        requested = unquote(urlsplit(self.path).path)
        if requested == '/':
            self.send_response(302)
            self.send_header('Location', '/week4/presentation/')
            self.end_headers()
            return None
        path = (ROOT / requested.lstrip('/')).resolve()
        try:
            parts = path.relative_to(ROOT).parts
        except ValueError:
            self.send_error(404)
            return None
        allowed = bool(parts) and not any(p.startswith('.') for p in parts)
        if parts and parts[0] == 'week4':
            allowed = allowed and len(parts) >= 2 and (
                parts[1] in {'presentation', 'reports', 'rag', 'ingestion', 'infra'}
                or (len(parts) == 2 and path.name in {'README.md', 'api.py', 'auth.py', 'accounts.py'})
            )
        else:
            allowed = allowed and requested in {
                '/personal-docs/WEEK4_DATABASE_CRUD_WALKTHROUGH_VI.md',
            }
        allowed = allowed and path.suffix.lower() in {
            '', '.html', '.css', '.js', '.json', '.jsonl', '.md', '.csv', '.py', '.sql',
        }
        if not allowed:
            self.send_error(404)
            return None
        return super().send_head()

    def list_directory(self, path):
        self.send_error(404)
        return None


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8034)
    args = parser.parse_args()
    print(f'Presentation: http://127.0.0.1:{args.port}/week4/presentation/', flush=True)
    ThreadingHTTPServer(('127.0.0.1', args.port), Handler).serve_forever()
