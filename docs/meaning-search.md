# Search by meaning (hub 1.132.0)

Word search finds a memory only when it shares a word with the search. Search by meaning also finds memories, skills and project files
that are about the same thing in other words ("server restarts" finds "the hub reboots every night"). It runs on the hub itself with a
small local model; nothing is sent to an outside AI service. It is off until an owner turns it on, and word search works exactly as before
whether it is on or off. Code: [`hubstore/meaning.py`](../hubstore/meaning.py), [`static/js/meaning.js`](../static/js/meaning.js); tests:
[`hub_tests/meaning_cases.py`](../hub_tests/meaning_cases.py).

## Turning it on

Settings, Skills and memories, Search by meaning (owners change it; admins and auditors can see it and try a search):

1. **Get the model.** The hub downloads three files of `minishlab/potion-base-8M` (MIT licence, about 30 MB, 256 numbers per text) from
   huggingface.co into `DATA/meaning-model`. This is the only time the hub reaches out for search by meaning, and only on that press.
   A hub that must not reach the internet can have `config.json`, `tokenizer.json` and `model.safetensors` put in that folder by hand
   (or in `AI_MEANING_MODEL_DIR`), then **Use the files in the folder**. The demo hub refuses the download.
2. **Turn on.** The model has to load first; if it doesn't, the setting stays off and the panel says why.
3. The background thread `aihub-meaning` works out vectors for every memory, skill and project file (newest revision), a few seconds at a
   time every 30 seconds. A memory or skill saved since is caught up when it is searched.

The **similarity a hit needs** (0.45 by default, 0.05 to 0.95) decides how close a meaning hit must be. **Try it** shows every hit at or
above 0.05 with its similarity, so the threshold can be judged against the hub's own memories. **Clear the vectors** drops them all; they
are worked out again. `AI_MEANING=0` in the hub's environment turns it off whatever the setting.

## Where it shows

| Where | What changes when it's on |
|---|---|
| `memory_search` (MCP) | Word matches first, as before; then memories found by meaning, each with `match: "meaning"` and `similarity`. |
| `memory_find` (MCP) | Ranks by words and meaning together (reciprocal rank fusion); a memory with no word in common can come back with `score` 0 and a `similarity`. |
| `skill_search` (MCP and portal) | In the best-match order, skills found by meaning follow the word matches. Other orders are unchanged. |
| `brief_me` | Matching memories and skills are ranked by words and meaning; a new **files** section lists project files that may matter (read_file to open one). |
| Portal, Projects search | Since 1.169.0, a **Similar results** section under the word results: memories, skills and files about the same thing in other words that the words did not find, best first, each with how similar it is. Everything shows all three kinds; File contents shows files. The word results are exactly what the words find. |
| Portal, Skills and Memories filters | Since 1.169.0, **Similar skills** or **Similar memories** under the filtered list, as cards like the list's, in the chosen purpose or scope, leaving out what the filter already shows. |

The portal's sections come from `search_similar` (an owner's read, like `search_everything`) and from `search_everything`'s `similar` list
(at most 12, best first). Checkpoint notes have no vectors, so that search has no similar section. Nothing shows while search by meaning is
off or finds nothing above the threshold.

## The model

A model2vec "static" model: each word piece has a stored vector; a text's vector is the average of its pieces' vectors, scaled to length 1.
The hub reads the files itself (no new Python package): `tokenizer.json` with a WordPiece (BERT-style) vocabulary, and the vector table from
`model.safetensors` (F32, F16, BF16 or I8). A model with another kind of tokenizer is refused with a clear message and the hub stays on word
search. The SHA-256 of each file is kept when it is taken and checked every time it loads, so files changed afterwards are refused.

Vectors are kept in the new table `meaning_vectors` as one byte per number (int8), tagged with the model's id and the text's SHA-256, so a
changed memory, skill or file is worked out again and a new model replaces the old vectors. Project files: text files only, at most 8 parts
of about 1,200 characters each per file, skipping `node_modules`, `vendor`, `dist`, `build`, `.git`, virtual environments, minified files,
maps, lock files, SVG and CSV; at most 40,000 file parts per hub.
