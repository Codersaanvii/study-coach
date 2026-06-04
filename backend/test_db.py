import os
from dotenv import load_dotenv
load_dotenv()

from db.supabase import supabase

print("Testing Supabase connection with URL:", os.getenv("SUPABASE_URL"))

try:
    # Attempt a basic query to the students table
    res = supabase.table("students").select("*", count="exact").limit(1).execute()
    print("🎉 SUCCESS: Supabase connected successfully!")
    print("Student count:", res.count if hasattr(res, 'count') else len(res.data))
except Exception as e:
    print("❌ ERROR: Supabase connection failed!")
    print("Details:", e)
