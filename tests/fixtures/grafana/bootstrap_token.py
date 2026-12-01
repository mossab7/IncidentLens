import json
import os
import sys
import time
import urllib.error
import urllib.request

base = f"http://127.0.0.1:{os.environ.get('GRAFANA_HOST_PORT', '13000')}"
auth = b"admin:grafana-test-only"
headers = {
    "Authorization": "Basic " + __import__("base64").b64encode(auth).decode(),
    "Content-Type": "application/json",
}


def request(path: str, payload: dict[str, object]) -> dict[str, object]:
    req = urllib.request.Request(
        base + path,
        data=json.dumps(payload).encode(),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=3) as response:
        value = json.load(response)
    if not isinstance(value, dict):
        raise RuntimeError("Grafana returned invalid bootstrap data")
    return value


for _ in range(45):
    try:
        with urllib.request.urlopen(base + "/api/health", timeout=2) as response:
            if response.status == 200:
                break
    except (OSError, urllib.error.URLError):
        time.sleep(2)
else:
    raise SystemExit("Grafana did not become ready")

account = request("/api/serviceaccounts", {"name": "incidentlens-e2e", "role": "Viewer"})
account_id = account.get("id")
if not isinstance(account_id, int):
    raise SystemExit("Grafana service account creation failed")
token = request(f"/api/serviceaccounts/{account_id}/tokens", {"name": "incidentlens-e2e-token"})
key = token.get("key")
if not isinstance(key, str) or not key:
    raise SystemExit("Grafana service token creation failed")
with open(sys.argv[1], "w", encoding="utf-8") as env_file:
    env_file.write(f"GRAFANA_TEST_TOKEN={key}\n")
    env_file.write(f"GRAFANA_TEST_CIDR={os.environ.get('GRAFANA_TEST_CIDR', '10.240.0.0/24')}\n")
os.chmod(sys.argv[1], 0o600)
