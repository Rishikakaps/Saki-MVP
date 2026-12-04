"""Exercise two native workspace clients through the real email, API and database stack.

This script talks only to the loopback-only test mail server. No user account,
access token or personal email is needed. Start the Compose pilot override first.
"""

import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop.network import API
from desktop.workspace import Workspace
from desktop.domain import commit


def login(role):
    api = API("http://127.0.0.1:8000")
    address = f"{role}-{uuid4().hex[:8]}@example.test"
    api.request("login", "POST", {"email": address})
    with urlopen("http://127.0.0.1:8025/api/v1/messages", timeout=6) as response:
        messages = json.load(response)["messages"]
    ident = next(
        m["ID"] for m in messages if any(x["Address"] == address for x in m["To"])
    )
    with urlopen(
        f"http://127.0.0.1:8025/api/v1/message/{ident}", timeout=6
    ) as response:
        code = re.search(r"\b\d{8}\b", json.load(response)["Text"]).group()
    verified = api.request("verify", "POST", {"email": address, "code": code})
    api.email = address
    api.token = verified["token"]
    return api


def main():
    owner, peer = login("owner"), login("member")
    with TemporaryDirectory() as tmp:
        first = Workspace(Path(tmp) / "owner.sqlite")
        second = Workspace(Path(tmp) / "peer.sqlite")
        try:
            first.fill()
            remote = owner.request("spaces", "POST", {"state": first.state})
            url = "spaces/" + remote["id"]
            first.open(remote["id"], remote)
            first.actor = owner.email
            owner.request(url + "/members", "POST", {"email": peer.email})
            assert remote["id"] in [s["id"] for s in peer.request("spaces")["spaces"]]
            second.open(remote["id"], peer.request(url))
            second.actor = peer.email
            second.fork("TA review")
            with second.edit("Record reviewer's test observation"):
                second.draft["observed"]["example"] = "Reviewed the reference label"
                commit(second.state, second.branch, "Review reference label")
            peer.request(
                url,
                "PUT",
                {"state": second.state, "revision": 1, "reason": "Submit test variant"},
            )
            updated = owner.request(url)
            assert updated["revision"] == 2
            assert updated["state"]["branches"]["main"]["draft"]["observed"] == {}
            first.apply_remote(updated)
            first.adopt("TA review", True)
            owner.request(
                url,
                "PUT",
                {
                    "state": first.state,
                    "revision": 2,
                    "reason": "Owner reviewed and adopted the variant",
                },
            )
            pulled = peer.request(url)
            assert "example" in pulled["state"]["branches"]["main"]["draft"]["observed"]
            assert [e["actor"] for e in owner.request(url + "/audit")][-2:] == [
                peer.email,
                owner.email,
            ]
            try:
                peer.request(url, "PUT", {"state": second.state, "revision": 2})
            except RuntimeError as e:
                assert "newer revision" in str(e)
            else:
                raise AssertionError("Stale peer write unexpectedly succeeded")
        finally:
            first.db.close()
            second.db.close()
    print(
        "Two email accounts signed in, forked, synced, reviewed, and retained immutable history."
    )


if __name__ == "__main__":
    main()
