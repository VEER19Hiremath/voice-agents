"""Render docs/how-to-build-a-voice-tutor.md to a notes PDF."""

import re
from pathlib import Path

from reportlab.lib.colors import HexColor, white
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    CondPageBreak,
    HRFlowable,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "how-to-build-a-voice-tutor.md"
OUTPUT = ROOT / "docs" / "conversation-ai-pipeline.pdf"

INK = HexColor("#1C2430")
MUTED = HexColor("#5C6770")
HEAD = HexColor("#0E3A48")
RULE = HexColor("#D5DDE2")
CODE_BG = HexColor("#F3F5F7")
CODE_EDGE = HexColor("#E2E7EB")
TEST_BG = HexColor("#F3F7F4")
TEST_EDGE = HexColor("#C9D9CF")
ROW_ALT = HexColor("#F7F9FA")
HEADER_BG = HexColor("#0E3A48")


def esc(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def inline(text: str) -> str:
    text = esc(text)

    def link(match: re.Match) -> str:
        label, url = match.group(1), match.group(2)
        return (
            f'<link href="{url}" color="#0E3A48"><u>{label}</u></link>'
            f' <font face="Times-Roman" size="8" color="#5C6770">{url}</font>'
        )

    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link, text)
    text = re.sub(
        r"`([^`]+)`",
        r'<font face="Courier" size="8.5">\1</font>',
        text,
    )
    text = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", text)
    return text


def styles() -> dict[str, ParagraphStyle]:
    base = ParagraphStyle(
        "body",
        fontName="Times-Roman",
        fontSize=11,
        leading=15,
        textColor=INK,
        alignment=TA_LEFT,
        spaceAfter=6,
    )
    return {
        "title": ParagraphStyle(
            "title",
            parent=base,
            fontName="Times-Bold",
            fontSize=22,
            leading=26,
            textColor=HEAD,
            spaceAfter=8,
        ),
        "h2": ParagraphStyle(
            "h2",
            parent=base,
            fontName="Times-Bold",
            fontSize=14,
            leading=18,
            textColor=HEAD,
            spaceBefore=12,
            spaceAfter=6,
        ),
        "h3": ParagraphStyle(
            "h3",
            parent=base,
            fontName="Times-Bold",
            fontSize=12,
            leading=16,
            textColor=HEAD,
            spaceBefore=8,
            spaceAfter=4,
        ),
        "body": base,
        "bullet": ParagraphStyle(
            "bullet",
            parent=base,
            leftIndent=12,
            bulletIndent=0,
            spaceAfter=3,
        ),
        "code": ParagraphStyle(
            "code",
            fontName="Courier",
            fontSize=8,
            leading=11,
            textColor=INK,
            leftIndent=0,
            spaceBefore=0,
            spaceAfter=0,
        ),
        "test": ParagraphStyle(
            "test",
            parent=base,
            fontSize=10.5,
            leading=14,
            textColor=INK,
        ),
        "footer": ParagraphStyle(
            "footer",
            fontName="Times-Roman",
            fontSize=8,
            textColor=MUTED,
            alignment=TA_LEFT,
        ),
        "th": ParagraphStyle(
            "th",
            fontName="Times-Bold",
            fontSize=9,
            leading=12,
            textColor=white,
        ),
        "td": ParagraphStyle(
            "td",
            fontName="Times-Roman",
            fontSize=9,
            leading=12,
            textColor=INK,
        ),
    }


def wrap_code_line(line: str, width: int = 92) -> list[str]:
    if len(line) <= width:
        return [line]
    indent = len(line) - len(line.lstrip(" "))
    pad = " " * (indent + 4)
    pieces: list[str] = []
    rest = line
    while len(rest) > width:
        cut = rest.rfind(" ", indent + 8, width)
        if cut == -1:
            cut = width
        pieces.append(rest[:cut].rstrip())
        rest = pad + rest[cut:].lstrip()
    pieces.append(rest)
    return pieces


def code_block(lines: list[str], style: ParagraphStyle):
    wrapped: list[str] = []
    for line in lines:
        wrapped.extend(wrap_code_line(line.replace("\t", "    ")))
    text = "\n".join(wrapped) if wrapped else " "
    block = Preformatted(text, style)
    table = Table([[block]], colWidths=[170 * mm])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), CODE_BG),
                ("BOX", (0, 0), (-1, -1), 0.4, CODE_EDGE),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return table


def markdown_table(rows: list[list[str]], s: dict[str, ParagraphStyle]):
    header = [Paragraph(inline(cell), s["th"]) for cell in rows[0]]
    body = [[Paragraph(inline(cell), s["td"]) for cell in row] for row in rows[1:]]
    data = [header, *body]
    available = 170 * mm
    mins: list[float] = []
    prefs: list[float] = []
    for col_index in range(len(rows[0])):
        token_w = 0.0
        full_w = 0.0
        for row in rows:
            raw = row[col_index] if col_index < len(row) else ""
            for span in re.findall(r"`([^`]+)`", raw):
                for token in span.split():
                    token_w = max(token_w, stringWidth(token, "Courier", 8.5))
            plain = re.sub(r"`[^`]+`", " ", raw)
            for token in plain.split():
                token_w = max(token_w, stringWidth(token, "Times-Roman", 9))
            full_w = max(full_w, stringWidth(plain.replace("`", ""), "Times-Roman", 9))
        header_w = stringWidth(rows[0][col_index], "Times-Bold", 9)
        token_w = max(token_w, header_w)
        mins.append(token_w + 16)
        prefs.append(max(token_w + 16, min(full_w + 16, 95 * mm)))
    overflow = sum(prefs) - available
    if overflow > 0:
        flex = [max(0.0, pref - minimum) for pref, minimum in zip(prefs, mins)]
        flex_total = sum(flex) or 1.0
        prefs = [
            pref - overflow * (room / flex_total) for pref, room in zip(prefs, flex)
        ]
    table = Table(data, colWidths=prefs, repeatRows=1)
    commands = [
        ("BACKGROUND", (0, 0), (-1, 0), HEADER_BG),
        ("TEXTCOLOR", (0, 0), (-1, 0), white),
        ("FONTNAME", (0, 0), (-1, 0), "Times-Bold"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.3, RULE),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    for i in range(1, len(data)):
        if i % 2 == 0:
            commands.append(("BACKGROUND", (0, i), (-1, i), ROW_ALT))
    table.setStyle(TableStyle(commands))
    return table


def test_box(text: str, style: ParagraphStyle):
    paragraph = Paragraph(inline(text), style)
    table = Table([[paragraph]], colWidths=[170 * mm])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), TEST_BG),
                ("BOX", (0, 0), (-1, -1), 0.6, TEST_EDGE),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return table


def parse(markdown: str, s: dict[str, ParagraphStyle]):
    flow = []
    lines = markdown.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        if stripped == "---":
            flow.append(Spacer(1, 2 * mm))
            flow.append(HRFlowable(width="100%", thickness=0.4, color=RULE, spaceAfter=2))
            i += 1
            continue

        if stripped.startswith("```"):
            i += 1
            block = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                block.append(lines[i].rstrip())
                i += 1
            flow.append(Spacer(1, 1.5 * mm))
            flow.append(code_block(block, s["code"]))
            flow.append(Spacer(1, 2.5 * mm))
            i += 1
            continue

        if stripped.startswith("|"):
            raw = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                raw.append(lines[i].strip())
                i += 1
            rows = []
            for raw_line in raw:
                if re.match(r"^\|\s*-+", raw_line):
                    continue
                cells = [cell.strip() for cell in raw_line.strip("|").split("|")]
                rows.append(cells)
            if rows:
                flow.append(Spacer(1, 1 * mm))
                flow.append(markdown_table(rows, s))
                flow.append(Spacer(1, 2 * mm))
            continue

        if stripped.startswith("# "):
            flow.append(Paragraph(inline(stripped[2:]), s["title"]))
            flow.append(HRFlowable(width="100%", thickness=1, color=HEAD, spaceBefore=1, spaceAfter=8))
            i += 1
            continue

        if stripped.startswith("## "):
            flow.append(CondPageBreak(28 * mm))
            flow.append(Paragraph(inline(stripped[3:]), s["h2"]))
            i += 1
            continue

        if stripped.startswith("### "):
            flow.append(Paragraph(inline(stripped[4:]), s["h3"]))
            i += 1
            continue

        if stripped.startswith("**Test.**"):
            flow.append(Spacer(1, 1 * mm))
            flow.append(test_box(stripped, s["test"]))
            flow.append(Spacer(1, 2 * mm))
            i += 1
            continue

        if re.match(r"^[-*] ", stripped):
            items = []
            while i < len(lines) and re.match(r"^[-*] ", lines[i].strip()):
                items.append(lines[i].strip()[2:])
                i += 1
            for item in items:
                flow.append(Paragraph("•  " + inline(item), s["bullet"]))
            flow.append(Spacer(1, 1 * mm))
            continue

        if re.match(r"^\d+\. ", stripped):
            while i < len(lines) and re.match(r"^\d+\. ", lines[i].strip()):
                number, text = lines[i].strip().split(". ", 1)
                flow.append(Paragraph(f"{number}.  {inline(text)}", s["bullet"]))
                i += 1
            flow.append(Spacer(1, 1 * mm))
            continue

        paragraph = [stripped]
        i += 1
        while i < len(lines):
            nxt = lines[i].strip()
            if (
                not nxt
                or nxt.startswith("#")
                or nxt.startswith("```")
                or nxt.startswith("|")
                or nxt.startswith("**Test.**")
                or nxt == "---"
                or re.match(r"^[-*] ", nxt)
                or re.match(r"^\d+\. ", nxt)
            ):
                break
            paragraph.append(nxt)
            i += 1
        flow.append(Paragraph(inline(" ".join(paragraph)), s["body"]))

    return flow


def draw_footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(RULE)
    canvas.setLineWidth(0.4)
    y = 12 * mm
    canvas.line(18 * mm, y + 4 * mm, A4[0] - 18 * mm, y + 4 * mm)
    canvas.setFillColor(MUTED)
    canvas.setFont("Times-Roman", 8)
    canvas.drawString(18 * mm, y, "Conversation AI pipeline")
    canvas.drawRightString(A4[0] - 18 * mm, y, str(doc.page))
    canvas.restoreState()


def main() -> None:
    markdown = SOURCE.read_text(encoding="utf-8")
    s = styles()
    doc = SimpleDocTemplate(
        str(OUTPUT),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=18 * mm,
        title="Conversation AI pipeline",
        author="Call Flow Students",
    )
    story = parse(markdown, s)
    doc.build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)
    print(OUTPUT)


if __name__ == "__main__":
    main()
