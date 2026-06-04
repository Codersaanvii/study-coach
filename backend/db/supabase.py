import os
from dotenv import load_dotenv
from supabase import create_client, Client

# Load environment variables
load_dotenv()

supabase_url = os.getenv("SUPABASE_URL")
supabase_key = os.getenv("SUPABASE_SERVICE_KEY")

# Check if the URL is empty or is a placeholder text
if (not supabase_url 
    or "your_supabase" in supabase_url 
    or not supabase_url.startswith("http")):
    print("WARNING: SUPABASE_URL is unconfigured or invalid. Using dummy project URL for local initialization.")
    supabase_url = "https://placeholder-project.supabase.co"

if not supabase_key or "your_supabase" in supabase_key or supabase_key == "placeholder":
    print("WARNING: SUPABASE_SERVICE_KEY is unconfigured. Using placeholder JWT key.")
    # A valid-looking dummy JWT to bypass local client initialization checks
    supabase_key = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJvbGUiOiJzZXJ2aWNlX3JvbGUifQ.dummy-signature"

# Create the Supabase client
supabase: Client = create_client(supabase_url, supabase_key)


