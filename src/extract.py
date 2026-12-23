# Usage: python src/extract.py [act]     act = labour (default) or constitution
import json
import sys

import pymupdf

import config

act = config.ACTS[config.act_from_command_line(sys.argv)]
pdf_path = act["pdf_path"]
json_path = act["raw_json"]
txt_path = act["raw_txt"]

# Open the PDF
doc = pymupdf.open(pdf_path)
total_pages = len(doc)
print("Total pages:", total_pages)

# Read each page and keep its number with its text
pages = []
for page_index in range(total_pages):
    page = doc[page_index]
    text = page.get_text()
    page_number = page_index + 1
    pages.append({"page": page_number, "text": text})

doc.close()

# Save as JSON (for the next scripts)
with open(json_path, "w", encoding="utf-8") as f:
    json.dump(pages, f, ensure_ascii=False, indent=2)

# Save as plain text (for you to read)
with open(txt_path, "w", encoding="utf-8") as f:
    for p in pages:
        f.write("===== PAGE " + str(p["page"]) + " =====\n")
        f.write(p["text"])
        f.write("\n")

print("Saved", len(pages), "pages")
print("Words on page 1:", len(pages[0]["text"].split()))