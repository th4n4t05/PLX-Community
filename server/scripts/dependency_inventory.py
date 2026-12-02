"""Report installed Python package metadata for manual redistribution review.

Read-only, stdlib-only, no network. Metadata is not a legal determination.
Run in the exact tested server image, without instance data or secrets.
"""
import json
from importlib.metadata import distributions


def package_record(dist):
    meta = dist.metadata
    license_text = (meta.get("License") or "").strip()
    return {
        "name": meta["Name"],
        "version": dist.version,
        "license_expression": meta.get("License-Expression"),
        "license_field": license_text if len(license_text) <= 300 else None,
        "long_license_field_present": len(license_text) > 300,
        "license_classifiers": sorted(
            x for x in meta.get_all("Classifier", []) if x.startswith("License ::")
        ),
        "declared_license_files": sorted(meta.get_all("License-File", [])),
        "installed_license_candidates": sorted(
            str(path) for path in (dist.files or [])
            if ".dist-info/" in str(path)
            and any(part.lower().startswith(("license", "licence", "notice", "copying"))
                    for part in str(path).split("/"))
        ),
    }


def main():
    packages = sorted((package_record(dist) for dist in distributions()),
                      key=lambda record: record["name"].casefold())
    if not packages:
        raise RuntimeError("No installed Python distributions")
    print(json.dumps({"scope": "installed Python distribution metadata",
                      "packages": packages}, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
