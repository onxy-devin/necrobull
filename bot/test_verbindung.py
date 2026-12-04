import os
from datetime import datetime, timezone
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()
db = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])

db.table("marktdaten").insert({
    "zeit": datetime.now(timezone.utc).isoformat(),
    "symbol": "TEST",
    "preis": 1.0,
    "quelle": "test",
    "erfasst_von": os.environ.get("USER", "unbekannt"),
}).execute()

print(db.table("marktdaten").select("*").limit(5).execute().data)
