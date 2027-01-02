from agora_agents.corpus import default_library
from agora_agents.models import make_model
from agora_agents.reading import reading_guide
from agora_agents.show import show_source

# how many passages /read shows at a time
PAGE = 10

# Handles /guide. It runs the reading guide agent, then turns the plan into text. The agent is
# run and its plan is checked in reading.py; this only deals with what the user types and sees.
#
# Args:
#     request (str): The topic, which is the text that came after /guide
#
# Returns:
#     str: The recommended sections, each with a /read command to open it, then the limitations
def guide(request):
    # explain how to use it, before anything is loaded or paid for
    if not request:
        return "Use /guide followed by a topic, such as: /guide freedom of speech"
    # the first call loads the whole library, which is slow; later calls reuse it
    # until the program stops
    library = default_library()
    # the paid model calls happen here
    plan = reading_guide(make_model(), library, request)
    # section_id -> label, as the plan only has the ID, which means nothing to a person
    labels = {row["section_id"]: row["label"] for row in library.catalog()}
    parts = []
    # enumerate counts the steps as it goes through them, starting from 1
    for number, step in enumerate(plan.steps, 1):
        # the anchor is the quote, so this is the passage that the quote is from
        source = show_source(library.passage(step.anchor.passage_id))
        # Python joins these strings into one, so there are no commas between them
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

# Handles /read. It shows the stored text of a section, a page at a time. No model is used.
# A long paragraph or note is stored as several passages that overlap, so the end of one (often
# about 35 words) is usually repeated at the start of the next.
#
# Args:
#     request (str): The section_id, and optionally the number of the passage to start from
#
# Returns:
#     str: The passages on this page, and the command for the next page if there is one
def read(request):
    words = request.split()
    # there must be one or two words, and the second has to be made up of digits only
    if len(words) not in (1, 2) or (len(words) == 2 and not words[1].isdecimal()):
        return "Use /read SECTION_ID, or /read SECTION_ID NUMBER to start further in."
    section_id = words[0]
    start = int(words[1]) if len(words) == 2 else 1
    library = default_library()
    # section_id -> the details of that section (its work, author and label, but not its text)
    rows = {row["section_id"]: row for row in library.catalog()}
    if section_id not in rows:
        return "No section has that ID. Copy one from a /guide answer."
    row = rows[section_id]
    # every passage in the section, in reading order, with each paragraph followed by its notes
    docs = library.section_docs(row["work_id"], section_id)
    if not 1 <= start <= len(docs):
        return f"That section has pieces 1 to {len(docs)}."
    # people count from 1 but a list counts from 0, so passage 11 is docs[10]. A slice stops just
    # before its second number, so docs[10:20] is passages 11 to 20 (or fewer at the end)
    page = docs[start - 1 : start - 1 + PAGE]
    # the number of the last passage on this page
    end = start + len(page) - 1
    title = f"{row['author']}, {row['work']}, {row['label']}"
    parts = [f"{title}\nPieces {start}-{end} of {len(docs)}"]
    # += adds each passage to the list separately, with its ID above the text
    parts += [f"[{doc.metadata['passage_id']}]\n{doc.page_content}" for doc in page]
    # only offer the next page if there is more to read
    if end < len(docs):
        parts.append(f"To keep reading: /read {section_id} {end + 1}")
    return "\n\n".join(parts)