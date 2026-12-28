> Important: **Do NOT use password / IMAP login with plain password**. Google blocks this now. Use **Gmail API + OAuth** (official, safe way).
> This script moves junk to Trash first (recoverable). `trash()` is safer than permanent `delete()`.

## Step 1: Prepare Google Cloud credentials
1. Go to [https://console.cloud.google.com/](https://console.cloud.google.com/)
2. Create a new project → in Search box **Gmail API** → marketplace show gmail api-> Enable it
3. Go to **APIs & Services → OAuth consent screen**
   - User type: **External**
   - Add your Gmail account as a **Test user**
   - Add scope: `[https://www.googleapis.com/auth/gmail.modify](https://www.googleapis.com/auth/gmail.modify)`
4. Go to **Credentials → Create Credentials → OAuth client ID**
   - Application type: **Desktop app**
5. Download JSON file → rename it `credentials.json` and put it in the same folder as your Python script
client id :  xxxxxx
password : xxxxxx

## Step 2: Install dependencies
```bash
pip install google-api-python-client google-auth-httplib2 google-auth-oauthlib
```

## Step 3: Full Python script
```python
import os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

# Scope: modify mail (read, trash)
SCOPES = ["[https://www.googleapis.com/auth/gmail.modify](https://www.googleapis.com/auth/gmail.modify)"]

def get_gmail_service():
    creds = None
    # token.json stores your access token after first login
    if os.path.exists("token.json"):
        creds = Credentials.from_authorized_user_file("token.json", SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file("credentials.json", SCOPES)
            creds = flow.run_local_server(port=0)
        with open("token.json", "w") as token:
            token.write(creds.to_json())
    return build("gmail", "v1", credentials=creds)

def trash_junk_in_inbox():
    service = get_gmail_service()
    # Search query: INBOX + junk / promotions / social
    # You can change the query: "is:spam" for spam folder, "category:promotions" etc
    query = "in:inbox (category:promotions OR category:social OR category:updates)"

    try:
        results = service.users().messages().list(userId="me", q=query).execute()
        messages = results.get("messages", [])

        if not messages:
            print("No junk mail found in inbox.")
            return

        print(f"Found {len(messages)} junk emails. Moving to Trash...")
        for msg in messages:
            msg_id = msg["id"]
            service.users().messages().trash(userId="me", id=msg_id).execute()
            print(f"Trashed message {msg_id}")

        print("Done! All matched emails are moved to Trash.")
    except HttpError as err:
        print(f"Error: {err}")

if __name__ == "__main__":
    trash_junk_in_inbox()
```

## Step 4: Run it
```bash
python gmail_clean.py
```
- First run: a browser window pops up, log into your Gmail and allow the app
- It saves `token.json` so next runs do not need login again
- Emails go to **Trash**, Gmail auto-deletes trash after 30 days

## Adjust the search query
Change the `query` string to match what you want:
- `in:inbox is:spam` → spam that somehow landed in inbox
- `in:inbox category:promotions` → only promotional emails
- `in:inbox older_than:7d` → inbox emails older than 7 days
- `is:spam` → clean the Spam folder itself

## If you want PERMANENT delete (⚠️ cannot undo)
Replace
```python
service.users().messages().trash(userId="me", id=msg_id).execute()
```
with
```python
service.users().messages().delete(userId="me", id=msg_id).execute()
```
Google warns this is irreversible.

