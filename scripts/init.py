from pathlib import Path
import os,secrets
for folder in ("/secrets","/data"):
    Path(folder).mkdir(exist_ok=True); os.chown(folder,1000,1000); os.chmod(folder,0o750)
for name in ("db_password","redis_password"):
    p=Path("/secrets")/name
    if not p.exists(): p.write_text(secrets.token_hex(32))
    os.chown(p,1000,1000); os.chmod(p,0o640)
