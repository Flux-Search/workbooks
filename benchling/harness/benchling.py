"""Send entry.json to Benchling as a new notebook entry, or write the request it would send.

    python3 benchling.py

Live mode needs all four of these in the environment, from a Benchling App:
    BENCHLING_TENANT         the tenant name, as in https://<tenant>.benchling.com
    BENCHLING_CLIENT_ID      the App's client ID
    BENCHLING_CLIENT_SECRET  the App's client secret
    BENCHLING_FOLDER_ID      the folder for the entry (lib_...); the App needs append access to it

It exchanges the client ID and secret for a token at /oauth/token, then calls
POST /api/v3/entry. Without all four it is a dry run: nothing is sent, and benchling.json holds
the request that would have been sent. Either way, benchling.json never contains a credential.
Standard library only.
"""
import base64
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from eval import problems

HERE = Path(__file__).parent
NEEDED = ["BENCHLING_TENANT", "BENCHLING_CLIENT_ID", "BENCHLING_CLIENT_SECRET", "BENCHLING_FOLDER_ID"]


def call(req):
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def main():
    entry = json.loads((HERE / "entry.json").read_text())
    missing = [k for k in NEEDED if not os.environ.get(k)]
    tenant = os.environ.get("BENCHLING_TENANT", "<tenant>")
    url = f"https://{tenant}.benchling.com/api/v3/entry"
    if os.environ.get("BENCHLING_FOLDER_ID"):
        entry["folderId"] = os.environ["BENCHLING_FOLDER_ID"]
    report = {"method": "POST", "url": url, "problems": problems(entry)}

    if missing or report["problems"]:
        report.update(mode="dry-run", not_sent_because=missing or report["problems"], body=entry)
        print(f"DRY RUN: nothing sent to Benchling ({', '.join(report['not_sent_because'])})")
    else:
        basic = base64.b64encode(
            f"{os.environ['BENCHLING_CLIENT_ID']}:{os.environ['BENCHLING_CLIENT_SECRET']}".encode()).decode()
        status, token = call(urllib.request.Request(
            f"https://{tenant}.benchling.com/oauth/token", method="POST",
            data=urllib.parse.urlencode({"grant_type": "client_credentials"}).encode(),
            headers={"Authorization": f"Basic {basic}",
                     "Content-Type": "application/x-www-form-urlencoded"}))
        if status != 200:
            report.update(mode="live", token_status=status, error=token)
        else:
            status, created = call(urllib.request.Request(
                url, method="POST", data=json.dumps(entry).encode(),
                headers={"Authorization": f"Bearer {token['access_token']}",
                         "Content-Type": "application/json"}))
            report.update(mode="live", status=status, id=created.get("id"),
                          displayId=created.get("displayId"), webUrl=created.get("webUrl"),
                          error=None if status == 201 else created)
        print(f"LIVE: Benchling answered {report.get('status', report.get('token_status'))}"
              f" {report.get('webUrl') or ''}")
    (HERE / "benchling.json").write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
