#!/usr/bin/env python3
"""
Localizely MCP server — manage translations via the Localizely REST API.

The Localizely public API exposes these operations:
  - localizely_get_status       Get translation completion status per language
  - localizely_download_file    Download translation file (arb, json, xliff, etc.)
  - localizely_upload_file      Upload a translation file to update/add strings
  - localizely_update_key       Update a single translation key
  - localizely_create_branch    Create a new translation branch
  - localizely_delete_branch    Delete a translation branch

Note: The Localizely API does NOT expose individual string CRUD — use upload/download
for bulk management. The project_id can be found on your 'My projects' page.

Auth: set LOCALIZELY_API_TOKEN in environment (or a .env file next to this script).
Docs: https://api.localizely.com/swagger-ui/index.html
"""

import os
import sys

from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

load_dotenv()

api_token = os.environ.get("LOCALIZELY_API_TOKEN")
if not api_token:
    print("ERROR: LOCALIZELY_API_TOKEN is not set.", file=sys.stderr)
    sys.exit(1)

from localizely_mcp.client import LocalizelyClient, LocalizelyError  # noqa: E402

mcp = FastMCP("localizely")
client = LocalizelyClient(api_token=api_token)


def _err(e: LocalizelyError) -> dict:
    return {"error": str(e), "status_code": e.status_code}


# ---------------------------------------------------------------------------
# Translation Status
# ---------------------------------------------------------------------------


@mcp.tool()
def localizely_get_status(project_id: str, branch: str = None) -> dict:
    """
    Get translation status for a Localizely project.

    Returns per-language completion stats: total keys, translated, reviewed, progress %.
    Use this to see what languages still need work.

    Args:
        project_id: The project UUID (find it on the 'My projects' page in Localizely)
        branch: Optional branch name (only needed if branching feature is active)
    """
    try:
        params = {}
        if branch:
            params["branch"] = branch
        return client.get(f"/projects/{project_id}/status", params=params or None)
    except LocalizelyError as e:
        return _err(e)


# ---------------------------------------------------------------------------
# Download
# ---------------------------------------------------------------------------

SUPPORTED_FORMATS = [
    "flutter_arb",
    "json",
    "android_xml",
    "ios_strings",
    "ios_stringsdict",
    "java_properties",
    "rails_yaml",
    "angular_xlf",
    "dotnet_resx",
    "po",
    "pot",
    "csv",
    "xlsx",
]


@mcp.tool()
def localizely_download_file(
    project_id: str,
    file_type: str,
    lang_codes: str = None,
    branch: str = None,
    export_empty_as: str = "empty",
    include_tags: str = None,
    exclude_tags: str = None,
    output_path: str = None,
) -> dict:
    """
    Download translation file(s) for a Localizely project.

    For Flutter/Dart use file_type='flutter_arb'. For iOS use 'ios_strings'.
    For Android use 'android_xml'. For generic use 'json'.

    Args:
        project_id: The project UUID
        file_type: File format — one of: flutter_arb, json, android_xml, ios_strings,
                   ios_stringsdict, java_properties, rails_yaml, angular_xlf,
                   dotnet_resx, po, pot, csv, xlsx
        lang_codes: Comma-separated language codes to download, e.g. "en,es,de".
                    If omitted, all languages are downloaded (returns a zip file).
        branch: Optional branch name
        export_empty_as: How to handle empty translations: "empty" (keep), "main"
                         (use main language value), or "skip" (omit). Default: "empty"
        include_tags: Comma-separated tags to include. If omitted, all keys are included.
        exclude_tags: Comma-separated tags to exclude.
        output_path: Local file path to save the result, e.g. "/tmp/app_es.arb".
                     If omitted, content is returned as a string.
    """
    try:
        if file_type not in SUPPORTED_FORMATS:
            return {
                "error": f"Unsupported file_type '{file_type}'. "
                f"Supported: {', '.join(SUPPORTED_FORMATS)}"
            }

        params: dict = {"type": file_type}
        if lang_codes:
            params["lang_codes"] = lang_codes
        if branch:
            params["branch"] = branch
        if export_empty_as:
            params["export_empty_as"] = export_empty_as
        if include_tags:
            params["include_tags"] = include_tags.split(",")
        if exclude_tags:
            params["exclude_tags"] = exclude_tags.split(",")

        raw = client.get_raw(f"/projects/{project_id}/files/download", params=params)

        if output_path:
            with open(output_path, "wb") as f:
                f.write(raw)
            return {
                "status": "saved",
                "path": output_path,
                "bytes": len(raw),
                "file_type": file_type,
                "lang_codes": lang_codes or "all",
            }
        else:
            try:
                content = raw.decode("utf-8")
            except UnicodeDecodeError:
                return {
                    "error": "Downloaded file is binary (possibly a zip with multiple languages). "
                    "Provide output_path to save it to disk."
                }
            return {
                "status": "ok",
                "content": content,
                "bytes": len(raw),
                "file_type": file_type,
                "lang_codes": lang_codes or "all",
            }
    except LocalizelyError as e:
        return _err(e)


# ---------------------------------------------------------------------------
# Upload
# ---------------------------------------------------------------------------


@mcp.tool()
def localizely_upload_file(
    project_id: str,
    lang_code: str,
    file_path: str,
    branch: str = None,
    overwrite: bool = False,
    reviewed: bool = False,
    tag_added: str = None,
    tag_updated: str = None,
    tag_removed: str = None,
) -> dict:
    """
    Upload a translation file to Localizely.

    Adds new translation keys and optionally overwrites existing values.
    The file format is auto-detected from the extension.

    Args:
        project_id: The project UUID
        lang_code: Language code of the file, e.g. "en", "es", "en_GB"
        file_path: Local path to the file to upload, e.g. "/tmp/app_es.arb"
        branch: Optional branch name to upload into
        overwrite: If True, replace existing translation values
        reviewed: If True, mark uploaded translations as reviewed
        tag_added: Comma-separated tags to apply to newly added translations
        tag_updated: Comma-separated tags to apply to updated translations
        tag_removed: Comma-separated tags to apply to removed translations
    """
    try:
        if not os.path.exists(file_path):
            return {"error": f"File not found: {file_path}"}

        params: dict = {
            "lang_code": lang_code,
            "overwrite": "true" if overwrite else "false",
            "reviewed": "true" if reviewed else "false",
        }
        if branch:
            params["branch"] = branch
        if tag_added:
            params["tag_added"] = tag_added.split(",")
        if tag_updated:
            params["tag_updated"] = tag_updated.split(",")
        if tag_removed:
            params["tag_removed"] = tag_removed.split(",")

        with open(file_path, "rb") as f:
            file_content = f.read()

        files = {"file": (os.path.basename(file_path), file_content)}
        return client.post_multipart(
            f"/projects/{project_id}/files/upload",
            params=params,
            files=files,
        )
    except LocalizelyError as e:
        return _err(e)


# ---------------------------------------------------------------------------
# Single-key update
# ---------------------------------------------------------------------------


@mcp.tool()
def localizely_update_key(
    project_id: str,
    lang_code: str,
    key: str,
    value: str,
    branch: str = None,
    reviewed: bool = False,
    tag_added: str = None,
    tag_updated: str = None,
) -> dict:
    """
    Update a single translation key in Localizely.

    Creates a temporary ARB file with just the one key, uploads it with
    overwrite=True, then deletes the temp file. All other keys are untouched.

    Args:
        project_id: The project UUID
        lang_code: Language code, e.g. "en", "es", "de"
        key: The translation key to update, e.g. "welcomeTitle"
        value: The new translation string
        branch: Optional branch name
        reviewed: If True, mark the translation as reviewed
        tag_added: Comma-separated tags for newly added keys, e.g. "cashback,v2"
        tag_updated: Comma-separated tags for updated keys, e.g. "cashback,v2"
    """
    import json
    import tempfile

    try:
        arb = {"@@locale": lang_code, key: value}
        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".arb",
            prefix=f"localizely_{lang_code}_",
            delete=False,
            encoding="utf-8",
        ) as tmp:
            json.dump(arb, tmp, ensure_ascii=False, indent=2)
            tmp_path = tmp.name

        params: dict = {
            "lang_code": lang_code,
            "overwrite": "true",
            "reviewed": "true" if reviewed else "false",
        }
        if branch:
            params["branch"] = branch
        if tag_added:
            params["tag_added"] = tag_added.split(",")
        if tag_updated:
            params["tag_updated"] = tag_updated.split(",")

        with open(tmp_path, "rb") as f:
            file_content = f.read()

        files = {"file": (os.path.basename(tmp_path), file_content)}
        result = client.post_multipart(
            f"/projects/{project_id}/files/upload",
            params=params,
            files=files,
        )
        return {**result, "key": key, "lang_code": lang_code}
    except LocalizelyError as e:
        return _err(e)
    finally:
        try:
            os.unlink(tmp_path)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Branches
# ---------------------------------------------------------------------------


@mcp.tool()
def localizely_create_branch(
    project_id: str,
    branch: str,
    source_branch: str,
) -> dict:
    """
    Create a new translation branch in a Localizely project.

    Branches let you isolate translation work for a feature or sprint.
    Requires the branching feature to be enabled on the project.

    Args:
        project_id: The project UUID
        branch: Name for the new branch (max 200 chars)
        source_branch: Name of the existing branch to branch from
    """
    try:
        params = {"source_branch": source_branch}
        return client.post(
            f"/projects/{project_id}/branches/{branch}",
            params=params,
        )
    except LocalizelyError as e:
        return _err(e)


@mcp.tool()
def localizely_delete_branch(project_id: str, branch: str) -> dict:
    """
    Delete a translation branch from a Localizely project.

    Args:
        project_id: The project UUID
        branch: Name of the branch to delete
    """
    try:
        return client.delete(f"/projects/{project_id}/branches/{branch}")
    except LocalizelyError as e:
        return _err(e)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
