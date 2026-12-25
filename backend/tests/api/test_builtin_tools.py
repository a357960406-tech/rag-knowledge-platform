from io import BytesIO
from docx import Document


def test_word_export_without_external_model(client):
    response = client.post('/api/v1/builtin-tools/word', json={'title':'业务报告', 'content':'# 项目概况\n本周已完成部署。\n- 后续持续跟踪'})
    assert response.status_code == 200
    assert response.headers['content-type'].startswith('application/vnd.openxmlformats')
    document = Document(BytesIO(response.content))
    assert [p.text for p in document.paragraphs] == ['业务报告', '项目概况', '本周已完成部署。', '后续持续跟踪']
    assert document.paragraphs[1].style.name == 'Heading 1'
    assert client.post('/api/v1/builtin-tools/word', json={'title':'', 'content':'测试'}).status_code == 422
