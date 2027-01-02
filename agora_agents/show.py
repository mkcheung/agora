# Describes where a passage is from in a single line. The passage_id is put in [brackets] at the
# end.
#
# Args:
#     doc (Document): The passage
#
# Returns:
#     str: The author, work, locator (its place in the work) and passage_id
def show_source(doc):
    meta = doc.metadata
    return f"{meta['author']}, {meta['work']}, {meta['locator']} [{meta['passage_id']}]"

# Turns a report into text that a person can read. It only arranges what is already there: the
# quotes were checked earlier, in make_report (see evidence.py). /guide doesn't use this, as it
# has a reading plan and not a report.
#
# There are two lists. lines is for one finding and starts again with each one, and parts
# collects the finished blocks of text:
#
#   the claim                          written by the model
#    "the quote"                       copied from the passage by the model
#    author, work, locator [id]        looked up in the bank by our own code
#
#   Limits: ...                        written by the model
#
# Args:
#     report (dict): The findings and limitations (a Report turned into a dictionary)
#     bank (dict): passage_id -> Document, for the passages that the agent retrieved
#
# Returns:
#     str: The findings, then the limitations, with an empty line between each
def show_report(report, bank):
    parts = []
    for finding in report["findings"]:
        # start this finding with its claim, then add each quote and its source underneath
        lines = [finding["claim"]]
        for citation in finding["citations"]:
            pid = citation["passage_id"]
            # show only the ID if the passage isn't in the bank, as bank[pid] would be an error
            source = show_source(bank[pid]) if pid in bank else f"[{pid}]"
            lines.append(f' "{citation["quote"]}"\n {source}')
        # join the lines of this finding into one block of text
        parts.append("\n".join(lines))
    # parts is still empty if the report had no findings
    if not parts:
        parts.append("No supported findings.")
    if report["limitations"].strip():
        parts.append("Limits: " + report["limitations"])
    return "\n\n".join(parts)