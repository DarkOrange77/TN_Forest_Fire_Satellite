"""Create config.json on the GitHub runner from stored secrets."""
import json
import os

with open("config.example.json", encoding="utf-8") as file:
    config = json.load(file)

user, password = os.getenv("MOSDAC_USERNAME"), os.getenv("MOSDAC_PASSWORD")
if not user or not password:
    raise SystemExit("MOSDAC secrets are missing.")

config["user_credentials"] = {"username/email": user, "password": password}
config["download_settings"]["skip_user_input"] = True

with open("config.json", "w", encoding="utf-8") as file:
    json.dump(config, file)
