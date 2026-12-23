"""Find a working SQL Server connection to RealEstateDB and write backend/.env for you.

Run (venv active, from the backend folder):
    python setup_db.py              # Windows authentication (default)
    python setup_db.py --sql-login  # asks for a SQL user name and password
    python setup_db.py --server "MYPC\\SQLEXPRESS"   # try this server name first

It tries the installed ODBC drivers (newest first) against the local SQL Server instances, runs a real
SELECT COUNT(*) on dbo.Listing, and on success saves DATA_SOURCE=sqlserver plus the working server and driver.
Your old .env (if any) is kept as .env.bak.
"""
from __future__ import annotations

import getpass
import sys
from pathlib import Path

from data_loader import build_connection_string

BASE = Path(__file__).resolve().parent
DRIVER_PREF = ["ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server",
               "ODBC Driver 13 for SQL Server", "SQL Server Native Client 11.0", "SQL Server"]
DB_NAME = "RealEstateDB"


def order_drivers(found: list[str]) -> list[str]:
    known = [d for d in DRIVER_PREF if d in found]
    return known + sorted(d for d in found if d not in known)


def local_instances() -> list[str]:
    """Instance names registered on this PC (Windows registry). Empty list elsewhere."""
    try:
        import winreg
    except ImportError:
        return []
    names: list[str] = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Microsoft SQL Server\Instance Names\SQL") as k:
            i = 0
            while True:
                try:
                    names.append(winreg.EnumValue(k, i)[0])
                    i += 1
                except OSError:
                    break
    except OSError:
        pass
    return names


def candidate_servers(instances: list[str]) -> list[str]:
    out = ["localhost" if n.upper() == "MSSQLSERVER" else f"localhost\\{n}" for n in instances]
    for extra in ("localhost", "localhost\\SQLEXPRESS", ".\\SQLEXPRESS", "(localdb)\\MSSQLLocalDB"):
        if extra not in out:
            out.append(extra)
    return out


def try_connect(pyodbc_mod, server: str, driver: str, user: str = "", password: str = "") -> int:
    env = {"DB_SERVER": server, "DB_DRIVER": driver, "DB_NAME": DB_NAME, "DB_USER": user, "DB_PASSWORD": password}
    conn = pyodbc_mod.connect(build_connection_string(env), timeout=4)
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM dbo.Listing")
        return int(cur.fetchone()[0])
    finally:
        conn.close()


def find_working(pyodbc_mod, user: str = "", password: str = "", log=print, first_server: str = ""):
    drivers = order_drivers([d for d in pyodbc_mod.drivers() if "SQL Server" in d])
    if not drivers:
        return None, ["No SQL Server ODBC driver is installed. Install 'Microsoft ODBC Driver 18 for SQL Server'."]
    servers = candidate_servers(local_instances())
    if first_server:
        servers = [first_server] + [x for x in servers if x != first_server]
    log(f"Drivers found: {', '.join(drivers)}")
    log(f"Servers to try: {', '.join(servers)}")
    errors: list[str] = []
    for driver in drivers:
        for server in servers:
            log(f"  trying {server}  with  {driver} ...")
            try:
                return (server, driver, try_connect(pyodbc_mod, server, driver, user, password)), errors
            except Exception as e:
                errors.append(f"{server} / {driver}: {str(e).splitlines()[0][:200]}")
    return None, errors


def write_env(server: str, driver: str, user: str = "", password: str = "", base: Path = BASE) -> Path:
    env_path, template = base / ".env", base / ".env.example"
    source = env_path if env_path.exists() else template
    if env_path.exists():
        (base / ".env.bak").write_text(env_path.read_text(encoding="utf-8"), encoding="utf-8")
    values = {"DATA_SOURCE": "sqlserver", "DB_SERVER": server, "DB_NAME": DB_NAME, "DB_DRIVER": driver,
              "DB_USER": user, "DB_PASSWORD": password}
    lines, seen = [], set()
    for line in source.read_text(encoding="utf-8").splitlines():
        key = line.split("=", 1)[0].strip()
        if "=" in line and not line.lstrip().startswith("#") and key in values:
            lines.append(f"{key}={values[key]}")
            seen.add(key)
        else:
            lines.append(line)
    lines += [f"{k}={v}" for k, v in values.items() if k not in seen]
    env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return env_path


def main() -> int:
    try:
        import pyodbc
    except ImportError:
        print("pyodbc is not installed. Run:  python -m pip install -r requirements.txt")
        return 1
    user = password = ""
    if "--sql-login" in sys.argv:
        user = input("SQL user name: ").strip()
        password = getpass.getpass("SQL password: ")
    first = sys.argv[sys.argv.index("--server") + 1] if "--server" in sys.argv[:-1] else ""
    found, errors = find_working(pyodbc, user, password, first_server=first)
    if not found:
        print("\nCould not connect. What went wrong:")
        for e in errors[-6:]:
            print("  -", e)
        print("\nCheck that: the SQL Server service is running; the database is named RealEstateDB and was filled "
              "with RealEstateDB_PartB_Populate4.sql; and try  python setup_db.py --sql-login  if you log in with a SQL user.")
        return 2
    server, driver, count = found
    path = write_env(server, driver, user, password)
    print(f"\nConnected. Server: {server} | Driver: {driver} | dbo.Listing rows: {count}")
    print(f"Saved {path.name} (previous one kept as .env.bak if it existed).")
    print("Now start the backend:  python -m uvicorn main:app --reload --port 8000")
    return 0


if __name__ == "__main__":
    sys.exit(main())
