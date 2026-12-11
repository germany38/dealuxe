#!/usr/bin/env python3
"""Add conservative, title-based descriptions to Fashion Nova catalog records.

This deliberately does not invent materials, fit, color, price, availability, or
other product claims that are not present in the existing catalog.
"""
import datetime
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "awin"
MIGRATIONS = ROOT / "netlify" / "database" / "migrations"
PREFIX = "fashion-nova-"


def sql(value):
    return "'" + value.replace("'", "''") + "'"


def product_kind(name):
    title = name.casefold()
    groups = (
        (("dress",), "dress"),
        (("jumpsuit", "romper"), "one-piece outfit"),
        (("set",), "coordinated set"),
        (("jeans", "pants", "trousers", "leggings", "shorts", "skirt"), "bottom"),
        (("top", "tee", "shirt", "blouse", "bodysuit", "corset", "tank", "jersey"), "top"),
        (("jacket", "coat", "blazer", "cardigan", "sweater", "hoodie", "shacket"), "layer"),
        (("boots", "shoes", "heels", "sandals", "sneakers", "flats", "slides"), "footwear"),
        (("bag", "purse", "clutch", "wallet", "backpack"), "accessory"),
        (("earring", "necklace", "bracelet", "ring", "jewelry", "anklet"), "jewelry piece"),
        (("sunglasses", "glasses"), "eyewear"),
        (("socks", "stockings", "tights"), "legwear piece"),
        (("bikini", "swimsuit", "swim"), "swimwear piece"),
        (("lingerie", "bra", "panty", "underwear"), "intimates piece"),
        (("pajama", "pj", "robe", "lounge"), "loungewear piece"),
        (("costume",), "costume"),
    )
    for words, kind in groups:
        if any(word in title for word in words):
            return kind
    return "fashion piece"


def generated_description(name):
    kind = product_kind(name)
    article = "an" if kind[0] in "aeiou" and kind != "one-piece outfit" else "a"
    return (
        f"{name} is {article} {kind} from Fashion Nova, identified by its product name. "
        f"{why_text(kind)} Review the retailer's current details, available options, sizing, and return policy before buying."
    )


def why_text(kind):
    return f"Why consider it: it can simplify styling when you want an easy-to-style {kind} for your wardrobe."


def write_shard(path, data):
    content = "{\n" + ",\n".join(
        json.dumps(slug, ensure_ascii=False) + ":" + json.dumps(record, ensure_ascii=False, separators=(",", ":"))
        for slug, record in data.items()
    ) + "\n}\n"
    path.write_text(content, encoding="utf-8")


def main():
    records = []
    changed = 0
    preserved = 0
    for path in sorted(DATA.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        dirty = False
        for slug, record in data.items():
            if not slug.startswith(PREFIX):
                continue
            name = record[0]
            had_description = bool(record[6])
            generated = not had_description or "identified by its product name." in record[6]
            description = generated_description(name) if generated else record[6]
            if record[6] and not generated and "Why consider it:" not in record[6]:
                description = f"{record[6]} {why_text(product_kind(name))}"
            if record[6] != description:
                record[6] = description
                dirty = True
            if not had_description:
                changed += 1
            else:
                preserved += 1
            records.append((slug, description))
        if dirty or any(slug.startswith(PREFIX) for slug in data):
            write_shard(path, data)

    records.sort()
    fingerprint = hashlib.sha256(json.dumps(records, ensure_ascii=False).encode()).hexdigest()[:12]
    existing = list(MIGRATIONS.glob(f"*_fashion_nova_descriptions_{fingerprint}.sql"))
    if not existing:
        stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d%H%M%S")
        path = MIGRATIONS / f"{stamp}_fashion_nova_descriptions_{fingerprint}.sql"
        with path.open("x", encoding="utf-8") as stream:
            stream.write("-- Generated from existing Fashion Nova product names; no affiliate URLs are changed.\n")
            for start in range(0, len(records), 500):
                batch = records[start:start + 500]
                values = ",\n".join(f"({sql(slug)}, {sql(description)})" for slug, description in batch)
                stream.write(
                    "WITH updates(slug, description) AS (VALUES\n"
                    + values
                    + "\n)\nUPDATE awin_catalog_products AS products\n"
                    "SET description = updates.description,\n"
                    "    source_data = CASE WHEN products.source_data IS NULL THEN jsonb_build_object('description', updates.description) "
                    "ELSE jsonb_set(products.source_data, '{description}', to_jsonb(updates.description), true) END\n"
                    "FROM updates\nWHERE products.slug = updates.slug;\n\n"
                )
    print(f"Fashion Nova records: {len(records):,}")
    print(f"Descriptions generated: {changed:,}; existing descriptions preserved: {preserved:,}")
    print(f"Migration fingerprint: {fingerprint}")


if __name__ == "__main__":
    main()
