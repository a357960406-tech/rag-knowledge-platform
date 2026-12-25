"""生成明确标注为虚构数据的家装演示资料，不写入应用数据库。"""
from pathlib import Path

import pymupdf
from docx import Document
from openpyxl import Workbook


DEST = Path(__file__).resolve().parents[2] / "frontend-prototype" / "public" / "demo"
DEST.mkdir(parents=True, exist_ok=True)

pdf = pymupdf.open()
page = pdf.new_page()
text = """家装施工规范（虚构演示资料）

第一章 卫生间防水施工
1.1 基层应保持平整、清洁和干燥，管根、墙角应先做加强处理。
1.2 涂刷防水材料时，应按产品说明分遍施工，确保覆盖连续。

第二章 防水验收
2.1 表面应无明显漏涂、起泡或破损，重点检查墙角及管根。
2.2 完工后应进行闭水检查，观察期间及结束后检查楼下对应部位是否渗漏。
2.3 验收记录应包含施工部位、检查时间、检查结果和责任人。

本文件仅用于产品演示，内容虚构，不作为实际施工或验收依据。"""
page.insert_textbox(pymupdf.Rect(54, 54, 540, 790), text, fontname="china-s", fontsize=12, lineheight=1.6)
pdf.save(DEST / "家装施工规范-演示.pdf")
pdf.close()

book = Workbook()
sheet = book.active
sheet.title = "演示报价"
for row in [
    ["项目", "单位", "单价（虚构）", "说明", "版本"],
    ["卫生间防水施工", "平方米", 80, "含基础防水涂刷；不含基层修复", "演示版 1.0"],
    ["防水基层修复", "平方米", 35, "以现场情况为准", "演示版 1.0"],
    ["闭水检查", "次", 100, "仅用于示例，非实际报价", "演示版 1.0"],
]:
    sheet.append(row)
sheet.column_dimensions["A"].width = 24
sheet.column_dimensions["D"].width = 42
book.save(DEST / "装修报价表-演示.xlsx")

doc = Document()
doc.add_heading("装修合同条款（虚构演示资料）", 0)
for title, content in [
    ("第一条 服务范围", "施工方按双方确认的施工项目及材料清单提供服务。"),
    ("第二条 防水验收", "卫生间防水完成后，双方应核对检查结果并形成验收记录。"),
    ("第三条 售后处理", "客户发现与施工有关的问题，可向服务方反馈，由服务方核实并安排处理。"),
]:
    doc.add_heading(title, level=1)
    doc.add_paragraph(content)
doc.add_paragraph("本文件仅供产品演示，内容虚构，不构成法律意见或实际合同。")
doc.save(DEST / "装修合同-演示.docx")

for filename, title, sections in [
    ("装修施工合同范本-演示.docx", "装修施工合同范本（虚构示例）", [
        ("第一条 合同范围", "甲方委托乙方按照双方确认的施工清单和图纸完成住宅装修。材料品牌、规格和数量以附件清单为准；任何变更须经双方书面确认。"),
        ("第二条 工期与变更", "开工与竣工时间以双方签署的项目计划为准。因设计变更、材料到货或现场条件变化影响工期时，双方应记录原因并确认调整。"),
        ("第三条 付款与结算", "合同价款、付款节点及增减项结算方法以双方签署的报价清单为准。未经确认的增项不得作为自动结算依据。"),
        ("第四条 隐蔽工程验收", "水电、防水等隐蔽工程完成后，乙方应通知甲方验收并留存记录；验收通过后方可进入下一工序。"),
        ("第五条 保修与争议", "保修范围和期限以双方签署的保修约定及适用规则为准。双方对工程质量或结算有异议时，应保留记录并协商处理。"),
    ]),
    ("装修增项变更协议-演示.docx", "装修增项变更协议（虚构示例）", [
        ("第一条 变更项目", "双方应列明变更位置、施工内容、材料规格和工程量，说明原合同中对应的项目。"),
        ("第二条 费用与工期", "新增或减少费用由双方根据书面报价确认；工期是否调整及调整天数须在施工前书面约定。"),
        ("第三条 确认与生效", "变更事项经双方确认后作为原合同附件；未经确认的报价不代表最终结算金额。"),
    ]),
    ("装修售后保修约定-演示.docx", "装修售后保修约定（虚构示例）", [
        ("第一条 反馈与受理", "客户可提供问题位置、发现时间、现场照片和联系方式，服务人员登记后核实责任与处理范围。"),
        ("第二条 处理安排", "经核实属于约定保修范围的，双方协商维修时间与方案；涉及非施工原因的情况另行确认。"),
        ("第三条 完成确认", "维修完成后记录处理过程、使用材料及客户确认结果。具体期限和责任以正式合同及适用规则为准。"),
    ]),
]:
    sample = Document()
    sample.add_heading(title, 0)
    for heading, body in sections:
        sample.add_heading(heading, level=1)
        sample.add_paragraph(body)
    sample.add_paragraph("本文件为虚构产品演示资料，不构成法律意见或实际合同。")
    sample.save(DEST / filename)
