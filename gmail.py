import os
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]

def get_gmail_service():
    creds = None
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

def trash_emails_by_sender_name():
    service = get_gmail_service()

    # Prompt user input
    sender_name = input("Enter the sender name / email to delete from inbox: ").strip()
    if not sender_name:
        print("No sender name entered. Exit.")
        return

    # Gmail search syntax: in:inbox from:"sender name"
    query = f'in:inbox from:"{sender_name}"'
    print(f"\nSearching with query: {query}")

    try:
        results = service.users().messages().list(userId="me", q=query).execute()
        messages = results.get("messages", [])

        if not messages:
            print("No matching emails found in inbox.")
            return

        print(f"Found {len(messages)} matching emails.")
        confirm = input("Are you sure you want to move them to Trash? (y/n): ").strip().lower()
        if confirm != "y":
            print("Cancelled. No emails were touched.")
            return

        for msg in messages:
            msg_id = msg["id"]
            service.users().messages().trash(userId="me", id=msg_id).execute()
            print(f"Trashed message {msg_id}")

        print("\nDone! All matched emails moved to Trash.")
    except HttpError as err:
        print(f"Error: {err}")

if __name__ == "__main__":
    trash_emails_by_sender_name()
