"""Reusable in-memory PDF test fixtures for Stage 9A inspection and forensics suites."""

from io import BytesIO

import pikepdf


def build_minimal_clean_pdf(*, pages: int = 1) -> bytes:
    """Create a valid PDF without DocInfo or XMP metadata."""
    pdf = pikepdf.Pdf.new()
    for _ in range(pages):
        pdf.add_blank_page()
    # Explicitly clear any auto-added trailer Info keys so docinfo is absent.
    if "/Info" in pdf.trailer:
        del pdf.trailer["/Info"]
    buf = BytesIO()
    pdf.save(buf)
    return buf.getvalue()


def build_metadata_rich_pdf(
    *,
    include_custom_info: bool = True,
    include_catalog_xmp: bool = True,
    include_extra_streams: bool = False,
    include_attachments: int = 0,
    xmp_override: bytes | None = None,
) -> bytes:
    """Create a PDF populated with DocInfo, optional custom fields, XMP, and attachments."""
    pdf = pikepdf.Pdf.new()
    page = pdf.add_blank_page()

    pdf.docinfo["/Title"] = "Forensic Sample Document"
    pdf.docinfo["/Author"] = "Alice Researcher"
    pdf.docinfo["/Subject"] = "Metadata Audit"
    pdf.docinfo["/Keywords"] = "pdf, audit; xmp"
    pdf.docinfo["/Creator"] = "MRL Fixture Builder"
    pdf.docinfo["/Producer"] = "pikepdf Test Producer"
    pdf.docinfo["/CreationDate"] = "D:20261201102030Z"
    pdf.docinfo["/ModDate"] = "D:20261202112233Z"
    pdf.docinfo["/Trapped"] = pikepdf.Name("/False")

    if include_custom_info:
        pdf.docinfo["/Department"] = "Digital Forensics Lab"
        pdf.docinfo["/CaseReference"] = "CASE-9A-001"

    if include_catalog_xmp or xmp_override is not None:
        packet = xmp_override or (
            b'<?xpacket begin="" id="W5M0MpCehiHzreSzNTczkc9d"?>\n'
            b'<x:xmpmeta xmlns:x="adobe:ns:meta/">\n'
            b'  <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">\n'
            b'    <rdf:Description rdf:about=""\n'
            b'        xmlns:dc="http://purl.org/dc/elements/1.1/"\n'
            b'        xmlns:xmp="http://ns.adobe.com/xap/1.0/"\n'
            b'        xmlns:pdf="http://ns.adobe.com/pdf/1.3/"\n'
            b'        pdf:Producer="pikepdf Test Producer"\n'
            b'        xmp:CreatorTool="MRL Suite"\n'
            b'        xmp:CreateDate="2026-12-01T10:20:30Z"\n'
            b'        xmp:ModifyDate="2026-12-02T11:22:33Z">\n'
            b'      <dc:title><rdf:Alt><rdf:li xml:lang="en">Forensic Sample Document</rdf:li></rdf:Alt></dc:title>\n'
            b'      <dc:creator><rdf:Seq><rdf:li>Alice Researcher</rdf:li></rdf:Seq></dc:creator>\n'
            b"    </rdf:Description>\n"
            b"  </rdf:RDF>\n"
            b"</x:xmpmeta>\n"
            b'<?xpacket end="w"?>'
        )
        cat_meta = pdf.make_stream(packet)
        cat_meta["/Type"] = pikepdf.Name("/Metadata")
        cat_meta["/Subtype"] = pikepdf.Name("/XML")
        pdf.Root["/Metadata"] = cat_meta

    if include_extra_streams:
        page_meta = pdf.make_stream(b"<x:xmpmeta xmlns:x='adobe:ns:meta/'/>")
        page_meta["/Type"] = pikepdf.Name("/Metadata")
        page_meta["/Subtype"] = pikepdf.Name("/XML")
        page["/Metadata"] = page_meta
        page["/PieceInfo"] = pikepdf.Dictionary(
            {"/VendorTool": pikepdf.Dictionary({"/PrivateBlob": "meta"})}
        )

    for idx in range(include_attachments):
        pdf.attachments[f"attachment_{idx + 1}.txt"] = (
            f"Embedded file payload #{idx + 1}".encode("utf-8")
        )

    buf = BytesIO()
    pdf.save(buf)
    return buf.getvalue()


def build_incremental_update_pdf() -> bytes:
    """Create a valid PDF saved once, then appended via an incremental update."""
    initial = build_metadata_rich_pdf(
        include_custom_info=False,
        include_catalog_xmp=False,
    )
    with pikepdf.open(BytesIO(initial)) as pdf:
        pdf.docinfo["/Author"] = "Updated Author Revision 2"
        out = BytesIO()
        # Preserve original stream and write incremental update
        out.write(initial)
        pdf.save(BytesIO())  # ensure clean state not needed for append; use pikepdf incremental API:
    # Rebuild genuinely via pikepdf in-memory incremental rewrite using allow_overwriting_input pattern via BytesIO copy
    buf = BytesIO(initial)
    with pikepdf.open(buf) as pdf2:
        pdf2.docinfo["/Author"] = "Updated Author Revision 2"
        # Save onto a second BytesIO seeded cleanly? Wait: pikepdf saves incremental only if opened file matches write target?
        # Easier & authentic: craft two-revision incremental append manually from pikepdf's actual saved xref!
        pass
    rev1_buf = BytesIO()
    with pikepdf.open(BytesIO(initial)) as p1:
        p1.save(rev1_buf)
    rev1_bytes = rev1_buf.getvalue()

    # Extract prev startxref offset cleanly
    marker = b"startxref"
    pos = rev1_bytes.rfind(marker)
    assert pos != -1
    prev_xref_offset = int(rev1_bytes[pos + len(marker) :].split()[0])

    with pikepdf.open(BytesIO(rev1_bytes)) as p1_read:
        next_obj_num = len(p1_read.objects) + 5

    # Construct valid minimal incremental update appending a new Info dict pointing /Prev to rev1
    append_offset = len(rev1_bytes)
    new_info = (
        f"{next_obj_num} 0 obj\n"
        f"<< /Author (Updated Author Revision 2) /Title (Revision 2) >>\n"
        f"endobj\n"
    ).encode("ascii")
    xref_offset = append_offset + len(new_info)
    xref_block = (
        f"xref\n"
        f"{next_obj_num} 1\n"
        f"{append_offset:010d} 00000 n \n"
        f"trailer\n"
        f"<< /Size {next_obj_num + 1} /Root 1 0 R /Info {next_obj_num} 0 R /Prev {prev_xref_offset} >>\n"
        f"startxref\n"
        f"{xref_offset}\n"
        f"%%EOF\n"
    ).encode("ascii")
    return rev1_bytes + new_info + xref_block
