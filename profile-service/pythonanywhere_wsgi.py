"""PythonAnywhere's WSGI entry for the small registration pilot."""
from pathlib import Path
from registry import create_app

private = Path.home() / '.agmath-registry'
application = create_app(
    private / 'registry.sqlite3',
    (private / 'admin-password').read_text(encoding='utf-8').strip(),
    journal_mode='DELETE',
)
