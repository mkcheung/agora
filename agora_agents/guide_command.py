from agora_agents.corpus import default_library
from agora_agents.models import make_model
from agora_agents.reading import reading_guide
from agora_agents.show import show_source

PAGE = 10

def guide(request):
    if not request:
        return "Use /guide followed by a topic, such as: /guide freedom of speech"
    library = default_library()
    plan = reading_guide(make_model(), library, request)
    labels = {row["section_id"]: row["label"] for row in library.catalog()}
    parts = []
    for number, step in enumerate(plan.steps, 1):
        source = show_source(library.passage(step.anchor.passage_id))
        parts.append(
            f"{number}. {source}\n"
            f"Section: {labels[step.section_id]}\n"
            f"Why: {step.reason}\n"
            f'Quote: "{step.anchor.quote}"\n'
            f"To read it: /read {step.section_id}"
        )
    if not parts:
        parts.append("No reading recommendations.")
    parts.append("Limits: " + plan.limitations)
    return "\n\n".join(parts)

def read(request):
    words = request.split()
    if len(words) not in (1, 2) or (len(words) == 2 and not words[1].isdecimal()):
        return "Use /read SECTION_ID, or /read SECTION_ID NUMBER to start further in."
    section_id = words[0]
    start = int(words[1]) if len(words) == 2 else 1
    library = default_library()
    rows = {row["section_id"]: row for row in library.catalog()}
    if section_id not in rows:
        return "No section has that ID. Copy one from a /guide answer."
    row = rows[section_id]
    docs = library.section_docs(row["work_id"], section_id)
    if not 1 <= start <= len(docs):
        return f"That section has pieces 1 to {len(docs)}."
    page = docs[start - 1 : start - 1 + PAGE]
    end = start + len(page) - 1
    title = f"{row['author']}, {row['work']}, {row['label']}"
    parts = [f"{title}\nPieces {start}-{end} of {len(docs)}"]
    parts += [f"[{doc.metadata['passage_id']}]\n{doc.page_content}" for doc in page]
    if end < len(docs):
        parts.append(f"To keep reading: /read {section_id} {end + 1}")
    return "\n\n".join(parts)