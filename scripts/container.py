import os,sys
from pathlib import Path
password=Path("/secrets/db_password").read_text().strip()
os.environ["DATABASE_URL"]="postgresql+psycopg://alphapulse:"+password+"@db/alphapulse"
os.execvp(sys.argv[1],sys.argv[1:])
