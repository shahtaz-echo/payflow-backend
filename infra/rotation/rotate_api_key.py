"""Zero-downtime rotation of the payflow -> provider-sim API key.

Same four steps a Secrets Manager rotation Lambda performs:

  1. create  Store a new random key under the AWSPENDING label.
  2. set     Make the server accept it. provider-sim already accepts
             AWSPENDING keys, so we only wait out its cache TTL.
  3. test    Call provider-sim with the pending key. Abort if rejected.
  4. finish  Move AWSCURRENT to the new key. Secrets Manager moves
             AWSPREVIOUS to the old key, which provider-sim keeps accepting,
             so payflow instances still holding the old key don't break.
             They switch over on their next cache refresh, or on a 401.
"""

import os
import secrets
import sys
import time
import uuid

import boto3
import httpx


def log(msg: str) -> None:
    print(f"[rotate] {msg}", flush=True)


def main() -> int:
    secret_id = os.environ.get("SECRET_ID", "provider-sim/api-keys/payflow")
    provider_url = os.environ.get("PROVIDER_URL", "http://provider-sim:8022")
    wait = float(os.environ.get("PROPAGATION_WAIT_SECONDS", "40"))
    sm = boto3.client("secretsmanager")

    stages = sm.describe_secret(SecretId=secret_id)["VersionIdsToStages"]
    current = next(vid for vid, labels in stages.items() if "AWSCURRENT" in labels)

    new = str(uuid.uuid4())
    sm.put_secret_value(
        SecretId=secret_id,
        ClientRequestToken=new,
        SecretString=secrets.token_hex(32),
        VersionStages=["AWSPENDING"],
    )
    log(f"1/4 create: version {new} staged as AWSPENDING")

    log(f"2/4 set: waiting {wait:.0f}s for provider-sim to load the pending key")
    time.sleep(wait)

    pending_key = sm.get_secret_value(SecretId=secret_id, VersionStage="AWSPENDING")
    try:
        resp = httpx.get(
            f"{provider_url}/v1/ping",
            headers={"X-API-Key": pending_key["SecretString"]},
            timeout=5,
        )
        ok = resp.status_code == 200
        detail = str(resp.status_code)
    except httpx.HTTPError as exc:
        ok, detail = False, repr(exc)
    if not ok:
        sm.update_secret_version_stage(
            SecretId=secret_id, VersionStage="AWSPENDING", RemoveFromVersionId=new
        )
        log(f"3/4 test FAILED ({detail}); pending key dropped, current key untouched")
        return 1
    log("3/4 test: provider-sim accepts the pending key")

    sm.update_secret_version_stage(
        SecretId=secret_id,
        VersionStage="AWSCURRENT",
        MoveToVersionId=new,
        RemoveFromVersionId=current,
    )
    sm.update_secret_version_stage(
        SecretId=secret_id, VersionStage="AWSPENDING", RemoveFromVersionId=new
    )
    log("4/4 finish: new key is AWSCURRENT, old key is AWSPREVIOUS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
