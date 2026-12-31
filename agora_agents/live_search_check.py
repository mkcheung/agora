from agora_agents.runtime import default_search

def main():
    searcher = default_search()
    docs = searcher.search("What makes a rule fair?", k=2)
    print("Retrieved passages:", len(docs))
    if not docs:
        print("The request completed, but this namespace returned no passages.")
        return
    for number, doc in enumerate(docs, start=1):
        print(f"\nPassage {number}")
        for key in ("passage_id", "author", "work", "locator", "corpus_version"):
            print(f"{key}: {doc.metadata[key]}")
        print("preview:", doc.page_content[:200])


if __name__ == "__main__":
    main()