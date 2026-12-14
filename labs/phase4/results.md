# Phase 4 results (2026-12-13)

Tools: `llama-tokenize` and `llama-completion` from llama.cpp v1.1.1, the vocab-only test files in
`~/src/llama.cpp/models/ggml-vocab-*.gguf`, and `gguf_vocab.py` (reads a GGUF header with no libraries).
Scripts: `count.sh` (token counts), `templates.sh` (chat template test). Samples in `samples/`.

## Tokenizers compared (from the GGUF headers)

| Vocab | Type in GGUF | Tokens | Merges | Used by |
|---|---|---|---|---|
| gpt-2 | gpt2 (byte-level BPE) | 50,257 | 50,000 | GPT-2, 2019 |
| llama-spm | llama (SentencePiece) | 32,000 | none | Llama 2 |
| llama-bpe | gpt2 (byte-level BPE) | 128,256 | 280,147 | Llama 3.x, our 1B model |
| qwen35 | gpt2 (byte-level BPE) | 151,936 | 151,387 | llama.cpp test vocab named qwen35. **Not** the real Qwen3.5 vocab (see note) |
| gemma-4 | gemma4 (BPE) | 262,144 | 514,906 | Gemma 4 |

SentencePiece (llama-spm) has scores and no merge list. Byte-level BPE has a merge list: it starts
from bytes and applies the merges in order, so any text, even emoji, can be encoded.

Checked in Phase 7X (2026-12-13): the real Qwen3.5-4B GGUF has 248,320 tokens and 247,587 merges.
The `qwen35` test file has the older 151,936-token list, so the qwen35 column below measures that
older vocab, not Qwen3.5's.

## Token counts (no BOS)

```
sample     bytes     gpt-2 llama-spm llama-bpe    qwen35   gemma-4
emoji         87        27        34        27        24        20
english      175        38        39        37        37        38
german       184        65        53        46        46        40
japanese     266       107        95        63        59        49
numbers       77        37        73        41        71        72
python       297       110        91        72        72        88
sql          248        98        99        71        77        97
```

- English costs about the same everywhere (37 to 39 tokens, about 4.6 bytes per token).
- Other languages gain most from a big vocab: Japanese goes from 107 tokens (GPT-2) to 49 (Gemma 4),
  German from 65 to 40. The same context window holds about twice as much Japanese text.
- Code and SQL: Llama 3 and Qwen are best (71 to 77). Gemma 4 is close to GPT-2 here.
- Numbers: Llama 3 splits digits into groups of up to 3 ('100' '000' '000' '0'). Gemma 4, Llama 2
  and Qwen use one token per digit, so numbers cost about twice as much.
- A word split is not a word meaning: 'Sprachmodelle' is 'Spr' 'ach' 'model' 'le' in Llama 3.

## Special tokens

`<|eot_id|>` is one token (128009) when parsed as special, the default. With `--no-parse-special`
the same text is 7 normal tokens: '<' '|' 'e' 'ot' '_id' '|' '>'. A chat server must parse special
tokens in the template, but not in user text, or a user could end the turn or fake a role.

## Chat template test (Llama 3.2 1B Instruct, greedy)

| Prompt | Tokens | Output |
|---|---|---|
| 1 correct Llama 3 template | 23 | "A spider has eight legs." |
| 2 wrong template (ChatML) | 35 | "Eight." The ChatML markers are not special in this vocab, so they become normal text |
| 3 no template | 14 | " Spiders have eight legs." (starts with a space: it continues the text) |
| 4 no assistant header after the user turn | 19 | Ends at once with no text |
| 5 assistant turn prefilled with "Arrr, matey!" | 29 | Ignores the pirate start, answers normally |
| 6 open request, correct template | | A structured list in assistant style |
| 7 open request, no template | | Continues the sentence (" You can use it to:"), then a short, chatty list |

The simple question was too easy to break the model: it answered in 4 of 5 cases. The clear failures
are a missing assistant header (the model has no cue that it is its turn), and plain completion style
when there is no template. Servers apply the template stored in the GGUF (tokenizer.chat_template).
