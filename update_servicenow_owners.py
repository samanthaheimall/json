import argparse
import json
import os
import sys
from typing import Dict, List

import requests
from requests.auth import HTTPBasicAuth


def load_json(path: str) -> Dict:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def collect_sys_ids(data: Dict) -> List[str]:
    sys_ids = []
    for rg in data.get("rg_relationships", []):
        if rg.get("child_sys_id"):
            sys_ids.append(rg["child_sys_id"])
        for child in rg.get("child_relationships", []):
            if child.get("child.sys_id"):
                sys_ids.append(child["child.sys_id"])
    return sys_ids


def update_servicenow_record(
    instance: str,
    table: str,
    sys_id: str,
    payload: Dict,
    auth: HTTPBasicAuth,
    headers: Dict,
    dry_run: bool = False,
) -> Dict:
    url = f"https://{instance}.service-now.com/api/now/table/{table}/{sys_id}"
    if dry_run:
        return {"url": url, "payload": payload, "status": "dry-run"}

    response = requests.patch(url, auth=auth, headers=headers, json=payload, timeout=30)
    response.raise_for_status()
    return response.json()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Update ServiceNow Application Owner and Technical Owner from a JSON file.",
    )
    parser.add_argument("--input", default="samplejsonfile", help="Path to the JSON source file.")
    parser.add_argument(
        "--instance",
        default=os.environ.get("SN_INSTANCE"),
        help="ServiceNow instance name (e.g. dev12345). Can also be set via SN_INSTANCE.",
    )
    parser.add_argument(
        "--user",
        default=os.environ.get("SN_USER"),
        help="ServiceNow username. Can also be set via SN_USER.",
    )
    parser.add_argument(
        "--password",
        default=os.environ.get("SN_PASS"),
        help="ServiceNow password. Can also be set via SN_PASS.",
    )
    parser.add_argument(
        "--table",
        default=os.environ.get("SN_TABLE", "cmdb_ci_cloud_resource_list"),
        help="ServiceNow table name. Default: cmdb_ci_cloud_resource_list.",
    )
    parser.add_argument(
        "--app-field",
        default=os.environ.get("SN_OWNER_FIELD_APP", "u_application_owner"),
        help="ServiceNow field name for application owner.",
    )
    parser.add_argument(
        "--tech-field",
        default=os.environ.get("SN_OWNER_FIELD_TECH", "u_technical_owner"),
        help="ServiceNow field name for technical owner.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the updates without calling ServiceNow.",
    )
    args = parser.parse_args()

    if not args.instance or not args.user or not args.password:
        print("ERROR: ServiceNow instance, user, and password are required.")
        print("Set SN_INSTANCE, SN_USER, SN_PASS or pass --instance, --user, --password.")
        return 1

    data = load_json(args.input)
    sys_ids = collect_sys_ids(data)
    if not sys_ids:
        print("No sys_id values found in the JSON input.")
        return 1

    app_owner = data.get("system_owner")
    tech_owner = data.get("secondary_system_owner")
    if not app_owner and not tech_owner:
        print("No owner values found in JSON. Provide 'system_owner' and/or 'secondary_system_owner'.")
        return 1

    payload = {}
    if app_owner:
        payload[args.app_field] = app_owner
    if tech_owner:
        payload[args.tech_field] = tech_owner

    if not payload:
        print("Nothing to update: both owner fields are missing.")
        return 1

    auth = HTTPBasicAuth(args.user, args.password)
    headers = {"Accept": "application/json", "Content-Type": "application/json"}

    results = []
    for sys_id in sys_ids:
        try:
            result = update_servicenow_record(
                instance=args.instance,
                table=args.table,
                sys_id=sys_id,
                payload=payload,
                auth=auth,
                headers=headers,
                dry_run=args.dry_run,
            )
            results.append({"sys_id": sys_id, "status": "success", "result": result})
            print(f"Updated {sys_id}")
        except requests.HTTPError as exc:
            print(f"ERROR updating {sys_id}: {exc.response.status_code} {exc.response.text}")
            results.append({"sys_id": sys_id, "status": "error", "error": str(exc)})
        except Exception as exc:
            print(f"ERROR updating {sys_id}: {exc}")
            results.append({"sys_id": sys_id, "status": "error", "error": str(exc)})

    if args.dry_run:
        print("Dry run summary:")
        for item in results:
            print(item)
    else:
        print("Update complete.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
