def show_source(doc):
    meta = doc.metadata
    return f"{meta['author']}, {meta['work']}, {meta['locator']} [{meta['passage_id']}]"

def show_report(report, bank):
    parts = []
    for finding in report["findings"]:
        lines = [finding["claim"]]
        for citation in finding["citations"]:
            pid = citation["passage_id"]
            source = show_source(bank[pid]) if pid in bank else f"[{pid}]"
            lines.append(f' "{citation["quote"]}"\n {source}')
        parts.append("\n".join(lines))
    if not parts:
        parts.append("No supported findings.")
    if report["limitations"].strip():
        parts.append("Limits: " + report["limitations"])
    return "\n\n".join(parts)