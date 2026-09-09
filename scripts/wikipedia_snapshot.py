"""Fetch small, explicitly selected Wikipedia revision snapshots into local ignored data.

Existing responses are reused byte-for-byte. New renderings require a new directory.
No article text is sent to a model and no method results enter source selection.
"""

import argparse
import json
import urllib.parse
import urllib.request
from pathlib import Path


def fetch(language, params, destination):
    destination = Path(destination)
    if language not in {"en", "zh"}:
        raise ValueError("Only the selected English and Chinese Wikipedia sites are supported")
    if destination.exists():
        return json.loads(destination.read_text(encoding="utf-8"))
    destination.parent.mkdir(parents=True, exist_ok=True)
    params = {**params, "format": "json", "formatversion": 2}
    url = f"https://{language}.wikipedia.org/w/api.php?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(
        url, headers={"User-Agent": "RAG-Chunk-Evolution/0.1 (research; small revision sample)"}
    )
    with urllib.request.urlopen(request, timeout=45) as response:
        data = response.read()
    result = json.loads(data)
    if "error" in result:
        raise ValueError(result["error"])
    with destination.open("xb") as output:
        output.write(data)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--language", choices=("en", "zh"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--titles", nargs="+")
    group.add_argument("--revisions", type=int, nargs="+")
    parser.add_argument("--before", default="2026-09-08T00:00:00Z")
    parser.add_argument("--metadata-name", default="revisions.json")
    args = parser.parse_args()
    if args.titles:
        for title in args.titles:
            name = urllib.parse.quote(title.replace(" ", "_"), safe="") + "-history.json"
            result = fetch(
                args.language,
                {
                    "action": "query",
                    "prop": "revisions",
                    "titles": title,
                    "redirects": 1,
                    "rvprop": "ids|timestamp|comment|size",
                    "rvlimit": 30,
                    "rvstart": args.before,
                },
                args.output / name,
            )
            for page in result["query"]["pages"]:
                print(
                    json.dumps(
                        {
                            "title": page["title"],
                            "pageid": page.get("pageid"),
                            "history_file": str(args.output / name),
                        },
                        ensure_ascii=False,
                    )
                )
    else:
        if Path(args.metadata_name).name != args.metadata_name or len(args.revisions) > 50:
            raise ValueError("Use a simple metadata filename and at most 50 pinned revisions")
        fetch(
            args.language,
            {
                "action": "query",
                "prop": "revisions",
                "revids": "|".join(map(str, args.revisions)),
                "rvprop": "ids|timestamp|comment|content|contentmodel",
                "rvslots": "main",
            },
            args.output / args.metadata_name,
        )
        for rid in args.revisions:
            result = fetch(
                args.language,
                {
                    "action": "parse",
                    "oldid": rid,
                    "prop": "text",
                    "uselang": args.language,
                    **({"variant": "zh"} if args.language == "zh" else {}),
                },
                args.output / f"{rid}-parse.json",
            )
            print(json.dumps({"title": result["parse"]["title"], "revid": rid}, ensure_ascii=False))


if __name__ == "__main__":
    main()
