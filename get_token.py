import os
from google_auth_oauthlib.flow import InstalledAppFlow

os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"
SCOPES = ["https://www.googleapis.com/auth/blogger"]

flow = InstalledAppFlow.from_client_secrets_file("client_secret.json", SCOPES)
flow.redirect_uri = "http://localhost:8080/"
url, _ = flow.authorization_url(access_type="offline", prompt="consent")

print("\n1) Ye link browser mein kholo aur Allow dabao:\n")
print(url)
print("\n2) Phir 'localhost' error page aayega. Uske address bar ka POORA link copy karo.\n")
redirect = input("3) Wo link yahan paste karo aur Enter dabao: ").strip()

flow.fetch_token(authorization_response=redirect)
open("token.json", "w", encoding="utf-8").write(flow.credentials.to_json())
print("\nDONE! token.json ban gayi.")