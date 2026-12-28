"""Helpers (a database tables repo) that the X-ray integration tests share.
The tests of X-ray itself live in the gingugu-xray repository."""

FILES = {
    "db/schema.sql": (
        "CREATE TABLE IF NOT EXISTS users (\n"
        "  id INTEGER PRIMARY KEY\n"
        ");\n"
        "CREATE TABLE orders (id INTEGER, user_id INTEGER);\n"
        "CREATE INDEX idx_orders_user ON orders(user_id);\n"
        "CREATE VIRTUAL TABLE docs_fts USING fts5(body);\n"
        "CREATE TABLE legacy_log (id INTEGER);\n"
        "CREATE VIEW active_users AS SELECT * FROM users;\n"
    ),
    "db/migrate_002.sql": (
        "ALTER TABLE legacy_log RENAME TO audit_log;\n"
        "ALTER TABLE orders ADD COLUMN total REAL;\n"
        "DROP TABLE IF EXISTS scratch;\n"
    ),
    "app/repo.py": (
        "import sqlite3\n"
        "from app import db\n"
        "def get(conn, uid):\n"
        '    return conn.execute("SELECT * FROM users WHERE id = ?", (uid,))\n'
        "def orders(conn):\n"
        '    return conn.execute("""\n'
        "        SELECT o.id FROM orders o\n"
        "        JOIN users u ON u.id = o.user_id\n"
        '    """)\n'
        "def log(conn):\n"
        '    conn.execute("INSERT INTO legacy_log (id) VALUES (1)")\n'
        "def bump(conn):\n"
        '    conn.execute("UPDATE orders SET total = 0")\n'
        "def ghost(conn):\n"
        '    conn.execute("DELETE FROM ghost_table")\n'
    ),
    "app/models.py": (
        "class Invoice(Base):\n"
        '    __tablename__ = "invoices"\n'
        'payments = Table("payments", metadata)\n'
    ),
    "alembic/versions/001_init.py": (
        "def upgrade():\n"
        '    op.create_table("shipments")\n'
        "def downgrade():\n"
        '    op.drop_table("shipments")\n'
    ),
    "web/api.ts": (
        'const q = "SELECT id FROM orders WHERE user_id = $1";\n'
        "await db.query(`INSERT INTO audit_log (id) VALUES (1)`);\n"
    ),
    "cmd/main.go": 'package main\nconst q = "SELECT name FROM users"\n',
    "tests/test_repo.py": (
        "def test_x(conn):\n"
        '    conn.execute("SELECT name FROM sqlite_master")\n'
        '    conn.execute("INSERT INTO users (id) VALUES (1)")\n'
    ),
    "README.md": "Run SELECT * FROM users to see them.\n",
    "docs/notes.py": '"""One UPDATE on the existing row, then FROM the start."""\n',
}
