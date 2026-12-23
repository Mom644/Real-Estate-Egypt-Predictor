"""setup_db.py logic, with a fake pyodbc (no real SQL Server involved)."""
import setup_db


class FakeConn:
    def cursor(self): return self
    def execute(self, q): self.q = q
    def fetchone(self): return (16926,)
    def close(self): pass


class FakePyodbc:
    def __init__(self, ok_server, ok_driver): self.ok = (ok_server, ok_driver)
    def drivers(self): return ["SQL Server", "ODBC Driver 17 for SQL Server", "Microsoft Access Driver"]
    def connect(self, cs, timeout=0):
        if f"SERVER={self.ok[0]};" in cs + ";" and self.ok[1] in cs:
            return FakeConn()
        raise OSError("login timeout\nsecond line")


def test_order_drivers_prefers_newest_and_ignores_non_sql():
    assert setup_db.order_drivers(["SQL Server", "ODBC Driver 17 for SQL Server", "ODBC Driver 18 for SQL Server"])[0] == "ODBC Driver 18 for SQL Server"


def test_candidates_include_registered_instances_first():
    c = setup_db.candidate_servers(["MSSQLSERVER", "SQLEXPRESS"])
    assert c[0] == "localhost" and c[1] == "localhost\\SQLEXPRESS" and len(c) == len(set(c))


def test_finds_working_combo(monkeypatch):
    monkeypatch.setattr(setup_db, "local_instances", lambda: ["SQLEXPRESS"])
    found, _ = setup_db.find_working(FakePyodbc("localhost\\SQLEXPRESS", "ODBC Driver 17"), log=lambda *_: None)
    assert found == ("localhost\\SQLEXPRESS", "ODBC Driver 17 for SQL Server", 16926)


def test_reports_errors_when_nothing_works(monkeypatch):
    monkeypatch.setattr(setup_db, "local_instances", lambda: [])
    found, errors = setup_db.find_working(FakePyodbc("nowhere", "none"), log=lambda *_: None)
    assert found is None and errors and "login timeout" in errors[0] and "second line" not in errors[0]


def test_write_env_updates_keys_keeps_the_rest_and_backs_up(tmp_path):
    (tmp_path / ".env.example").write_text("ALLOWED_ORIGINS=x\nDATA_SOURCE=csv\nDB_SERVER=old\n# DB_NAME=comment\nDB_DRIVER=old\n", encoding="utf-8")
    p = setup_db.write_env("localhost\\SQLEXPRESS", "ODBC Driver 18 for SQL Server", base=tmp_path)
    txt = p.read_text(encoding="utf-8")
    assert "ALLOWED_ORIGINS=x" in txt and "DATA_SOURCE=sqlserver" in txt and "DB_SERVER=localhost\\SQLEXPRESS" in txt
    assert "DB_DRIVER=ODBC Driver 18 for SQL Server" in txt and "DB_NAME=RealEstateDB" in txt and "# DB_NAME=comment" in txt
    setup_db.write_env("s2", "d2", "sa", "pw", base=tmp_path)            # second run backs up the first
    assert "DB_SERVER=localhost\\SQLEXPRESS" in (tmp_path / ".env.bak").read_text(encoding="utf-8")
    assert "DB_USER=sa" in (tmp_path / ".env").read_text(encoding="utf-8")


def test_given_server_is_tried_first(monkeypatch):
    monkeypatch.setattr(setup_db, "local_instances", lambda: ["SQLEXPRESS"])
    tried = []
    found, _ = setup_db.find_working(FakePyodbc("PC\\SQLEXPRESS", "ODBC Driver 17"), log=tried.append, first_server="PC\\SQLEXPRESS")
    assert found[0] == "PC\\SQLEXPRESS" and "PC\\SQLEXPRESS" in tried[2]
