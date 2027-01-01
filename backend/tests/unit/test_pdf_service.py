"""Unit test suite for PDF Text Extraction and Page Ingestion Service.

Validates:
1. Multi-page document extraction preserving 1-based physical page numbers.
2. Blank and scanned page detection (explicit NO_TEXT status without hallucinated OCR).
3. Purely scanned document identification (is_scanned_only=True, has_extractable_content=False).
4. Validation and error handling for 0-byte inputs and 0-page PDF documents.
5. Corruption and invalid binary error handling (InvalidPDFError).
6. Encrypted document detection and password-handling (EncryptedPDFError vs successful decryption).
7. Diverse input sources (bytes, io.BytesIO, Path, file paths).
8. Text normalization, whitespace cleaning, character counts, and word counts.
9. Immutability and Pydantic validation boundaries.
"""

from __future__ import annotations

import io
import tempfile
from pathlib import Path

import pytest
from pydantic import ValidationError
from pypdf import PdfWriter

from app.services.pdf_service import (
    EmptyPDFError,
    EncryptedPDFError,
    ExtractedPDFPage,
    InvalidPDFError,
    PDFChunk,
    PDFExtractionResult,
    PDFPageStatus,
    PDFService,
    chunk_extracted_pages,
    chunk_page_text,
    extract_pdf_pages,
    normalize_page_text,
    pdf_service,
)

# ==============================================================================
# In-Memory Test Fixture Generators
# ==============================================================================


def create_minimal_page_pdf(text: str) -> bytes:
    """Generate a syntactically valid single-page PDF with exact xref table."""
    # Escape parenthesis for PDF string literals
    safe_text = (
        text.replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
    )
    stream_bytes = f"BT /F1 12 Tf 72 712 Td ({safe_text}) Tj ET".encode("latin1")

    header = b"%PDF-1.4\n"
    obj1 = b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
    obj2 = b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
    obj3 = (
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n"
    )
    obj4 = (
        f"4 0 obj << /Length {len(stream_bytes)} >> stream\n".encode("latin1")
        + stream_bytes
        + b"\nendstream\nendobj\n"
    )
    obj5 = b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n"

    offsets = [0]
    curr = len(header)
    offsets.append(curr)
    curr += len(obj1)
    offsets.append(curr)
    curr += len(obj2)
    offsets.append(curr)
    curr += len(obj3)
    offsets.append(curr)
    curr += len(obj4)
    offsets.append(curr)
    curr += len(obj5)

    xref_offset = curr
    xref = b"xref\n0 6\n0000000000 65535 f \n"
    for off in offsets[1:]:
        xref += f"{off:010d} 00000 n \n".encode("latin1")

    trailer = (
        f"trailer << /Size 6 /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n"
    ).encode("latin1")

    return header + obj1 + obj2 + obj3 + obj4 + obj5 + xref + trailer


def build_synthetic_pdf(
    pages_text: list[str],
    password: str | None = None,
) -> bytes:
    """Compose a multi-page PDF in memory with specified text per page."""
    writer = PdfWriter()
    for text in pages_text:
        if not text:
            # Add an empty blank page
            writer.add_blank_page(width=612, height=792)
        else:
            page_pdf = create_minimal_page_pdf(text)
            writer.append(io.BytesIO(page_pdf))

    if password is not None:
        writer.encrypt(password)

    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


# ==============================================================================
# Unit Tests
# ==============================================================================


def test_multi_page_pdf_extraction_page_numbering() -> None:
    """Assert multi-page PDFs extract correctly with strict 1-based page numbering."""
    pages = [
        "Sikalnayakanpet Kalamkari: Step 1 Fabric Bleaching",
        "Step 2: Mordant application using buffalo milk and myrobalan nut",
        "Step 3: Charcoal bamboo pen outlining with iron-jaggery black dye",
    ]
    pdf_bytes = build_synthetic_pdf(pages)

    result = extract_pdf_pages(pdf_bytes)
    assert isinstance(result, PDFExtractionResult)

    # Verify pdf_service singleton instance returns identical result
    singleton_result = pdf_service.extract_text(pdf_bytes)
    assert singleton_result == result

    assert result.total_pages == 3
    assert result.pages_with_text == 3
    assert result.blank_or_scanned_pages == 0
    assert result.has_extractable_content is True
    assert result.is_scanned_only is False

    # Verify 1-based indexing
    assert [p.page_number for p in result.pages] == [1, 2, 3]

    # Verify content and status of each page
    assert "Step 1" in result.pages[0].text
    assert result.pages[0].status == PDFPageStatus.EXTRACTED
    assert result.pages[0].has_text is True
    assert result.pages[0].is_blank_or_scanned is False
    assert result.pages[0].char_count > 0
    assert result.pages[0].word_count > 0

    assert "Step 2" in result.pages[1].text
    assert result.pages[1].page_number == 2
    assert result.pages[1].status == PDFPageStatus.EXTRACTED

    assert "Step 3" in result.pages[2].text
    assert result.pages[2].page_number == 3
    assert result.pages[2].status == PDFPageStatus.EXTRACTED


def test_blank_and_scanned_pages_detection() -> None:
    """Assert blank or scanned pages are tagged as NO_TEXT without crashing extraction."""
    # Page 1 has text, Page 2 is blank/scanned, Page 3 has text
    pages = [
        "Artisan Wood Carving Workshop Manual",
        "",  # Blank / diagram page
        "Tool Selection: V-gouges and flat chisels",
    ]
    pdf_bytes = build_synthetic_pdf(pages)

    result = extract_pdf_pages(pdf_bytes)

    assert result.total_pages == 3
    assert result.pages_with_text == 2
    assert result.blank_or_scanned_pages == 1
    assert result.has_extractable_content is True
    assert result.is_scanned_only is False

    # Page 2 must be explicitly marked NO_TEXT
    blank_page = result.pages[1]
    assert blank_page.page_number == 2
    assert blank_page.status == PDFPageStatus.NO_TEXT
    assert blank_page.has_text is False
    assert blank_page.is_blank_or_scanned is True
    assert blank_page.text == ""
    assert blank_page.char_count == 0
    assert blank_page.word_count == 0


def test_purely_scanned_pdf_without_extractable_text() -> None:
    """Assert a document with exclusively blank or scanned pages sets is_scanned_only=True."""
    # 3 blank pages simulating a scanned document without OCR
    pdf_bytes = build_synthetic_pdf(["", "", ""])

    result = extract_pdf_pages(pdf_bytes)

    assert result.total_pages == 3
    assert result.pages_with_text == 0
    assert result.blank_or_scanned_pages == 3
    assert result.has_extractable_content is False
    assert result.is_scanned_only is True
    assert result.total_characters == 0
    assert result.total_words == 0
    assert all(p.status == PDFPageStatus.NO_TEXT for p in result.pages)
    assert all(p.is_blank_or_scanned is True for p in result.pages)


def test_empty_byte_payload_raises_empty_pdf_error() -> None:
    """Assert empty byte payload raises EmptyPDFError."""
    with pytest.raises(EmptyPDFError) as exc_info:
        extract_pdf_pages(b"")

    assert exc_info.value.code == "EMPTY_PDF"
    assert "0 bytes" in str(exc_info.value.message)


def test_empty_zero_page_pdf_raises_empty_pdf_error() -> None:
    """Assert a valid PDF with zero pages raises EmptyPDFError."""
    writer = PdfWriter()
    buf = io.BytesIO()
    writer.write(buf)
    zero_page_bytes = buf.getvalue()

    with pytest.raises(EmptyPDFError) as exc_info:
        extract_pdf_pages(zero_page_bytes)

    assert exc_info.value.code == "EMPTY_PDF"


def test_corrupt_bytes_raises_invalid_pdf_error() -> None:
    """Assert non-PDF bytes or corrupt streams raise InvalidPDFError."""
    corrupt_inputs = [
        b"This is completely random text, not a PDF header at all.",
        b"%PDF-1.4 but truncated immediately after header",
        b"\x00\x01\x02\x03\x04\x05\x06\x07",
    ]

    for data in corrupt_inputs:
        with pytest.raises(InvalidPDFError) as exc_info:
            extract_pdf_pages(data)
        assert exc_info.value.code == "INVALID_PDF"


def test_encrypted_pdf_without_password_raises_encrypted_pdf_error() -> None:
    """Assert password-protected PDF raises EncryptedPDFError when password is not supplied."""
    pdf_bytes = build_synthetic_pdf(["Secret Artisan Formula"], password="master_secret")

    with pytest.raises(EncryptedPDFError) as exc_info:
        extract_pdf_pages(pdf_bytes)

    assert exc_info.value.code == "ENCRYPTED_PDF"
    assert "encrypted" in str(exc_info.value.message).lower()


def test_encrypted_pdf_with_correct_password_succeeds() -> None:
    """Assert password-protected PDF extracts successfully when correct password is provided."""
    pdf_bytes = build_synthetic_pdf(
        ["Secret Artisan Formula: Alum to water ratio 1:4"],
        password="artisan_password_2026",
    )

    result = extract_pdf_pages(pdf_bytes, password="artisan_password_2026")

    assert result.total_pages == 1
    assert result.pages_with_text == 1
    assert "Alum to water ratio" in result.pages[0].text
    assert result.pages[0].status == PDFPageStatus.EXTRACTED


def test_encrypted_pdf_with_incorrect_password_raises_encrypted_pdf_error() -> None:
    """Assert password-protected PDF raises EncryptedPDFError when given wrong password."""
    pdf_bytes = build_synthetic_pdf(["Secret Technique"], password="correct_password")

    with pytest.raises(EncryptedPDFError) as exc_info:
        extract_pdf_pages(pdf_bytes, password="wrong_password")

    assert exc_info.value.code == "ENCRYPTED_PDF"


def test_input_from_file_path() -> None:
    """Assert service accepts a pathlib.Path and extracts faithfully."""
    pdf_bytes = build_synthetic_pdf(["Craft Manual from Local Disk Storage"])

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp.write(pdf_bytes)
        tmp_path = Path(tmp.name)

    try:
        result = extract_pdf_pages(tmp_path)
        assert result.total_pages == 1
        assert "Craft Manual from Local Disk Storage" in result.pages[0].text

        # Test string path variant
        result_str = extract_pdf_pages(str(tmp_path))
        assert result_str.total_pages == 1
    finally:
        tmp_path.unlink(missing_ok=True)


def test_nonexistent_file_path_raises_invalid_pdf_error() -> None:
    """Assert providing a path that does not exist raises InvalidPDFError."""
    fake_path = Path("nonexistent_folder/missing_craft_manual.pdf")

    with pytest.raises(InvalidPDFError) as exc_info:
        extract_pdf_pages(fake_path)

    assert exc_info.value.code == "INVALID_PDF"


def test_zero_byte_file_on_disk_raises_empty_pdf_error() -> None:
    """Assert providing a 0-byte file on disk raises EmptyPDFError."""
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp_path = Path(tmp.name)

    try:
        with pytest.raises(EmptyPDFError) as exc_info:
            extract_pdf_pages(tmp_path)
        assert exc_info.value.code == "EMPTY_PDF"
    finally:
        tmp_path.unlink(missing_ok=True)


def test_input_from_binary_io_stream() -> None:
    """Assert service accepts open io.BytesIO stream."""
    pdf_bytes = build_synthetic_pdf(["Streamed Craft Guide"])
    stream = io.BytesIO(pdf_bytes)

    result = extract_pdf_pages(stream)
    assert result.total_pages == 1
    assert "Streamed Craft Guide" in result.pages[0].text


def test_text_normalization_helper() -> None:
    """Assert normalize_page_text cleans whitespace, carriage returns, and control characters."""
    dirty_text = "Line 1\r\nLine 2\r\rLine 3   \n\n\n\nLine 4\x00\x07"
    normalized = normalize_page_text(dirty_text)

    # Verifies carriage returns are converted
    assert "\r" not in normalized
    # Verifies control characters are stripped
    assert "\x00" not in normalized
    assert "\x07" not in normalized
    # Verifies excess blank lines are collapsed
    assert "\n\n\n" not in normalized
    assert "Line 1\nLine 2\n\nLine 3\n\nLine 4" in normalized


def test_extracted_pdf_page_immutability() -> None:
    """Assert ExtractedPDFPage models are immutable (frozen)."""
    page = ExtractedPDFPage(
        page_number=1,
        text="Sample craft text",
        char_count=16,
        word_count=3,
        status=PDFPageStatus.EXTRACTED,
        has_text=True,
        is_blank_or_scanned=False,
    )

    with pytest.raises(ValidationError):
        # Attempting to mutate a frozen Pydantic model must raise ValidationError
        page.text = "Tampered text"  # type: ignore[misc]


def test_extracted_pdf_page_validation_bounds() -> None:
    """Assert ExtractedPDFPage enforces ge=1 for page_number."""
    with pytest.raises(ValidationError):
        # Page 0 is invalid (must be 1-based)
        ExtractedPDFPage(
            page_number=0,
            text="",
            char_count=0,
            word_count=0,
            status=PDFPageStatus.NO_TEXT,
            has_text=False,
            is_blank_or_scanned=True,
        )


def test_pdf_service_class_instance_isolation() -> None:
    """Assert PDFService can be instantiated independently of module singleton."""
    custom_service = PDFService()
    pdf_bytes = build_synthetic_pdf(["Custom Service Instance Manual"])

    result = custom_service.extract_text(pdf_bytes)
    assert result.total_pages == 1
    assert result.pages[0].text == "Custom Service Instance Manual"


# ==============================================================================
# Page-Aware Chunking Tests
# ==============================================================================


def test_chunk_page_text_short_page() -> None:
    """Assert short page text (<= 750 chars) returns exactly one chunk."""
    text = "Thanjavur painting requires 22-karat gold foil and Jaipur gemstones."
    chunks = chunk_page_text(text, page_number=1, start_chunk_index=0)

    assert len(chunks) == 1
    chunk = chunks[0]
    assert isinstance(chunk, PDFChunk)
    assert chunk.chunk_index == 0
    assert chunk.page_number == 1
    assert chunk.content == text
    assert chunk.char_count == len(text)
    assert chunk.word_count == len(text.split())


def test_chunk_page_text_empty_or_whitespace() -> None:
    """Assert empty or whitespace-only page text produces zero chunks."""
    assert chunk_page_text("", page_number=1) == []
    assert chunk_page_text("   \n\t   ", page_number=2) == []


def test_chunk_page_text_one_based_page_numbers() -> None:
    """Assert chunking enforces 1-based page numbering."""
    with pytest.raises(ValueError, match="page_number must be >= 1"):
        chunk_page_text("Valid craft text", page_number=0)

    with pytest.raises(ValueError, match="page_number must be >= 1"):
        chunk_page_text("Valid craft text", page_number=-1)

    with pytest.raises(ValidationError):
        PDFChunk(
            chunk_index=0,
            page_number=0,  # ge=1 violation
            content="Invalid chunk",
            char_count=13,
            word_count=2,
        )

    # Valid 1-based page numbers work seamlessly
    chunks = chunk_page_text("Page 7 instructions", page_number=7, start_chunk_index=12)
    assert len(chunks) == 1
    assert chunks[0].page_number == 7
    assert chunks[0].chunk_index == 12


def test_chunk_page_text_punctuation_boundaries() -> None:
    """Assert chunk endings snap cleanly to sentence punctuation rather than mid-word."""
    # Build text where sentences end near the 750 target
    s1 = "Kalamkari artisans treat cotton fabric with myrobalan nut paste and buffalo milk to fix natural dyes. "  # 103 chars
    s2 = "Iron filings soaked in jaggery and water for twenty-one days produce the deep black outlining ink. "  # 98 chars
    s3 = "Alum mordant is applied before red dye extraction from the madder root to achieve vibrant crimson. "  # 99 chars
    s4 = "Yellow dye is traditionally extracted from dried pomegranate rinds crushed and boiled in copper pots. "  # 102 chars
    s5 = "Blue coloring is derived exclusively from natural indigo leaves fermented under controlled temperature. "  # 104 chars
    s6 = "The fabric is washed in running river water to remove unfixed pigments without contaminating the base cloth. "  # 108 chars
    s7 = "Fine details are filled using hand-whittled bamboo pens wrapped in raw sheep wool to hold liquid dye. "  # 103 chars
    s8 = "Final drying is done under mild morning sunlight to prevent the organic colors from fading prematurely. "  # 104 chars

    full_page = s1 + s2 + s3 + s4 + s5 + s6 + s7 + s8
    assert len(full_page) > 750

    chunks = chunk_page_text(full_page, page_number=1, start_chunk_index=0, target_size=750, overlap=120)

    assert len(chunks) >= 2
    # First chunk must end at a sentence ending (period), not mid-word
    first_chunk = chunks[0]
    assert first_chunk.content.endswith(".")
    # Second chunk must begin cleanly
    second_chunk = chunks[1]
    assert not second_chunk.content.startswith(" ")


def test_chunk_page_text_clause_boundaries() -> None:
    """Assert chunking falls back to clause boundaries (commas/semicolons) when sentence ends are absent."""
    clause1 = "Traditional bronze casting involves beeswax modelling, " * 8
    clause2 = "fine clay coating from river Cauvery, " * 8
    clause3 = "high temperature molten metal pouring, " * 8
    text = clause1 + clause2 + clause3

    chunks = chunk_page_text(text, page_number=3, start_chunk_index=0, target_size=750, overlap=120)
    assert len(chunks) >= 2
    # Verify chunks break on words or clauses rather than slicing characters inside a word
    for c in chunks:
        assert not c.content.startswith(" ")
        assert not c.content.endswith(" ")


def test_chunk_page_text_overlap() -> None:
    """Assert consecutive chunks share overlapping context (~120 chars)."""
    sentences = [
        f"Artisan instruction step number {i:02d} demonstrates traditional wood joinery technique with chisel. "
        for i in range(1, 25)
    ]
    long_text = "".join(sentences)
    assert len(long_text) > 2000

    chunks = chunk_page_text(long_text, page_number=2, start_chunk_index=0, target_size=750, overlap=120)
    assert len(chunks) >= 3

    # Consecutive chunks must share text
    for i in range(len(chunks) - 1):
        c1 = chunks[i].content
        c2 = chunks[i + 1].content

        # Find shared substring at the boundary
        # End of c1 should overlap with start of c2
        words_c1 = c1.split()
        words_c2 = c2.split()

        # At least 2 consecutive words from c1 should appear in c2
        shared_phrase = " ".join(words_c1[-3:])
        assert shared_phrase in c2, f"Expected '{shared_phrase}' from chunk {i} to appear in chunk {i+1}"


def test_chunk_page_text_long_text() -> None:
    """Assert long page text splits into multiple chunks with strictly advancing chunk_index."""
    base_paragraph = (
        "Bidriware is a renowned metal handicraft from Bidar. It uses an alloy of zinc and copper, "
        "inlaid with thin sheets of pure silver. The distinctive blackened color comes from soil "
        "containing special alkaline salts found inside the historic Bidar fort. Artisans etch intricate "
        "floral patterns with a sharp steel stylus before hammering silver wires into the engraved grooves. "
    )
    long_page = base_paragraph * 10  # ~3800 chars
    chunks = chunk_page_text(long_page, page_number=4, start_chunk_index=10, target_size=750, overlap=120)

    assert len(chunks) >= 4
    # All chunks must belong to page 4
    assert all(c.page_number == 4 for c in chunks)
    # Chunk indices must be strictly consecutive: 10, 11, 12, ...
    assert [c.chunk_index for c in chunks] == list(range(10, 10 + len(chunks)))
    # Every chunk must have meaningful content
    assert all(c.char_count > 0 and c.word_count > 0 for c in chunks)


def test_page_isolation_no_cross_page_chunks() -> None:
    """Assert chunks NEVER cross physical page boundaries under any circumstance."""
    page1_text = (
        "Page One Craft Heritage: Chola bronze icons cast through cire perdue method. "
        "The clay mould is heated until the inner wax liquefies and drains away completely."
    )
    page2_text = (
        "Page Two Tool Maintenance: Steel chisels, flat rasps, and burnishers require oiling. "
        "Never submerge wooden handles into acidic cleaning baths."
    )

    pdf_bytes = build_synthetic_pdf([page1_text, page2_text])
    result = extract_pdf_pages(pdf_bytes)

    assert result.total_pages == 2
    assert len(result.chunks) == 2

    chunk_p1 = result.chunks[0]
    chunk_p2 = result.chunks[1]

    # Verify strict page isolation
    assert chunk_p1.page_number == 1
    assert chunk_p1.chunk_index == 0
    assert "Page One" in chunk_p1.content
    assert "Page Two" not in chunk_p1.content
    assert "chisels" not in chunk_p1.content

    assert chunk_p2.page_number == 2
    assert chunk_p2.chunk_index == 1
    assert "Page Two" in chunk_p2.content
    assert "Page One" not in chunk_p2.content
    assert "Chola bronze" not in chunk_p2.content


def test_chunk_extracted_pages_skips_blank_pages() -> None:
    """Assert chunk_extracted_pages skips blank/scanned pages while preserving global chunk index sequence."""
    pages = [
        ExtractedPDFPage(
            page_number=1,
            text="Page 1: Introduction to Tanjore Gold Foil",
            char_count=40,
            word_count=6,
            status=PDFPageStatus.EXTRACTED,
            has_text=True,
            is_blank_or_scanned=False,
        ),
        ExtractedPDFPage(
            page_number=2,
            text="",
            char_count=0,
            word_count=0,
            status=PDFPageStatus.NO_TEXT,
            has_text=False,
            is_blank_or_scanned=True,
        ),
        ExtractedPDFPage(
            page_number=3,
            text="Page 3: Applying Arabic gum and chalk paste",
            char_count=42,
            word_count=7,
            status=PDFPageStatus.EXTRACTED,
            has_text=True,
            is_blank_or_scanned=False,
        ),
    ]

    chunks = chunk_extracted_pages(pages, target_size=750, overlap=120)

    assert len(chunks) == 2
    # Chunk 0 belongs to Page 1
    assert chunks[0].chunk_index == 0
    assert chunks[0].page_number == 1
    assert "Page 1" in chunks[0].content

    # Chunk 1 belongs to Page 3 (Page 2 was skipped)
    assert chunks[1].chunk_index == 1
    assert chunks[1].page_number == 3
    assert "Page 3" in chunks[1].content


def test_pdf_chunk_immutability_and_validation() -> None:
    """Assert PDFChunk instances are immutable and enforce schema constraints."""
    chunk = PDFChunk(
        chunk_index=0,
        page_number=1,
        content="Immutable chunk text",
        char_count=20,
        word_count=3,
    )

    with pytest.raises(ValidationError):
        chunk.content = "Modified chunk text"  # type: ignore[misc]

    with pytest.raises(ValidationError):
        # Negative chunk_index is forbidden (ge=0)
        PDFChunk(
            chunk_index=-1,
            page_number=1,
            content="Bad index",
            char_count=9,
            word_count=2,
        )


def test_extract_pdf_pages_includes_chunks_by_default() -> None:
    """Assert end-to-end extract_pdf_pages generates chunks automatically."""
    pdf_bytes = build_synthetic_pdf([
        "Lesson 1: Natural Pigment Preparation from Indigo leaves.",
        "Lesson 2: Setting the Warp and Weft on the pit loom.",
    ])

    result = extract_pdf_pages(pdf_bytes)

    assert result.total_pages == 2
    assert result.total_chunks == 2
    assert len(result.chunks) == 2

    assert result.chunks[0].chunk_index == 0
    assert result.chunks[0].page_number == 1
    assert "Indigo" in result.chunks[0].content

    assert result.chunks[1].chunk_index == 1
    assert result.chunks[1].page_number == 2
    assert "pit loom" in result.chunks[1].content

