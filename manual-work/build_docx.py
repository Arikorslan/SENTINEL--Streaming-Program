from pathlib import Path
import re
from PIL import Image
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT

ROOT=Path('/home/user/manual-work')
OUT=Path('/home/user/Sentinel-CCTV-User-Manual-v0.1.9.docx')
NAVY='112F3E';TEAL='087E74';GRAY='607583';LIGHT='EDF4F6';TEXT='253746'
pages=[]
for block in (ROOT/'content.md').read_text().split('@page|')[1:]:
 head,body=block.split('\n',1);section,title,subtitle=head.split('|',2)
 pages.append(dict(section=section,title=title,subtitle=subtitle,body=body.strip()))
doc=Document();sec=doc.sections[0]
sec.page_width=Pt(595.28);sec.page_height=Pt(841.89)
sec.top_margin=Pt(46);sec.bottom_margin=Pt(48);sec.left_margin=Pt(46);sec.right_margin=Pt(46)
sec.header_distance=Pt(23);sec.footer_distance=Pt(23)
sec.different_first_page_header_footer=True
CW=503.28
styles=doc.styles
normal=styles['Normal'];normal.font.name='Arial';normal.font.size=Pt(10)
normal.font.color.rgb=RGBColor.from_string(TEXT)
normal.paragraph_format.space_after=Pt(6)
normal.paragraph_format.line_spacing=Pt(13.1)
normal.paragraph_format.widow_control=True
for name,size,color,before,after in [('Title',32,NAVY,0,10),('Heading 1',22,NAVY,0,5),('Heading 2',12, NAVY,8,5),('Subtitle',10,GRAY,0,12),('Caption',8.2,GRAY,3,7)]:
 s=styles[name];s.font.name='Arial';s.font.size=Pt(size);s.font.color.rgb=RGBColor.from_string(color)
 s.paragraph_format.space_before=Pt(before);s.paragraph_format.space_after=Pt(after)
 s.paragraph_format.line_spacing=1.06
 if name.startswith('Heading'):s.font.bold=True;s.paragraph_format.keep_with_next=True
for name in ['Normal','Title','Subtitle','Heading 1','Heading 2','Caption','Header','Footer']:
 s=styles[name]
 if s.element.rPr is not None:
  rf=s.element.rPr.find(qn('w:rFonts'))
  if rf is not None:
   for key in list(rf.attrib):
    if 'theme' in key.lower():del rf.attrib[key]
  for tag in ['spacing']:
   child=s.element.rPr.find(qn('w:'+tag))
   if child is not None:s.element.rPr.remove(child)
 if s.element.pPr is not None:
  for tag in ['pBdr','numPr']:
   child=s.element.pPr.find(qn('w:'+tag))
   if child is not None:s.element.pPr.remove(child)
styles['Title'].font.bold=True
styles['Subtitle'].font.italic=False
styles['Caption'].font.bold=False
styles['Subtitle'].paragraph_format.keep_with_next=True
styles['Caption'].font.italic=False
for name in ('Header','Footer'):
 styles[name].font.name='Arial';styles[name].font.size=Pt(8);styles[name].font.color.rgb=RGBColor.from_string(GRAY)
 styles[name].paragraph_format.space_after=Pt(0)

def shade(cell,color):
 pr=cell._tc.get_or_add_tcPr();e=OxmlElement('w:shd');e.set(qn('w:fill'),color);pr.append(e)

def margins(cell,top=75,bottom=75,left=100,right=100):
 pr=cell._tc.get_or_add_tcPr();e=OxmlElement('w:tcMar')
 for n,v in [('top',top),('bottom',bottom),('left',left),('right',right)]:
  t=OxmlElement('w:'+n);t.set(qn('w:w'),str(v));t.set(qn('w:type'),'dxa');e.append(t)
 pr.append(e)

def borders(table,color='D6E2E7'):
 pr=table._tbl.tblPr;b=OxmlElement('w:tblBorders')
 for name in ['top','left','bottom','right','insideH','insideV']:
  el=OxmlElement('w:'+name);el.set(qn('w:val'),'single');el.set(qn('w:sz'),'3');el.set(qn('w:color'),color);b.append(el)
 pr.append(b)

def runs(p,text,size=None,color=None):
 for token in re.split(r'(\*\*.*?\*\*|`[^`]+`)',text):
  if not token:continue
  if token.startswith('**') and token.endswith('**'):
   r=p.add_run(token[2:-2]);r.bold=True
  elif token.startswith('`') and token.endswith('`'):
   r=p.add_run(token[1:-1]);r.font.name='Consolas';r.font.size=Pt((size or 10)*.92)
  else:r=p.add_run(token)
  if size and not (token.startswith('`')):r.font.size=Pt(size)
  if color:r.font.color.rgb=RGBColor.from_string(color)
 return p

def bookmark(p,n):
 a=OxmlElement('w:bookmarkStart');a.set(qn('w:id'),str(n));a.set(qn('w:name'),'page_'+str(n))
 b=OxmlElement('w:bookmarkEnd');b.set(qn('w:id'),str(n));p._p.insert(0,a);p._p.append(b)

def field(p,name):
 f=OxmlElement('w:fldSimple');f.set(qn('w:instr'),name)
 r=OxmlElement('w:r');t=OxmlElement('w:t');t.text='1';r.append(t);f.append(r);p._p.append(f)

def footer(footer):
 p=footer.paragraphs[0];p.alignment=WD_ALIGN_PARAGRAPH.CENTER
 r=p.add_run('Developed by Ariko & Arena');r.bold=True;r.font.color.rgb=RGBColor.from_string(TEAL)
 p.add_run('  |  Sentinel CCTV 0.1.9  |  ');field(p,'PAGE');p.add_run(' / ');field(p,'NUMPAGES')
footer(sec.footer);footer(sec.first_page_footer)
hp=sec.header.paragraphs[0];hp.paragraph_format.tab_stops.clear_all();hp.paragraph_format.tab_stops.add_tab_stop(Pt(CW),WD_TAB_ALIGNMENT.RIGHT)
hp.add_run('SENTINEL  /  OPERATOR & ADMINISTRATOR MANUAL').bold=True;hp.add_run('\t0.1.9')


def picture(file,caption,maxh):
 path=ROOT/'screens'/file;iw,ih=Image.open(path).size
 width=CW-6;height=width*ih/iw
 if height>maxh*.91:height=maxh*.91;width=height*iw/ih
 p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.space_after=Pt(0);p.paragraph_format.line_spacing=1.0;p.paragraph_format.keep_with_next=True
 p.add_run().add_picture(str(path),width=Pt(width),height=Pt(height))
 runs(doc.add_paragraph(style='Caption'),caption)


def make_table(lines):
 rows=[l.split('|') for l in lines];n=len(rows[0]);widths=[CW*.30,CW*.70] if n==2 else [CW*.25,CW*.245,CW*.505]
 table=doc.add_table(rows=0,cols=n);table.autofit=False;table.alignment=WD_TABLE_ALIGNMENT.CENTER
 for col,w in zip(table.columns,widths):col.width=Pt(w)
 for i,values in enumerate(rows):
  row=table.add_row();pr=row._tr.get_or_add_trPr();pr.append(OxmlElement('w:cantSplit'))
  if i==0:pr.append(OxmlElement('w:tblHeader'))
  for cell,value,w in zip(row.cells,values,widths):
   cell.width=Pt(w);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.TOP;margins(cell)
   shade(cell,NAVY if i==0 else (LIGHT if i%2==0 else 'FFFFFF'))
   p=cell.paragraphs[0];p.paragraph_format.space_after=Pt(0);p.paragraph_format.line_spacing=Pt(11)
   runs(p,value.strip(),size=8.8,color='FFFFFF' if i==0 else TEXT)
   if i==0:
    for r in p.runs:r.bold=True
 borders(table)
 p=doc.add_paragraph();p.paragraph_format.space_after=Pt(0);p.paragraph_format.line_spacing=Pt(3);p.add_run().font.size=Pt(2)


def note(label,text):
 table=doc.add_table(rows=1,cols=1);table.autofit=False;table.columns[0].width=Pt(CW);cell=table.cell(0,0);margins(cell,120,120,150,150);shade(cell,LIGHT)
 p=cell.paragraphs[0];p.paragraph_format.space_after=Pt(3);p.paragraph_format.line_spacing=Pt(11)
 r=p.add_run(label);r.bold=True;r.font.size=Pt(9);r.font.color.rgb=RGBColor.from_string(TEAL)
 p.paragraph_format.keep_with_next=True
 p=cell.add_paragraph();p.paragraph_format.space_after=Pt(0);p.paragraph_format.line_spacing=Pt(12)
 runs(p,text,size=9.2)
 table.rows[0]._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'));borders(table)


def diagram(kind):
 table=doc.add_table(rows=1,cols=3);table.autofit=False
 vals=[('VIEW & CONTROL','Browser or PyQt\nAuthenticated session'),('SENTINEL BACKEND','Capture • recording\nUsers • settings • storage'),('CAMERAS','RTSP sources\nor backend USB')]
 for cell,(title,body) in zip(table.rows[0].cells,vals):
  cell.width=Pt(CW/3);margins(cell,180,180,80,80);shade(cell,NAVY if title=='SENTINEL BACKEND' else LIGHT)
  p=cell.paragraphs[0];p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.space_after=Pt(7)
  r=p.add_run(title);r.bold=True;r.font.size=Pt(10);r.font.color.rgb=RGBColor.from_string('FFFFFF' if title=='SENTINEL BACKEND' else NAVY)
  p=cell.add_paragraph(body);p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.space_after=Pt(0)
  for r in p.runs:r.font.size=Pt(9);r.font.color.rgb=RGBColor.from_string('FFFFFF' if title=='SENTINEL BACKEND' else TEXT)
 label='VPN + HTTPS to backend; private routing to cameras' if kind=='remote' else 'The backend must remain running for capture and recording'
 p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER;r=p.add_run(label);r.bold=True;r.font.size=Pt(9);r.font.color.rgb=RGBColor.from_string(TEAL)


def link(p,text,anchor):
 h=OxmlElement('w:hyperlink');h.set(qn('w:anchor'),anchor);r=OxmlElement('w:r');prop=OxmlElement('w:rPr');color=OxmlElement('w:color');color.set(qn('w:val'),TEAL);prop.append(color);r.append(prop);t=OxmlElement('w:t');t.text=text;r.append(t);h.append(r);p._p.append(h)


def contents():
 entries=[(i+1,p) for i,p in enumerate(pages) if i+1 not in (1,3)]
 table=doc.add_table(rows=18,cols=2);table.autofit=False
 for idx,(num,page) in enumerate(entries):
  cell=table.cell(idx%18,idx//18);cell.width=Pt(CW/2);margins(cell,115,115,60,60)
  p=cell.paragraphs[0];p.paragraph_format.space_after=Pt(0);p.paragraph_format.line_spacing=Pt(12)
  link(p,f'{num:02d}  {page["title"]}','page_'+str(num))
  for r in p.runs:r.font.size=Pt(9)
  if idx%2==0:shade(cell,LIGHT)
 note('NAVIGATION','Use these internal links or Word’s Navigation Pane to move between sections. The page references match the original 38-page edition; substantial edits can change pagination. Search for an error such as 401, ffmpeg_missing or Internal error.')


def cover():
 p=doc.add_paragraph();p.paragraph_format.space_after=Pt(16)
 r=p.add_run('S E N T I N E L');r.bold=True;r.font.size=Pt(15);r.font.color.rgb=RGBColor.from_string(TEAL);bookmark(p,1)
 p=doc.add_paragraph('CCTV',style='Title');p.runs[0].font.size=Pt(40)
 p=doc.add_paragraph('User Manual',style='Title');p.runs[0].font.size=Pt(32)
 doc.add_paragraph('A practical guide for operators and administrators',style='Subtitle')
 picture('native-grid.png','Actual 0.1.9 interface • stopped documentation camera • no active capture',305)
 p=doc.add_paragraph();r=p.add_run('Developed by Ariko & Arena');r.bold=True;r.font.size=Pt(17);r.font.color.rgb=RGBColor.from_string(TEAL)
 p=doc.add_paragraph('Install. Connect. Verify. Maintain.');p.runs[0].bold=True;p.runs[0].font.size=Pt(13)
 doc.add_paragraph('Windows • Linux • Raspberry Pi\nBrowser dashboard and PyQt6 desktop\nScreenshots • settings reference • troubleshooting')
 p=doc.add_paragraph('SOFTWARE 0.1.9  /  MANUAL EDITION 1.0');p.runs[0].bold=True;p.runs[0].font.size=Pt(9)
 doc.add_paragraph('Prepared 28 September 2026 • Reference implementation, not a certified NVR',style='Caption')

for idx,page in enumerate(pages,1):
 if idx==1:cover();continue
 p=doc.add_paragraph();p.paragraph_format.page_break_before=True;p.paragraph_format.keep_with_next=True;p.paragraph_format.space_after=Pt(5)
 r=p.add_run(page['section']);r.font.size=Pt(8.5);r.bold=True;r.font.color.rgb=RGBColor.from_string(TEAL)
 p=doc.add_paragraph(page['title'],style='Heading 1');bookmark(p,idx)
 subtitle=page['subtitle'].replace('Clickable page references and PDF bookmarks','Clickable page references and Word headings')
 doc.add_paragraph(subtitle,style='Subtitle')
 lines=page['body'].splitlines();i=0
 while i<len(lines):
  line=lines[i].strip();i+=1
  if not line:continue
  if line.startswith('## '):runs(doc.add_paragraph(style='Heading 2'),line[3:]);continue
  if line=='!toc':contents();continue
  if line.startswith('!diagram|'):diagram(line.split('|')[1]);continue
  if line.startswith('!image|'):
   _,file,caption,h=line.split('|');picture(file,caption,float(h));continue
  if line.startswith('!note|'):
   _,label,text=line.split('|',2);note(label,text);continue
  if line=='!table':
   rows=[]
   while lines[i].strip()!='!endtable':rows.append(lines[i]);i+=1
   i+=1;make_table(rows);continue
  if line.startswith('```'):
   code=[]
   while not lines[i].startswith('```'):code.append(lines[i]);i+=1
   i+=1
   t=doc.add_table(rows=1,cols=1);cell=t.cell(0,0);margins(cell,130,130,150,150);shade(cell,LIGHT)
   p=cell.paragraphs[0];p.paragraph_format.space_after=Pt(0);p.paragraph_format.line_spacing=Pt(10.8)
   r=p.add_run('\n'.join(code));r.font.name='Consolas';r.font.size=Pt(8.2)
   t.rows[0]._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
   continue
  if line.startswith('- '):
   text=line[2:];prefix='☐' if text.startswith('[ ] ') else '•'
   if prefix=='☐':text=text[4:]
   p=doc.add_paragraph();p.paragraph_format.left_indent=Pt(12);p.paragraph_format.first_line_indent=Pt(-12);p.paragraph_format.space_after=Pt(4);runs(p,prefix+' '+text);continue
  if re.match(r'^\d+\. ',line):
   p=doc.add_paragraph();p.paragraph_format.left_indent=Pt(14);p.paragraph_format.first_line_indent=Pt(-14);p.paragraph_format.space_after=Pt(4);runs(p,line);continue
  runs(doc.add_paragraph(),line)
# Put the requested credit in document metadata as well as visible cover/footer.
doc.core_properties.title='Sentinel CCTV — User Manual v0.1.9'
doc.core_properties.subject='Operator and administrator manual'
doc.core_properties.author='Ariko & Arena'
doc.core_properties.keywords='Sentinel, CCTV, RTSP, PyQt6, user manual'
doc.core_properties.comments='Developed by Ariko & Arena. Editable Word edition of the 38-page PDF manual.'
settings=doc.settings.element
u=OxmlElement('w:updateFields');u.set(qn('w:val'),'true');settings.append(u)
doc.save(OUT)
print(OUT)
print('Pages/chapters explicitly laid out:',len(pages),'paragraphs:',len(doc.paragraphs),'tables:',len(doc.tables),'images:',len(doc.inline_shapes))
