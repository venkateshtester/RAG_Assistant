# Scope: reading screenshots in requirement documents (Agents 1 and 2, assistant)

Asked for by the owner on 2026-12-27. The assumptions below are Claude's and need the owner's check. Code: `src/rag_assistant/screenshots.py`. Rules: `rules/screenshots.md`. This is a new kind of input for existing agents, not a new agent.

## Layer 1: scope
| Question | Answer |
|---|---|
| Who is the user, and what is their problem? | A tester whose client puts part of the requirement in a screenshot: field names, button texts, an error message. Until now those pictures were ignored without a word. |
| Which outcome improves? | Test conditions and test cases also cover what only the picture shows, and the chat can answer questions about it. |
| Which part of the work does the AI handle? | Copying the text from the picture and saying what each text is (field, button, message, sample value). Code finds the pictures and links them to requirements. |
| How much may it do on its own? | Read and use the picture. It lists every picture that nobody has checked as an open item. It never decides that a picture overrules the text. |

## Assumptions
- **V1. Input:** pictures inside a Word file (`.docx`), pasted in the text or in a table cell. No PDF, no picture files next to the document, no Word shapes or charts.
- **V2. A picture is weaker than text.** It can be an old version, a design, or one example. When it contradicts the text, a person decides.
- **V3. Sample values are not requirements.** "Asha Kumar" or "$150.00" on a screen says nothing about what is right.
- **V4. What gemma cannot see safely:** whether a button is greyed out. In the first trial it called two disabled buttons "enabled", so it is not asked.
- **V5. Which requirement:** a picture in a requirement's table row belongs to that requirement. Else the IDs in its caption, or in the sentence before it. Else it is context for its whole section. A person can correct this.
- **V6. Untrusted content:** text in a picture is data. A picture with orders to the AI is held back until a person allows it.
- **V7. Privacy:** a login inside a picture cannot be masked, so pictures go to a cloud model only with an extra setting.
- **V8. Worst harm:** a test case built on a misread text. So the text is copied by one call and never rewritten by another, and a person can compare picture and text side by side.

## Layer 2: architecture (KARC)
```
Word file -> find pictures (code) -> new picture? -> copy the text (gemma) -> what is missing? (gemma)
  -> say what each text is (gemma) -> data/screenshots/screenshots.md  <- a person corrects it
  -> chunks in the same Chroma index -> hybrid search, Agent 1, Agent 2
```
- **Know:** a screenshot is one or more chunks in the same index as the table rows, so vector search, BM25 and the reranker find it. (V1, V5)
- **Act:** three short model calls per picture, no tools. One retry in the client, then the picture is listed as not read. (V8)
- **Remember:** the reading, by picture. The same picture is not read again, and a person's correction is kept. (V8)
- **Coordinate:** no new graph node. Agent 1 gets the screenshots with the requirement, and Agent 2 cites them as `SCR-01`.

## Observe
- `evals/screenshot_eval.py`: texts found, texts invented, and right labels, against pictures whose text is known.
- Every run of the index names each picture: read, reused, held back or not read.

## Left out on purpose
- **Picture embeddings (CLIP):** the words on a screen are what testers ask about. Add them only if an eval shows a miss.
- **Layout and colours**, for example "the button is blue" or "left of": not read.
- **Correcting the text in the web page:** it shows the picture and the text; corrections go in the file.
