"""ParseRun: what a profile hook may read or change during one parse_epub call (HOOKS.md §3)."""


class ParseRun:
    """parse_epub builds one per call. Every container and helper here is parse_epub's own object,
    shared and never copied. hume_note_open and spinoza_last_note_owner live only here. parse_epub
    rebinds its local `notes` in the note phase, so `notes` here is the main loop's list."""

    __slots__ = ("anchor_docs", "context", "documents", "drop_run_ins", "exclude",
                 "federalist_markers", "federalist_note_labels", "hooks", "hume_note_open", "locations",
                 "make_doc", "notes", "pending_headings", "profile", "references",
                 "referencing_doc", "register", "reset", "run_ins", "source_id",
                 "spinoza_last_note_owner", "spinoza_markers", "state")

    def __init__(self, *, profile, source_id, hooks, state, context, documents, notes, anchor_docs, references,
                 locations, pending_headings, run_ins, spinoza_markers, federalist_markers,
                 federalist_note_labels, exclude, reset, referencing_doc, register, make_doc, drop_run_ins):
        self.profile = profile
        self.source_id = source_id
        self.hooks = hooks
        self.state = state
        self.context = context
        self.documents = documents
        self.notes = notes
        self.anchor_docs = anchor_docs
        self.references = references
        self.locations = locations
        self.pending_headings = pending_headings
        self.run_ins = run_ins
        self.spinoza_markers = spinoza_markers
        self.federalist_markers = federalist_markers
        self.federalist_note_labels = federalist_note_labels
        self.exclude = exclude
        self.reset = reset
        self.referencing_doc = referencing_doc
        self.register = register
        self.make_doc = make_doc
        self.drop_run_ins = drop_run_ins
        self.hume_note_open = False
        self.spinoza_last_note_owner = None
