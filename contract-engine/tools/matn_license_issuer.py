#!/usr/bin/env python3
"""Matn License Issuer — standalone offline Ed25519 license signing & verification CLI.

Runs 100% offline with zero network dependencies and never ships inside client
desktop installers. Uses ONE unified verifying public key embedded in Matn
(``ce.licensing.DEFAULT_PUBLIC_KEY_B64``) across all three editions (``qa``,
``trial``, ``commercial``).

Subcommands:
  - ``check-key``: verify offline that a private key matches the embedded public key
    without ever printing or logging the private key
  - ``keygen``: generate a new Ed25519 keypair saved directly to explicit files
    (never printed to stdout or JSON)
  - ``inspect-request``: verify and inspect an exported ``matn-activation-request`` file
  - ``issue``: sign a device-bound ``.lic`` JSON license (strictly rejects any
    private key that does not match ``DEFAULT_PUBLIC_KEY_B64``)
  - ``verify``: verify a signed ``.lic`` file offline against ``DEFAULT_PUBLIC_KEY_B64``

Note on ``max_devices``: offline desktop installs bind cryptographically to one
device fingerprint (``device_id``). ``max_devices`` is stored in the signed payload
as descriptive metadata only and is not centrally enforced online.
"""
from __future__ import annotations

import argparse
import datetime as dt
import getpass
import json
import os
import pathlib
import sys
from typing import Any

HERE = pathlib.Path(__file__).resolve().parent
ENGINE_CORE = HERE.parent / "core"
if str(ENGINE_CORE) not in sys.path:
    sys.path.insert(0, str(ENGINE_CORE))

from ce import licensing  # noqa: E402


def _load_private_key(*, key_file: str | None, env_var: str | None, prompt: bool) -> str:
    if key_file:
        if key_file == "-":
            val = sys.stdin.read().strip()
        else:
            val = pathlib.Path(key_file).read_text(encoding="utf-8").strip()
        if not val:
            raise ValueError(f"Private key file is empty: {key_file}")
        return val
    if env_var:
        val = os.environ.get(env_var, "").strip()
        if val:
            return val
    fallback = os.environ.get("MATN_ISSUER_PRIVATE_KEY", "").strip()
    if fallback:
        return fallback
    if prompt:
        val = getpass.getpass("Enter Private key (base64): ").strip()
        if val:
            return val
    raise ValueError("Missing private key. Provide --private-key-file, --private-key-env, or --prompt-key.")


def _parse_expiry(
    *,
    days: int | None,
    expires_at: str | None,
    perpetual: bool,
    edition: str,
) -> str | None:
    if sum([days is not None, bool(expires_at), bool(perpetual)]) > 1:
        raise ValueError("Choose at most one of --days, --expires-at, or --perpetual")
    if perpetual:
        return None
    if expires_at:
        raw = expires_at.strip()
        if len(raw) == 10 and raw[4] == "-" and raw[7] == "-":
            parsed = dt.datetime.fromisoformat(f"{raw}T23:59:59+00:00")
        else:
            parsed = dt.datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if days is not None:
        if days <= 0:
            raise ValueError("--days must be a positive integer")
        exp = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=int(days))
        return exp.strftime("%Y-%m-%dT%H:%M:%SZ")
    if edition in ("qa", "trial"):
        exp = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=30)
        return exp.strftime("%Y-%m-%dT%H:%M:%SZ")
    raise ValueError("Commercial issuance requires an explicit --days, --expires-at, or --perpetual flag")


def _atomic_write_text(dest: pathlib.Path, content: str, *, private_mode: bool = False) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f".{dest.name}.tmp.{os.getpid()}")
    tmp.write_text(content, encoding="utf-8")
    if private_mode and os.name == "posix":
        os.chmod(tmp, 0o600)
    tmp.replace(dest)
    if private_mode and os.name == "posix":
        os.chmod(dest, 0o600)


def cmd_check_key(args: argparse.Namespace) -> int:
    priv_b64 = _load_private_key(
        key_file=args.private_key_file,
        env_var=args.private_key_env,
        prompt=args.prompt_key,
    )
    matches, derived_pub = licensing.verify_private_key_matches_embedded(priv_b64)
    out = {
        "matches_embedded_public_key": matches,
        "derived_public_key_b64": derived_pub,
        "embedded_public_key_b64": licensing.DEFAULT_PUBLIC_KEY_B64,
    }
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(f"Matches embedded key: {'YES' if matches else 'NO'}")
        print(f"Derived public key:   {derived_pub}")
        print(f"Embedded public key:  {licensing.DEFAULT_PUBLIC_KEY_B64}")
    return 0 if matches else 2


def cmd_keygen(args: argparse.Namespace) -> int:
    if args.out_dir:
        out_dir = pathlib.Path(args.out_dir)
        priv_path = out_dir / f"{args.prefix}.key"
        pub_path = out_dir / f"{args.prefix}.pub"
    elif args.private_out and args.public_out:
        priv_path = pathlib.Path(args.private_out)
        pub_path = pathlib.Path(args.public_out)
    else:
        raise ValueError("Explicit file output is required: pass --out-dir or both --private-out and --public-out")

    for p in (priv_path, pub_path):
        if p.exists() and not args.force:
            raise ValueError(f"Refusing to overwrite existing key file without --force: {p}")

    priv_b64, pub_b64 = licensing.generate_keypair()
    _atomic_write_text(priv_path, priv_b64 + "\n", private_mode=True)
    _atomic_write_text(pub_path, pub_b64 + "\n", private_mode=False)

    out: dict[str, Any] = {
        "algorithm": "ed25519",
        "public_key_b64": pub_b64,
        "private_key_saved": str(priv_path),
        "public_key_saved": str(pub_path),
        "matches_current_embedded_public_key": pub_b64 == licensing.DEFAULT_PUBLIC_KEY_B64,
    }
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        print(f"Generated Ed25519 keypair.")
        print(f"  Public key:        {pub_b64}")
        print(f"  Public key file:   {pub_path}")
        print(f"  Private key file:  {priv_path} (kept out of stdout/logs)")
        print("  Note: Active Matn builds verify exclusively against DEFAULT_PUBLIC_KEY_B64.")
    return 0


def cmd_inspect_request(args: argparse.Namespace) -> int:
    raw = pathlib.Path(args.request).read_text(encoding="utf-8")
    req = licensing.parse_activation_request(raw)
    if args.json:
        print(json.dumps(req, ensure_ascii=False, indent=2))
    else:
        print(f"Type:             {req.get('type')}")
        print(f"Device code:      {req['device_code']}")
        print(f"Device ID (hex):  {req['device_id']}")
        print(f"Office name:      {req.get('office_name') or '(not set)'}")
        print(f"Platform/Version: {req.get('platform') or '?'} / {req.get('app_version') or '?'}")
        print(f"Created at:       {req.get('created_at') or ''}")
        print("SHA-256 valid:    yes (integrity check only)")
    return 0


def cmd_issue(args: argparse.Namespace) -> int:
    req: dict[str, Any] | None = None
    if args.request:
        req = licensing.parse_activation_request(pathlib.Path(args.request).read_text(encoding="utf-8"))
        device_id = req["device_id"]
    elif args.device_id:
        device_id = licensing.normalize_device_id(args.device_id)
    else:
        raise ValueError("Provide either --request <file.json> or --device-id <64-hex>")

    office_name = str(args.office_name or (req.get("office_name") if req else "") or "").strip()
    if not office_name:
        raise ValueError("Office name is required (--office-name or present inside --request)")

    edition = str(args.edition).strip().lower()
    expires_at = _parse_expiry(
        days=args.days,
        expires_at=args.expires_at,
        perpetual=args.perpetual,
        edition=edition,
    )

    priv_b64 = _load_private_key(
        key_file=args.private_key_file,
        env_var=args.private_key_env,
        prompt=args.prompt_key,
    )
    matches, derived_pub_b64 = licensing.verify_private_key_matches_embedded(priv_b64)
    if not matches:
        raise ValueError(
            "Private key mismatch: derived public key "
            f"({derived_pub_b64}) does not match Matn embedded DEFAULT_PUBLIC_KEY_B64 "
            f"({licensing.DEFAULT_PUBLIC_KEY_B64}). No license file was created."
        )

    token = licensing.issue_license(
        priv_b64,
        device_id=device_id,
        office_name=office_name,
        edition=edition,
        max_devices=args.max_devices,
        expires_at=expires_at,
        license_id=args.license_id,
        require_embedded_key=True,
    )

    # Always verify the signed token against Matn's embedded verifying key before saving.
    verified = licensing.verify_license_token(
        token,
        current_device_id=device_id,
        public_key_b64=licensing.DEFAULT_PUBLIC_KEY_B64,
    )
    if not verified["licensed"]:
        raise RuntimeError(f"Verification against embedded key failed: {verified['error']}")

    if args.out:
        out_path = pathlib.Path(args.out)
        _atomic_write_text(out_path, token + "\n")
    else:
        print(token)

    summary = {
        "ok": True,
        "out": str(args.out) if args.out else "stdout",
        "license_id": verified["license_id"],
        "device_code": verified["device_code"],
        "device_id": device_id,
        "office_name": verified["office_name"],
        "edition": verified["edition"],
        "expires_at": verified["expires_at"],
        "max_devices": verified["max_devices"],
        "max_devices_note": "Descriptive metadata only; offline installs enforce cryptographic binding per device_id.",
        "verifying_public_key_b64": licensing.DEFAULT_PUBLIC_KEY_B64,
    }
    if args.json:
        if not args.out:
            sys.stderr.write(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
        else:
            print(json.dumps(summary, ensure_ascii=False, indent=2))
    elif args.out:
        print(f"Issued & verified ({edition}) license: {args.out}")
        print(f"  License ID:  {summary['license_id']}")
        print(f"  Device:      {summary['device_code']} ({device_id})")
        print(f"  Expires at:  {summary['expires_at'] or 'perpetual'}")
        print(f"  Public key:  {licensing.DEFAULT_PUBLIC_KEY_B64}")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    raw = pathlib.Path(args.license).read_text(encoding="utf-8")
    envelope = json.loads(raw)
    payload = envelope.get("payload") if isinstance(envelope, dict) else None
    if not isinstance(payload, dict):
        raise ValueError("Invalid license envelope payload")

    if args.request:
        req = licensing.parse_activation_request(pathlib.Path(args.request).read_text(encoding="utf-8"))
        target_dev = req["device_id"]
        device_checked = True
    elif args.device_id:
        target_dev = licensing.normalize_device_id(args.device_id)
        device_checked = True
    else:
        target_dev = str(payload.get("device_id") or "")
        device_checked = False

    info = licensing.verify_license_token(
        raw,
        current_device_id=target_dev,
        public_key_b64=licensing.DEFAULT_PUBLIC_KEY_B64,
    )
    info["device_binding_checked"] = device_checked
    if args.json:
        print(json.dumps(info, ensure_ascii=False, indent=2))
    else:
        print(f"Valid:       {info['licensed']} (status={info['status']})")
        print(f"Edition:     {info.get('edition')}")
        print(f"License ID:  {info.get('license_id')}")
        print(f"Office:      {info.get('office_name')}")
        print(f"Device:      {info.get('device_code')} ({target_dev})")
        print(f"Expires at:  {info.get('expires_at') or 'perpetual'}")
        if not device_checked:
            print("Note:        Signature valid; pass --request or --device-id to verify machine binding.")
        if info.get("error"):
            print(f"Error:       {info['error']}")
    return 0 if info["licensed"] else 2


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Matn Offline Ed25519 License Issuer")
    sub = p.add_subparsers(dest="command", required=True)

    ck = sub.add_parser("check-key", help="Check whether a private key matches Matn's embedded DEFAULT_PUBLIC_KEY_B64")
    ck.add_argument("--private-key-file", help="Path to base64 Ed25519 private key file (or '-' for stdin)")
    ck.add_argument("--private-key-env", default="MATN_ISSUER_PRIVATE_KEY", help="Env var holding base64 private key")
    ck.add_argument("--prompt-key", action="store_true", help="Prompt interactively via getpass if no key file/env")
    ck.add_argument("--json", action="store_true", help="Emit JSON summary (never prints private key)")
    ck.set_defaults(func=cmd_check_key)

    kg = sub.add_parser("keygen", help="Generate an offline Ed25519 keypair saved directly to files")
    kg.add_argument("--out-dir", help="Directory where <prefix>.key and <prefix>.pub will be written")
    kg.add_argument("--prefix", default="matn_signing", help="Filename prefix when using --out-dir (default: matn_signing)")
    kg.add_argument("--private-out", help="Explicit output path for private key (chmod 0600 on POSIX)")
    kg.add_argument("--public-out", help="Explicit output path for public verifying key")
    kg.add_argument("--force", action="store_true", help="Overwrite existing key files")
    kg.add_argument("--json", action="store_true", help="Emit JSON metadata (never prints private key)")
    kg.set_defaults(func=cmd_keygen)

    ir = sub.add_parser("inspect-request", help="Verify and display an exported activation request (.json)")
    ir.add_argument("--request", required=True, help="Path to matn-activation-request-*.json")
    ir.add_argument("--json", action="store_true", help="Emit JSON output")
    ir.set_defaults(func=cmd_inspect_request)

    iss = sub.add_parser("issue", help="Sign an offline device-bound .lic JSON file using the vendor private key")
    src = iss.add_mutually_exclusive_group(required=True)
    src.add_argument("--request", help="Path to matn-activation-request-*.json exported from Matn Settings")
    src.add_argument("--device-id", help="Full 64-hex device_id (truncated MATN-XXXX codes are rejected)")
    iss.add_argument("--private-key-file", help="Path to base64 Ed25519 private key file (or '-' for stdin)")
    iss.add_argument("--private-key-env", default="MATN_ISSUER_PRIVATE_KEY", help="Env var holding base64 private key")
    iss.add_argument("--prompt-key", action="store_true", help="Prompt interactively via getpass if no key file/env")
    iss.add_argument("--office-name", help="Licensed office name (defaults to office_name from --request)")
    iss.add_argument(
        "--edition",
        required=True,
        choices=list(licensing.LICENSE_EDITIONS),
        help="License edition chosen by issuer (qa / trial / commercial)",
    )
    iss.add_argument("--days", type=int, help="Validity duration in days (default: 30 for qa/trial)")
    iss.add_argument("--expires-at", help="Explicit UTC date/timestamp (YYYY-MM-DD or ISO-8601)")
    iss.add_argument("--perpetual", action="store_true", help="Issue non-expiring license (requires explicit flag)")
    iss.add_argument("--max-devices", type=int, default=1, help="Informational device count metadata (not enforced)")
    iss.add_argument("--license-id", help="Optional explicit license identifier")
    iss.add_argument("--out", help="Output .lic file path (writes stdout if omitted)")
    iss.add_argument("--json", action="store_true", help="Emit JSON summary")
    iss.set_defaults(func=cmd_issue)

    vf = sub.add_parser("verify", help="Verify a signed .lic file offline against Matn's embedded public key")
    vf.add_argument("--license", required=True, help="Path to signed .lic/.json file")
    vf.add_argument("--request", help="Optional activation request file to verify machine binding")
    vf.add_argument("--device-id", help="Optional 64-hex device_id to verify machine binding")
    vf.add_argument("--json", action="store_true", help="Emit JSON output")
    vf.set_defaults(func=cmd_verify)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
