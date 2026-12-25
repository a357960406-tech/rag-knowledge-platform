from io import BytesIO

from docx import Document
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

router = APIRouter(prefix='/builtin-tools', tags=['builtin-tools'])


class WordInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=200000)


def build_word(payload: WordInput) -> BytesIO:
    document = Document()
    document.add_heading(payload.title, 0)
    for line in payload.content.splitlines():
        if line.startswith('### '):
            document.add_heading(line[4:], level=3)
        elif line.startswith('## '):
            document.add_heading(line[3:], level=2)
        elif line.startswith('# '):
            document.add_heading(line[2:], level=1)
        elif line.startswith('- '):
            document.add_paragraph(line[2:], style='List Bullet')
        else:
            document.add_paragraph(line)
    buffer = BytesIO()
    document.save(buffer)
    buffer.seek(0)
    return buffer


@router.post('/word')
def export_word(payload: WordInput):
    return StreamingResponse(build_word(payload), media_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document', headers={'Content-Disposition':'attachment; filename="report.docx"'})
