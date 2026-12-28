"""Agent identity: keys, short-lived signed tokens, permissions and an audit log.

Each identity has its own key pair. To prove who it is, it signs a token with the private
key. Whoever receives the token checks it with the public key, then checks the register.
"""
import json
import os
import time
import uuid
from pathlib import Path

import jwt
import yaml
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

HERE = Path(__file__).resolve().parent
REGISTER = {name: spec for name, spec in yaml.safe_load((HERE / "register.yml").read_text()).items()
            if not name.startswith(".")}
TOOLS = "netops-tools"  # the audience of a token meant for the device tools
TTL = 900  # seconds. A stolen token is useless after this


class Refused(PermissionError):
    pass


def keys_dir() -> Path:
    return Path(os.environ.get("NETOPS_KEYS", HERE / "keys"))


def audit_file() -> Path:
    return Path(os.environ.get("NETOPS_AUDIT", HERE.parent / "runs" / "audit.jsonl"))


def has_key(name: str) -> bool:
    return (keys_dir() / f"{name}.key").exists()


def create_key(name: str) -> None:
    """New key pair. Tokens signed with an earlier key stop working."""
    key = Ed25519PrivateKey.generate()
    keys_dir().mkdir(parents=True, exist_ok=True)
    private = keys_dir() / f"{name}.key"
    private.touch(mode=0o600)
    private.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                          serialization.NoEncryption()))
    (keys_dir() / f"{name}.pub").write_bytes(key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))


def setup() -> list[str]:
    """Give every identity in the register a key, keeping those that exist."""
    new = [name for name in REGISTER if not has_key(name)]
    for name in new:
        create_key(name)
    return new


def disabled() -> set[str]:
    file = keys_dir() / "disabled.json"
    return set(json.loads(file.read_text())) if file.exists() else set()


def set_disabled(name: str, off: bool) -> None:
    keys_dir().mkdir(parents=True, exist_ok=True)
    names = disabled() | {name} if off else disabled() - {name}
    (keys_dir() / "disabled.json").write_text(json.dumps(sorted(names)))


def _usable(name) -> None:
    if not isinstance(name, str) or name not in REGISTER:
        raise Refused(f"{name!r} is not in the register")
    if name in disabled():
        raise Refused(f"{name} is disabled")
    if not has_key(name):
        raise Refused(f"{name} has no key. Run: python -m step6_identity.admin setup")


def issue(name: str, audience: str = TOOLS, hop: int = 0, ttl: int = TTL) -> str:
    """A token saying 'I am <name>', good for one service and for a short time."""
    _usable(name)
    now = int(time.time())
    claims = {"sub": name, "aud": audience, "iat": now, "exp": now + ttl, "jti": str(uuid.uuid4()), "hop": hop}
    return jwt.encode(claims, (keys_dir() / f"{name}.key").read_bytes(), algorithm="EdDSA")


def verify(token: str, audience: str = TOOLS) -> dict:
    """The claims of a genuine token. Anything else is refused."""
    if not token:
        raise Refused("no identity token")
    try:
        name = jwt.decode(token, options={"verify_signature": False})["sub"]  # only to pick the key
    except (jwt.PyJWTError, KeyError):
        raise Refused("that is not a token") from None
    _usable(name)
    try:
        claims = jwt.decode(token, (keys_dir() / f"{name}.pub").read_bytes(), algorithms=["EdDSA"],
                            audience=audience, options={"require": ["sub", "aud", "iat", "exp", "jti"]})
    except jwt.ExpiredSignatureError:
        raise Refused(f"the token of {name} has expired") from None
    except jwt.InvalidAudienceError:
        raise Refused("the token was made for a different service") from None
    except jwt.PyJWTError:
        raise Refused(f"the signature does not match the key of {name}") from None
    if claims["exp"] - claims["iat"] > TTL:
        raise Refused("the token lives longer than allowed")
    return claims


def authorize(claims: dict, tool: str, device: str | None = None, commands: list[str] = ()) -> None:
    """Being known is not enough: may this identity do this?"""
    name = claims["sub"]
    spec = REGISTER[name]
    if tool not in spec.get("tools", []):
        raise Refused(f"{name} may not use {tool}")
    if device is not None and device not in spec["devices"]:
        raise Refused(f"{name} may not access {device}")
    if not spec.get("read_config") and any("running-config" in c for c in commands):
        raise Refused(f"{name} may not read device configuration")


def record(agent: str, action: str, decision: str, **detail) -> None:
    audit_file().parent.mkdir(parents=True, exist_ok=True)
    with audit_file().open("a") as out:
        out.write(json.dumps({"time": time.strftime("%H:%M:%S"), "agent": agent, "action": action,
                              "decision": decision, **detail}) + "\n")


def entries() -> list[dict]:
    return [json.loads(line) for line in audit_file().read_text().splitlines()] if audit_file().exists() else []


def line(entry: dict) -> str:
    detail = " ".join(filter(None, [entry.get("device"), "; ".join(entry.get("commands") or [])]))
    why = f"  ({entry['reason']})" if entry.get("reason") else ""
    return f"{entry['time']}  {entry['decision']:5}  {entry['agent']:22} {entry['action']} {detail}{why}".rstrip()
