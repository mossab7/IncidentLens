import pytest
from app.knowledge.ingestion import chunk_markdown, validate_document
from fastapi import HTTPException


def test_chunk_markdown_is_deterministic_and_preserves_headings() -> None:
    document = "# First\n\nParagraph one.\n\n# Second\n\nParagraph two."
    assert chunk_markdown(document) == chunk_markdown(document)
    assert [chunk.heading for chunk in chunk_markdown(document)] == ["First", "Second"]


def test_long_markdown_is_chunked_with_bounded_overlap() -> None:
    content = "# Operations\n\n" + ("A long incident paragraph. " * 500)
    chunks = chunk_markdown(content)
    assert len(chunks) > 1
    assert all(len(chunk.content) <= 3000 for chunk in chunks)
    assert all(chunk.heading == "Operations" for chunk in chunks)


@pytest.mark.parametrize(
    "title,content,source_uri",
    [
        ("", "body", None),
        ("title", "\x00binary", None),
        ("title", "<script>alert(1)</script>", None),
        ("title", "body", "x" * 2049),
    ],
)
def test_document_validation_rejects_invalid_inputs(
    title: str, content: str, source_uri: str | None
) -> None:
    with pytest.raises(HTTPException):
        validate_document(title, content, source_uri)


def test_document_validation_enforces_utf8_byte_limit() -> None:
    with pytest.raises(HTTPException, match="valid plain"):
        validate_document("title", "�" * 10, None)
