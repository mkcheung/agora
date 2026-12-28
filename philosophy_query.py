import argparse
import operator
import re
from pathlib import Path
from typing import Annotated, Literal, get_args

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_core.documents import Document
from langchain_core.exceptions import OutputParserException
from langchain_core.messages import AnyMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
import langchain_tavily
from langgraph.graph import END, MessagesState, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.types import Send
from pydantic import BaseModel, Field, ValidationError
from rich.console import Console
from typing_extensions import TypedDict

from ask import (
    answer_from_documents,
    assemble_context,
    AttemptCounter,
    build_verification_index,
    citations_verified,
    invoke_with_verification,
    ResearchedResponse,
)
from chapter_evidence import retrieve_named_chapter
from query_routing import normalize_g9_routes
from reader import (
    batch_paragraphs,
    cost_warning,
    list_sections,
    load_work,
    needs_cost_confirmation,
    place_notes,
    select_sections,
    translation_source,
)
from retrieval import retrieve
from translation_requests import resolve_section_request, resolve_work_title
from translation_strength import TranslationStrengthError, translate_with_strength_check
from display_guards import label_unchecked_translation, modernized_or_checked

SYSTEM_PROMPTS_DIR = Path(__file__).parent / "system_prompts"


def load_system_prompt(name: str) -> str:
    return (SYSTEM_PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8")


CLASSIFY_REQUEST_SYSTEM_PROMPT = load_system_prompt("classify_request")
PROSE_TRANSLATION_SYSTEM_PROMPT = load_system_prompt("translate_prose")
SECTION_SELECTION_SYSTEM_PROMPT = load_system_prompt("select_sections")
RELEVANCE_GRADER_SYSTEM_PROMPT = load_system_prompt("grade_relevance")
QUESTION_REWRITE_SYSTEM_PROMPT = load_system_prompt("rewrite_question")
QUOTATION_MODERNIZATION_SYSTEM_PROMPT = load_system_prompt("modernize_quotations")

ANSWER_MODEL = "anthropic:claude-sonnet-5-5"

# Ingestion lives in ingest.py (parsers.py + chunking.py). This file only queries the index.
load_dotenv()
console = Console()
Author = Literal["Thomas Hobbes", "John Locke", "Edmund Burke",
                 "John Stuart Mill", "Adam Smith",
                 "Immanuel Kant", "David Hume", "Mary Wollstonecraft",
                 "Benedictus de Spinoza", "Jean-Jacques Rousseau", "Voltaire",
                 "Thomas Paine", "Cesare Beccaria", "Charles Louis de Secondat, Baron de Montesquieu",
                 "Frederick Douglass", "Olaudah Equiano", "David Walker", "Thomas Clarkson",
                 "John Milton", "Henry David Thoreau", "Sarah Grimké", "Margaret Fuller",
                 "Harriet Taylor Mill", "William Kingdon Clifford", "William James",
                 "Alexander Hamilton", "James Madison", "John Jay", "Abraham Lincoln",
                 "Stephen A. Douglas", "John Adams", "Daniel Leonard", "Henry Highland Garnet",
                 "Federal Convention of 1787", "First Federal Congress",
                 "James Sullivan", "James Winthrop", "Elbridge Gerry", "Oliver Ellsworth",
                 "Maryland Landholder", "William Williams", "Roger Sherman", "New York Cato",
                 "New York Caesar", "Abraham Yates Jr.", "Samuel Chase", "Luther Martin",
                 "Spencer Roane", "Hugh Williamson", "Mercy Otis Warren", "Noah Webster",
                 "Melancton Smith", "Pelatiah Webster", "Tench Coxe", "James Wilson",
                 "John Dickinson", "Alexander Contee Hanson", "Edmund Randolph", "Federal Farmer",
                 "George Mason", "James Iredell", "David Ramsay"]
web_search_tool = langchain_tavily.TavilySearch(max_results=3)


def classify(state):
    """ Invokes the agent model to generate a response based on the
    current state. Given the question, if this is a philosophy based question and,
    if it is, it will try to find an answer to the question in the documents established
    by the RAG, or simply end.

    Args:
        state (messages): The current state
    
    Returns:
        dict: The updated state with the agent response appended to messages
    """

    class GateDecision(BaseModel):
        reason: str = Field(description="One sentence naming the topic of the question")
        is_philosophical: bool = Field(description="True if the question is in scope as the system prompt defines it: philosophy, the history of moral, political and religious ideas, or the listed authors, their works and their lives")
        is_translation_job: bool = Field(description="True if the question is a request for translating the work into modern prose")
        work_to_translate: list[str] = Field(description="The work that a modern translation is being requested of. The title ONLY.")
        sections_to_translate: list[str] = Field(description="The specific sections of a work requested to be translated into modern prose")
        authors: list[Author] = Field(default_factory=list, 
            description="Authors from the corpus that the questions names or clearly refers to; empty if none"
        )
        other_thinkers: list[str] = Field(default_factory=list, 
            description="Thinkers the question asks about who are not in the corpus"
        )

    print("---CALL AGENT---")
    question = state["question"]
    
    llm = ChatOpenAI(model="gpt-5.4-mini")
    
    valid_question_prompt = ChatPromptTemplate.from_messages(
        [
            ('system', CLASSIFY_REQUEST_SYSTEM_PROMPT),
            ('human', "<question>\n{question}\n</question>"),
        ]
    )
    structured_llm_gate = llm.with_structured_output(GateDecision)

    verify_philosophical_question = valid_question_prompt | structured_llm_gate
    decision = verify_philosophical_question.invoke(
        {"question":question}
    )
    return normalize_g9_routes(question, {
        "is_philosophical": decision.is_philosophical,
        "is_translation_job": decision.is_translation_job,
        "work_to_translate": decision.work_to_translate,
        "sections_to_translate": decision.sections_to_translate,
        "reason": decision.reason,
        "authors": decision.authors,
        'other_thinkers': decision.other_thinkers,
        'retries':0
    }, corpus_authors=get_args(Author))

def answer_question_translate_or_dismiss(state):
    """
    Determines with the generation is to be answered or not.

    Args:
        state (dict): The current graph state

    Returns:
        str: Decision for next node to call
    """

    print("---DECIDE IF QUESTION IS ANSWERABLE OR NOT---")
    is_philosophical = state['is_philosophical']
    is_translation_job = state['is_translation_job']
    authors = state['authors']

    if is_translation_job:
        print("---TRANSLATION REQUESTED---")
        return "translate"
    elif is_philosophical:
        print("---DECISION: QUESTION IS PHILOSOPHICAL---")
        print("---GRADE GENERATION vs. QUESTION---")
        if not authors:
            return 'retrieve_node'
        else:
            return [Send("retrieve_author", {"question":state.get("search_query") or state["question"], "author": author }) for author in authors ]
    else:
        print("---DECISION: QUESTION IS OUT OF SCOPE---")
        return 'deny'

class SectionSelection(BaseModel):
    status: Literal["matched", "clarification_needed", "not_found"]
    section_ids: list[str] = Field(description="The selected existing IDs in reading order; empty unless matched")
    reason: str = Field(description="A brief explanation of the selection or difficulty")
    clarification: str = Field(description="A concise question when clarification is needed; otherwise empty")


NO_SECTION_MESSAGE = "I couldn't work out which part of {title} you mean. Please name a chapter or section, for example \"Translate the first chapter of {title}\"."


def _selection_message(selection: SectionSelection, title: str) -> str:
    parts = [part.strip() for part in (selection.reason, selection.clarification) if part and part.strip()]
    return ": ".join(parts) if parts else NO_SECTION_MESSAGE.format(title=title)


def translate(state):

    print("---TRANSLATION IN PROGRESS---")

    titles = state['work_to_translate']
    if not titles:
        return {"display_answer": "Please choose one available work from the library to read."}
    if len(titles) != 1:
        raise ValueError("Only one work can be translated at a time.")
    resolved_work = resolve_work_title(titles[0])
    if resolved_work.title is None:
        return {"display_answer": resolved_work.message}
    title = resolved_work.title

    llm = ChatOpenAI(model="gpt-5.4-mini")
    translation_prompt = ChatPromptTemplate.from_messages(
        [
            ("system", PROSE_TRANSLATION_SYSTEM_PROMPT),
            (
                'human',
                "Here is the section to translate to modern prose: \n\n {section_to_translate} \n Perform the translation.\n\n{fidelity_feedback}"
            )
        ]
    )
    translation_ops = translation_prompt | llm | StrOutputParser()
    translations = []

    requested_sections = state.get("sections_to_translate", [])
    # assemble the paragraphs of the work along with their notes
    paragraphs = place_notes(load_work(title))
    requested = requested_sections[0].strip() if requested_sections else ""
    available_sections = list_sections(paragraphs)
    selection = resolve_section_request(
        requested, paragraphs, available_sections, original_question=state["question"]
    )
    if selection.status == "whole":
        selected_paragraphs = paragraphs
        portion = "the whole"
    else:
        requested = requested or state["question"]
        available_sections_str = "\n".join(
            f"{section.id}: {section.label}"
            for section in available_sections
        )

        section_translation_prompt = ChatPromptTemplate.from_messages([
            ("system", SECTION_SELECTION_SYSTEM_PROMPT),
            (
                "human",
                "Work: {work_title}\n\n"
                "Requested portion: {requested}\n\n"
                "Select matching section IDs from these available options:\n"
                "{available_sections_str}",
            ),
        ])

        # structured output, so a reply that isn't clean JSON can't crash the request
        section_selection_ops = section_translation_prompt | llm.with_structured_output(SectionSelection)
        if selection.status == "defer":
            try:
                selection = section_selection_ops.invoke({'requested':requested, 'work_title':title, 'available_sections_str':available_sections_str})
            except (OutputParserException, ValidationError):
                return {"display_answer": NO_SECTION_MESSAGE.format(title=title)}

        if selection.status != 'matched':
            return {"display_answer": _selection_message(selection, title)}

        known_ids = {section.id for section in available_sections}
        if not selection.section_ids or any(section_id not in known_ids for section_id in selection.section_ids):
            return {"display_answer": NO_SECTION_MESSAGE.format(title=title)}

        selected_paragraphs = select_sections(
            paragraphs,
            available_sections,
            selection.section_ids
        )
        portion = f"\"{requested}\""

    # a large translation is costly: say what it costs and wait for the reader to confirm
    if needs_cost_confirmation(selected_paragraphs, state["question"]):
        return {"display_answer": cost_warning(title, portion, selected_paragraphs)}

    for batch in batch_paragraphs(selected_paragraphs):
        source_text = translation_source(batch)
        source_has_notes = any(doc.metadata.get("content_type") == "note" for doc in batch)
        try:
            translated_batch = translate_with_strength_check(translation_ops, source_text, source_has_notes=source_has_notes)
        except TranslationStrengthError:
            return {"display_answer": "I couldn't produce a translation that preserves the source's level of certainty. Please try a shorter passage."}
        translations.append(translated_batch)

    return {"translation": label_unchecked_translation("\n\n".join(translations))}

def retrieve_author(payload):
    question = payload["question"]
    author = payload["author"]
    results = retrieve_named_chapter(question, author)
    if results is None:
        results = retrieve(question=question, filters={"author":author})
    return {'documents':results}

def retrieve_node(state):
    question = state.get("search_query") or state["question"]
    results = retrieve(question)
    return {'documents':results}

def grade_documents(state):
    """
    Determines whether the retrueved documents are relevant to the question.

    Args:
        state (dict): The current graph state
    
    Returns: 
        state (dict): Updates documents key with only filtered relevant documents
    """

    print("---CHECK DOCUMENT RELEVANCE TO QUESTION---")
    question = state['question']
    documents = state['documents']
    llm = ChatOpenAI(model="gpt-5.4-mini")


    class GradeDocuments(BaseModel):
        """Binary score for relevance check on retrieved documents."""
        reason: str = Field(description="One sentence on what the passage is about")
        binary_score: bool = Field(description="Relevance score True or False")

    structured_llm_grader = llm.with_structured_output(GradeDocuments)

    grade_prompt = ChatPromptTemplate.from_messages(
        [
            ('system', RELEVANCE_GRADER_SYSTEM_PROMPT),
            ('human', "Retrieved document: \n\n {document} \n\n User {question}"),
        ]
    )
    retrieval_grader = grade_prompt | structured_llm_grader

    seen = {g['passage_id'] for g in state.get('grades',[])}
    filtered_docs = list(state.get('relevant_documents', []))
    new_grades: list[dict] = []
    for d in documents:
        pid = d.metadata['passage_id']
        if d.metadata['passage_id'] in seen:
            continue
        seen.add(pid)
        score = retrieval_grader.invoke(
            {"question":question, "document": d.page_content}
        )
        new_grades.append({"passage_id": pid, "relevant": score.binary_score, "reason": score.reason})
        grade = score.binary_score
        if grade:
            print("---GRADE: DOCUMENT RELEVANT ---")
            filtered_docs.append(d)
        else:
            print("---GRADE: DOCUMENT NOT RELEVANT ---")

    return {'relevant_documents': filtered_docs, "grades": state.get("grades", []) + new_grades}

def decide_to_generate(state):
    """
    Determines whether to conduct a web search or proceed with generation.

    Args:
        state (dict): The current graph state
    
    Returns:
        str: Binary decision for next node to call
    """
    relevant_documents = state['relevant_documents']

    print("--- ASSESS GRADED DOCUMENTS ---")

    if state["other_thinkers"]:                   
        return "web_search"
    if len(state["relevant_documents"]) >= 3:     
        return "generate"
    if state.get("retries", 0) < 1:               
        return "rewrite_question"
    return "web_search"

def web_search(state):
    """
    Web search to look for more relevant documents.

    Args:
        state (dict): The current graph state

    Returns:
        state (dict): Update documents key with appended web results
    """
    question = state['question']
    results = web_search_tool.invoke({'query':question})
    web_docs = []
    for i, r in enumerate(results["results"], start=1):
        web_docs.append(Document(
            page_content=r["content"],
            metadata={
                "author": "Web source",              # labels it as not from the corpus
                "work": r.get("title", r["url"]),    # the page title
                "locator": r["url"],                 # where it came from
                "passage_id": f"web:{i}",            # a unique ID, so citations can point to it
            },
        ))
    documents = state['relevant_documents'] + web_docs
    return {'relevant_documents': documents, 'question':question}


def generate(state):
    question = state['question']
    documents = state['relevant_documents']
    response, checks, _ = answer_from_documents(question, documents)

    return {
        'response': response,
        'checks': checks,
    }

def rewrite_question(state):
    """
    Rewrite the original question to something more clear.

    Args:
        state (dict): The current graph state
    
    Returns:
        state (dict): Updates question key wth a re-phrased question
    """
    print("--- REWRITING QUESTION ---")
    llm_rewriter = ChatOpenAI(model="gpt-5.4-mini")
    question = state['question']

    re_write_prompt = ChatPromptTemplate.from_messages(
        [
            ("system", QUESTION_REWRITE_SYSTEM_PROMPT),
            (
                'human',
                "Here is the initial question: \n\n {question} \n Formulate an improved question."
            )
        ]
    )
    question_rewriter = re_write_prompt | llm_rewriter | StrOutputParser()

    better_question = question_rewriter.invoke({'question':question})
    return {'search_query':better_question, "retries": state.get("retries", 0) + 1}

def modernize(state):

    if not citations_verified(state.get("response"), state.get("checks")):
        return {
            "response": None,
            "display_answer": "I couldn't verify this answer against the sources. Please try a more specific question.",
        }

    modernization_prompt = ChatPromptTemplate.from_messages(
        [
            ('system', QUOTATION_MODERNIZATION_SYSTEM_PROMPT),
            ('human', "<responseAnswer>\n{responseAnswer}\n</responseAnswer>"),
        ]
    )

    llm = ChatOpenAI(model="gpt-6.2-sol")
    modernization_request = modernization_prompt | llm
    display_answer = modernization_request.invoke(
        {"responseAnswer": state['response'].Answer}
    )
    return {
        'display_answer': modernized_or_checked(state['response'].Answer, display_answer.content)
    }

def deny(state):
    message = f"Agora only answers questions about philosophy and the history of moral and political ideas. {state['reason']}"

    return {
        'display_answer': message
    }

class AgentState(TypedDict):
    question: str
    search_query: str
    is_philosophical: bool
    is_translation_job: bool
    work_to_translate: list[str] 
    sections_to_translate: list[str]
    reason: str
    retries: int #number of times the question has been rewritten and asked
    messages: Annotated[list[AnyMessage], add_messages]  # appended to, never replaced
    documents: Annotated[list[Document], operator.add]   # generate copies these from the tool's result
    relevant_documents: list[Document]   # generate copies these from the tool's result
    response: ResearchedResponse | None  # generate: the answer and its citations
    checks: list[dict]                   # generate: citation self-check results
    authors: list[Author]
    other_thinkers: list[str]
    display_answer: str   # modernize: for reading only, never graded
    translation: str 
    grades: list[dict]

workflow = StateGraph(AgentState)
workflow.add_node('classify', classify)
workflow.add_node('translate', translate)
workflow.add_node('deny', deny)
workflow.add_node('retrieve_author', retrieve_author)
workflow.add_node('retrieve_node', retrieve_node)
workflow.add_node('generate', generate)
workflow.add_node('modernize', modernize)
workflow.add_node('grade_documents', grade_documents)
workflow.add_node('web_search',web_search)
workflow.add_node('rewrite_question',rewrite_question)
workflow.add_edge(START,'classify')
workflow.add_conditional_edges(
    'classify',
    answer_question_translate_or_dismiss,
    {
        'translate': 'translate',
        'retrieve_author': 'retrieve_author',
        'retrieve_node': 'retrieve_node',
        'deny':'deny'
    }
)
workflow.add_edge('deny',END)
workflow.add_edge('retrieve_author','grade_documents')
workflow.add_edge('retrieve_node','grade_documents')
workflow.add_conditional_edges(
    'grade_documents',
    decide_to_generate,
    {
        'web_search': 'web_search',
        'rewrite_question': 'rewrite_question',
        'generate': 'generate'
    }
)
workflow.add_conditional_edges(
    'rewrite_question',
    answer_question_translate_or_dismiss,
    {
        'retrieve_author': 'retrieve_author',
        'retrieve_node': 'retrieve_node',
        'deny':'deny'
    }
)
workflow.add_edge('web_search','generate')
workflow.add_edge('generate','modernize')
workflow.add_edge('modernize',END)
workflow.add_edge('translate',END)

app = workflow.compile()

if __name__ == "__main__":

    parser = argparse.ArgumentParser()
    parser.add_argument("--question", action="store", help="find passages in the indexed philosophical works", required=True)
    args = parser.parse_args()
    question = args.question.strip()
    if not question:
        parser.error("--question cannot be empty")
    result = app.invoke({'question':question})
    console.print(result.get("display_answer") or result["translation"] or result['response'].Answer)
