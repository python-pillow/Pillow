from __future__ import annotations

import time
import zlib
from io import BytesIO

import pytest

from PIL.PdfParser import (
    MAX_NESTING,
    IndirectObjectDef,
    IndirectReference,
    PdfArray,
    PdfBinary,
    PdfDict,
    PdfFormatError,
    PdfName,
    PdfParser,
    PdfStream,
    XrefTable,
    decode_text,
    encode_text,
    pdf_repr,
)

from .helper import timeout_unless_slower_valgrind

TYPE_CHECKING = False
if TYPE_CHECKING:
    from pathlib import Path


def test_xref_table_delete() -> None:
    table = XrefTable()
    table[5] = (0, 1)
    assert 5 in table
    assert table[5] == (0, 1)
    assert len(table) == 1

    del table[5]

    assert 5 not in table
    with pytest.raises(KeyError):
        table[5]
    assert len(table) == 0


def test_text_encode_decode() -> None:
    assert encode_text("abc") == b"\xfe\xff\x00a\x00b\x00c"
    assert decode_text(b"\xfe\xff\x00a\x00b\x00c") == "abc"
    assert decode_text(b"abc") == "abc"
    assert decode_text(b"\x1b a \x1c") == "\u02d9 a \u02dd"


def test_indirect_refs() -> None:
    assert IndirectReference(1, 2) == IndirectReference(1, 2)
    assert IndirectReference(1, 2) != IndirectReference(1, 3)
    assert IndirectReference(1, 2) != IndirectObjectDef(1, 2)
    assert IndirectReference(1, 2) != (1, 2)
    assert IndirectObjectDef(1, 2) == IndirectObjectDef(1, 2)
    assert IndirectObjectDef(1, 2) != IndirectObjectDef(1, 3)
    assert IndirectObjectDef(1, 2) != IndirectReference(1, 2)
    assert IndirectObjectDef(1, 2) != (1, 2)


def test_parsing() -> None:
    assert PdfParser.interpret_name(b"Name#23Hash") == b"Name#Hash"
    assert PdfParser.interpret_name(b"Name#23Hash", as_text=True) == "Name#Hash"
    assert PdfParser.get_value(b"1 2 R ", 0) == (IndirectReference(1, 2), 5)
    assert PdfParser.get_value(b"true[", 0) == (True, 4)
    assert PdfParser.get_value(b"false%", 0) == (False, 5)
    assert PdfParser.get_value(b"null<", 0) == (None, 4)
    assert PdfParser.get_value(b"%cmt\n %cmt\n 123\n", 0) == (123, 15)
    assert PdfParser.get_value(b"<901FA3>", 0) == (b"\x90\x1f\xa3", 8)
    assert PdfParser.get_value(b"asd < 9 0 1 f A > qwe", 3) == (b"\x90\x1f\xa0", 17)
    assert PdfParser.get_value(b"(asd)", 0) == (b"asd", 5)
    assert PdfParser.get_value(b"(asd(qwe)zxc)zzz(aaa)", 0) == (b"asd(qwe)zxc", 13)
    assert PdfParser.get_value(b"(Two \\\nwords.)", 0) == (b"Two words.", 14)
    assert PdfParser.get_value(b"(Two\nlines.)", 0) == (b"Two\nlines.", 12)
    assert PdfParser.get_value(b"(Two\r\nlines.)", 0) == (b"Two\nlines.", 13)
    assert PdfParser.get_value(b"(Two\\nlines.)", 0) == (b"Two\nlines.", 13)
    assert PdfParser.get_value(b"(One\\(paren).", 0) == (b"One(paren", 12)
    assert PdfParser.get_value(b"(One\\)paren).", 0) == (b"One)paren", 12)
    assert PdfParser.get_value(b"(\\0053)", 0) == (b"\x053", 7)
    assert PdfParser.get_value(b"(\\053)", 0) == (b"\x2b", 6)
    assert PdfParser.get_value(b"(\\53)", 0) == (b"\x2b", 5)
    assert PdfParser.get_value(b"(\\53a)", 0) == (b"\x2ba", 6)
    assert PdfParser.get_value(b"(\\1111)", 0) == (b"\x491", 7)
    assert PdfParser.get_value(b" 123 (", 0) == (123, 4)
    assert PdfParser.get_value(b" 123.4 %", 0)[0] == pytest.approx(123.4)
    assert PdfParser.get_value(b" 123.4 %", 0)[1] == 6
    with pytest.raises(PdfFormatError):
        PdfParser.get_value(b"]", 0)
    with pytest.raises(PdfFormatError, match="key must be a name"):
        PdfParser.get_value(b"<<true[]>>", 0)
    d = PdfParser.get_value(b"<</Name (value) /N /V>>", 0)[0]
    assert isinstance(d, PdfDict)
    assert len(d) == 2
    assert d.Name == "value"
    assert d[b"Name"] == b"value"
    assert d.N == PdfName("V")
    a = PdfParser.get_value(b"[/Name (value) /N /V]", 0)[0]
    assert isinstance(a, list)
    assert len(a) == 4
    assert a[0] == PdfName("Name")
    s = PdfParser.get_value(
        b"<</Name (value) /Length 5>>\nstream\nabcde\nendstream<<...", 0
    )[0]
    with pytest.raises(PdfFormatError, match="bad or missing Length in stream dict"):
        PdfParser.get_value(b"<</Name (value) /Length -1>>\nstream\n", 0)
    assert isinstance(s, PdfStream)
    assert s.dictionary.Name == "value"
    assert s.decode() == b"abcde"
    for name in ["CreationDate", "ModDate"]:
        for date, value in {
            b"20180729214124": "20180729214124",
            b"D:20180729214124": "20180729214124",
            b"D:2018072921": "20180729210000",
            b"D:20180729214124Z": "20180729214124",
            b"D:20180729214124+08": "20180729134124",
            b"D:20180729214124+08'30": "20180729131124",
            b"D:20180729214124+08'00'": "20180729134124",
            b"D:20180729214124-05'00'": "20180730024124",
        }.items():
            b = b"<</" + name.encode() + b" (" + date + b")>>"
            d = PdfParser.get_value(b, 0)[0]
            assert time.strftime("%Y%m%d%H%M%S", getattr(d, name)) == value


def test_max_nesting() -> None:
    data = b"<</Name" + b"[" * 1000 + b"]" * 1000 + b">>"

    # Test get_value default
    PdfParser.get_value(data, 0)

    # Test read_indirect default
    b = BytesIO()
    with PdfParser(f=b, mode="wb") as pdf:
        pdf.start_writing()
        pdf.write_header()

        pdf.write_catalog()
        pdf.write_xref_and_trailer()

    ref = IndirectObjectDef(1, 0)
    with PdfParser(f=b) as pdf:
        pdf.buf = b" " * 9 + b"1 0 obj" + data + b"endobj"
        pdf.read_indirect(ref)


def test_pdfstream_flatedecode() -> None:
    d = PdfDict({b"Filter": b"FlateDecode"})
    buf = zlib.compress(b"test")
    s = PdfStream(d, buf)
    assert s.decode() == b"test"

    with pytest.raises(ValueError, match="Decompressed data too large"):
        s.decode(3)


def test_pdf_repr() -> None:
    assert bytes(IndirectReference(1, 2)) == b"1 2 R"
    assert bytes(IndirectObjectDef(*IndirectReference(1, 2))) == b"1 2 obj"
    assert bytes(PdfName(b"Name#Hash")) == b"/Name#23Hash"
    assert bytes(PdfName("Name#Hash")) == b"/Name#23Hash"
    assert bytes(PdfDict({b"Name": IndirectReference(1, 2)})) == b"<<\n/Name 1 2 R\n>>"
    assert bytes(PdfDict({"Name": IndirectReference(1, 2)})) == b"<<\n/Name 1 2 R\n>>"
    assert pdf_repr(IndirectReference(1, 2)) == b"1 2 R"
    assert pdf_repr(IndirectObjectDef(*IndirectReference(1, 2))) == b"1 2 obj"
    assert pdf_repr(PdfName(b"Name#Hash")) == b"/Name#23Hash"
    assert pdf_repr(PdfName("Name#Hash")) == b"/Name#23Hash"
    assert (
        pdf_repr(PdfDict({b"Name": IndirectReference(1, 2)})) == b"<<\n/Name 1 2 R\n>>"
    )
    assert (
        pdf_repr(PdfDict({"Name": IndirectReference(1, 2)})) == b"<<\n/Name 1 2 R\n>>"
    )
    assert pdf_repr(123) == b"123"
    assert pdf_repr(True) == b"true"
    assert pdf_repr(False) == b"false"
    assert pdf_repr(None) == b"null"
    assert pdf_repr(b"a)/b\\(c") == rb"(a\)/b\\\(c)"
    assert pdf_repr(b"\r") == b"(\\r)"
    assert pdf_repr([123, True, {"a": PdfName(b"b")}]) == b"[ 123 true <<\n/a /b\n>> ]"
    assert pdf_repr(PdfBinary(b"\x90\x1f\xa0")) == b"<901FA0>"


def test_linearize_page_tree() -> None:
    b = BytesIO()
    with PdfParser(f=b, mode="wb") as pdf:
        pdf.start_writing()
        pdf.write_header()

        pages_id = pdf.next_object_id(0)
        page_ids = [pdf.next_object_id(0) for _ in range(3)]
        for page_id in page_ids:
            pdf.write_page(page_id)
        pdf.write_obj(
            pages_id,
            Type=PdfName(b"Pages"),
            Count=2,
            Kids=[page_ids[0], page_ids[1]],
        )

        pdf.pages = [pages_id, page_ids[2]]
        pdf.write_catalog()
        pdf.write_xref_and_trailer()

    with PdfParser(f=b) as pdf:
        assert pdf.linearize_page_tree() == page_ids


def test_linearize_page_tree_duplicate_reference() -> None:
    b = BytesIO()
    with PdfParser(f=b, mode="wb") as pdf:
        pdf.start_writing()
        pdf.write_header()

        pages_ids = [pdf.next_object_id(0) for _ in range(2)]
        pdf.write_obj(
            pages_ids[0], Type=PdfName(b"Pages"), Count=1, Kids=[pages_ids[1]]
        )
        pdf.write_obj(
            pages_ids[1], Type=PdfName(b"Pages"), Count=1, Kids=[pages_ids[0]]
        )

        pdf.write_catalog()
        pdf.write_xref_and_trailer()

    with PdfParser(f=b) as pdf:
        with pytest.raises(PdfFormatError, match="cyclic or duplicate reference"):
            pdf.linearize_page_tree(
                PdfDict({b"Type": b"Pages", b"Kids": [pages_ids[0]]})
            )

    with PdfParser(f=b, mode="wb") as pdf:
        pdf.start_writing()
        pdf.write_header()

        pdf.write_catalog()
        pdf.write_xref_and_trailer()

    with PdfParser(f=b) as pdf:
        pdf.page_tree_root[b"Kids"] = [pdf.pages_ref]
        with pytest.raises(PdfFormatError, match="cyclic or duplicate reference"):
            pdf.linearize_page_tree()


def test_linearize_page_tree_deep() -> None:
    # A deep, but acyclic, page tree should not exhaust the call stack
    b = BytesIO()
    with PdfParser(f=b, mode="wb") as pdf:
        pdf.start_writing()
        pdf.write_header()

        pages_ids = [pdf.next_object_id(0) for _ in range(2000)]
        page_id = pdf.next_object_id(0)
        pdf.write_page(page_id)
        for i, pages_id in enumerate(pages_ids):
            kid = pages_ids[i + 1] if i + 1 < len(pages_ids) else page_id
            pdf.write_obj(pages_id, Type=PdfName(b"Pages"), Count=1, Kids=[kid])

        pdf.pages = [pages_ids[0]]
        pdf.write_catalog()
        pdf.write_xref_and_trailer()

    with PdfParser(f=b) as pdf:
        assert pdf.pages == [page_id]


@timeout_unless_slower_valgrind(1)
def test_write_catalog_loop() -> None:
    b = BytesIO()
    with PdfParser(f=b, mode="wb") as pdf:
        pdf.start_writing()
        pdf.write_header()

        page_ids = [pdf.next_object_id(0) for _ in range(2)]
        pdf.write_page(page_ids[0], Parent=page_ids[1])
        pdf.write_page(page_ids[1], Parent=page_ids[0])

        pdf.pages = [page_ids[0], page_ids[1]]
        pdf.write_catalog()
        pdf.write_xref_and_trailer()

    with PdfParser(f=b) as pdf:
        pdf.start_writing()
        pdf.write_header()
        pdf.write_catalog()


def test_duplicate_xref_entry() -> None:
    pdf = PdfParser("Tests/images/duplicate_xref_entry.pdf")
    assert pdf.xref_table.existing_entries[6][0] == 1197
    pdf.close()


def test_trailer_loop() -> None:
    with pytest.raises(PdfFormatError, match="trailer loop found"):
        PdfParser("Tests/images/trailer_loop.pdf")


def test_long_trailer_chain(tmp_path: Path) -> None:
    b = BytesIO()
    with PdfParser(f=b, mode="wb") as pdf:
        pdf.start_writing()
        pdf.write_header()

        pdf.write_catalog()
        for _ in range(1000):
            pdf.write_xref_and_trailer()
        pdf.write_xref_and_trailer()

    with PdfParser(f=b) as pdf:
        pass


def test_pdf_repr_max_nesting() -> None:
    x = PdfArray([0])
    for _ in range(MAX_NESTING - 2):
        x = PdfArray([x])
    pdf_repr(x)

    x = PdfArray([x])
    with pytest.raises(PdfFormatError, match="maximum nesting depth exceeded"):
        pdf_repr(x)


def test_read_indirect_missing_object() -> None:
    b = BytesIO()
    with PdfParser(f=b, mode="wb") as pdf:
        pdf.start_writing()
        pdf.write_header()

        pdf.write_catalog()
        pdf.write_xref_and_trailer()

    with PdfParser(f=b) as pdf:
        with pytest.raises(
            PdfFormatError, match="object ID 999 not found in xref table"
        ):
            pdf.read_indirect(IndirectReference(999, 0))


def test_write_catalog_missing_parent() -> None:
    b = BytesIO()
    with PdfParser(f=b, mode="wb") as pdf:
        pdf.start_writing()
        pdf.write_header()

        page_id = pdf.next_object_id(0)
        pdf.write_page(page_id, Parent=IndirectReference(999, 0))
        pdf.pages = [page_id]
        pdf.write_catalog()
        pdf.write_xref_and_trailer()

    with PdfParser(f=b) as pdf:
        pdf.start_writing()
        pdf.write_header()
        pdf.write_catalog()
        pdf.write_xref_and_trailer()


@pytest.mark.parametrize(
    "data, expected",
    [
        (b"(\\8)", b"8"),
        (b"(\\9)", b"9"),
        (b"(\\08)", b"\x008"),
        (b"(\\400)", b"\x00"),
        (b"(\\401)", b"\x01"),
        (b"(\\777)", b"\xff"),
        (b"(\\a)", b"a"),
        (b"(a\\\rb)", b"ab"),
        (b"(a\\\r\nb)", b"ab"),
        (b"(a\\\\b)", b"a\\b"),
    ],
)
def test_literal_string_escapes(data: bytes, expected: bytes) -> None:
    assert PdfParser.get_value(data, 0) == (expected, len(data))
