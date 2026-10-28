from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
NAVY = RGBColor(0x0F,0x2B,0x5B)
WHITE = RGBColor(0xFF,0xFF,0xFF)

def title_slide(title, sub):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    b = s.shapes.add_shape(1, Inches(0), Inches(0), Inches(13.333), Inches(7.5))
    b.fill.solid(); b.fill.fore_color.rgb = NAVY; b.line.fill.background()
    t = s.shapes.add_textbox(Inches(0.8), Inches(2.5), Inches(11.7), Inches(1.5))
    p = t.text_frame.paragraphs[0]; r = p.add_run(); r.text = title; r.font.size = Pt(40); r.font.bold = True; r.font.color.rgb = WHITE
    p.alignment = 1
    t2 = s.shapes.add_textbox(Inches(0.8), Inches(4.2), Inches(11.7), Inches(1.2))
    p2 = t2.text_frame.paragraphs[0]; r2 = p2.add_run(); r2.text = sub; r2.font.size = Pt(18); r2.font.color.rgb = RGBColor(0xBB,0xDD,0xEE)
    p2.alignment = 1

def img_slide(title, img):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    t = s.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(12.3), Inches(0.8))
    p = t.text_frame.paragraphs[0]; r = p.add_run(); r.text = title; r.font.size = Pt(24); r.font.bold = True; r.font.color.rgb = NAVY
    s.shapes.add_picture(img, Inches(0.5), Inches(1.2), width=Inches(12.3))

title_slide("WellNexa AI — UML & System Diagrams", "Code-derived, verified against model.json (1719 checks passed)")
img_slide("Use Case Diagram", "diagrams/use_case_diagram.png")
img_slide("Activity Diagram (Report OCR Pipeline)", "diagrams/activity_diagram.png")
img_slide("Class Diagram", "diagrams/class_diagram.png")
img_slide("System Architecture Diagram", "diagrams/system_architecture.png")
img_slide("ER Diagram", "diagrams/er_diagram.png")
img_slide("Deployment Diagram", "diagrams/deployment_diagram.png")
img_slide("Sequence Diagram", "diagrams/sequence_diagram.png")
img_slide("State Diagram", "diagrams/state_diagram.png")

out = "WellNexa_AI_Diagrams_Presentation.pptx"
prs.save(out)
print("SAVED", out)
