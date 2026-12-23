# Usage: python src/embed_pieces.py [act]     act = labour (default) or constitution
import json
import sys

import numpy as np
from sentence_transformers import SentenceTransformer

import config

act = config.ACTS[config.act_from_command_line(sys.argv)]
pieces_path = act["pieces_path"]
out_path = act["vectors_path"]
model_name = config.EMBED_MODEL_NAME

with open(pieces_path, "r", encoding="utf-8") as f:
    pieces = json.load(f)

texts = []
for p in pieces:
    texts.append(p["text_for_embedding"])

model = SentenceTransformer(model_name)
max_tokens = model.max_seq_length

# Count the pieces that are still too long for the model
too_long = 0
for text in texts:
    if len(model.tokenizer.encode(text)) > max_tokens:
        too_long = too_long + 1
print("Pieces longer than the limit:", too_long)

vectors = model.encode(texts, batch_size=16, normalize_embeddings=True, show_progress_bar=True)
print("Shape:", vectors.shape)

np.save(out_path, vectors)
print("Saved", out_path)