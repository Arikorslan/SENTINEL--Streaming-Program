from pathlib import Path
import re,html,json
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph,Table,TableStyle,Spacer,Flowable
from reportlab.lib.utils import ImageReader
from PIL import Image as PILImage

ROOT=Path('/home/user/manual-work');OUT=Path('/home/user/Sentinel-CCTV-User-Manual-v0.1.9.pdf')
FONT=Path('/usr/share/fonts/truetype/dejavu')
for n,f in [('Sans','DejaVuSans.ttf'),('SansB','DejaVuSans-Bold.ttf'),('Mono','DejaVuSansMono.ttf')]:pdfmetrics.registerFont(TTFont(n,str(FONT/f)))
pdfmetrics.registerFontFamily('Sans',normal='Sans',bold='SansB',italic='Sans',boldItalic='SansB')
W,H=A4;M=46;CW=W-2*M
NAVY=colors.HexColor('#112F3E');TEAL=colors.HexColor('#087E74');TEXT=colors.HexColor('#253746');MUTED=colors.HexColor('#607583');LIGHT=colors.HexColor('#EDF4F6');LINE=colors.HexColor('#D6E2E7');AMBER=colors.HexColor('#946019')
raw=ROOT.joinpath('content.md').read_text(encoding='utf-8')
pages=[]
for block in raw.split('@page|')[1:]:
 head,body=block.split('\n',1);section,title,subtitle=head.split('|',2)
 pages.append({'section':section,'title':title,'subtitle':subtitle,'body':body.strip()})

def markup(s):
 s=html.escape(s,quote=False)
 s=re.sub(r'\*\*(.*?)\*\*',r'<b>\1</b>',s)
 s=re.sub(r'`([^`]+)`',r'<font name="Mono" size="9">\1</font>',s)
 return s

def styles(scale=1):
 return {
 'p':ParagraphStyle('p',fontName='Sans',fontSize=10.1*scale,leading=14.65*scale,textColor=TEXT,spaceAfter=7*scale,allowWidows=0,allowOrphans=0),
 'h':ParagraphStyle('h',fontName='SansB',fontSize=12.2*scale,leading=16*scale,textColor=NAVY,spaceBefore=8*scale,spaceAfter=6*scale),
 'bullet':ParagraphStyle('bullet',fontName='Sans',fontSize=10.0*scale,leading=14.3*scale,textColor=TEXT,leftIndent=14,firstLineIndent=-12,spaceAfter=5*scale),
 'cap':ParagraphStyle('cap',fontName='Sans',fontSize=8.2,leading=11,textColor=MUTED,spaceAfter=3),
 'cell':ParagraphStyle('cell',fontName='Sans',fontSize=9.0*scale,leading=12.1*scale,textColor=TEXT),
 'headcell':ParagraphStyle('headcell',fontName='SansB',fontSize=9.0*scale,leading=12.1*scale,textColor=colors.white),
 'code':ParagraphStyle('code',fontName='Mono',fontSize=8.25*scale,leading=11.8*scale,textColor=NAVY),
 'note':ParagraphStyle('note',fontName='Sans',fontSize=9.2*scale,leading=13.1*scale,textColor=TEXT),
 }

class Figure(Flowable):
 def __init__(self,file,caption,maxh,scale):
  super().__init__();self.file=ROOT/'screens'/file;self.caption=caption
  iw,ih=PILImage.open(self.file).size
  self.iw=min(CW-12,iw);self.ih=self.iw*ih/iw
  if self.ih>maxh*scale:self.ih=maxh*scale;self.iw=self.ih*iw/ih
  self.p=Paragraph(markup(caption),styles()['cap']);_,self.ch=self.p.wrap(CW-8,1000)
  self.width=CW;self.height=self.ih+self.ch+20
 def draw(self):
  c=self.canv;x=(CW-self.iw)/2;y=self.ch+12
  c.setFillColor(colors.white);c.setStrokeColor(LINE);c.roundRect(x-3,y-3,self.iw+6,self.ih+6,4,stroke=1,fill=1)
  c.drawImage(str(self.file),x,y,width=self.iw,height=self.ih,mask='auto')
  self.p.drawOn(c,4,2)

class Diagram(Flowable):
 def __init__(self,kind):super().__init__();self.kind=kind;self.width=CW;self.height=162
 def draw(self):
  c=self.canv
  def box(x,y,w,h,title,lines,dark=False):
   c.setFillColor(NAVY if dark else LIGHT);c.setStrokeColor(LINE);c.roundRect(x,y,w,h,8,stroke=not dark,fill=1)
   c.setFont('SansB',10.5);c.setFillColor(colors.white if dark else NAVY);c.drawCentredString(x+w/2,y+h-22,title)
   c.setFont('Sans',8.2)
   for i,line in enumerate(lines):c.drawCentredString(x+w/2,y+h-40-i*12,line)
  box(0,63,145,83,'VIEW & CONTROL',['Browser or PyQt','Authenticated session'])
  box(179,63,145,83,'SENTINEL BACKEND',['Capture • recording','Users • settings • storage'],True)
  box(359,63,CW-359,83,'CAMERAS',['RTSP sources','or backend USB'])
  for x1,x2 in [(149,175),(328,355)]:
   c.setStrokeColor(TEAL);c.setLineWidth(1.7);c.line(x1,104,x2,104);c.line(x2-5,108,x2,104);c.line(x2-5,100,x2,104)
  c.setFillColor(TEAL);c.setFont('SansB',9)
  label='VPN + HTTPS to backend; private routing to cameras' if self.kind=='remote' else 'The backend must remain running for capture and recording'
  c.drawCentredString(CW/2,37,label)
  c.setFillColor(MUTED);c.setFont('Sans',8.2)
  c.drawCentredString(CW/2,19,'Camera credentials and media stay under the backend’s storage/security boundary.')

class Contents(Flowable):
 def __init__(self):super().__init__();self.width=CW;self.height=600
 def draw(self):
  entries=[(i+1,p) for i,p in enumerate(pages) if i+1 not in (1,3)]
  c=self.canv;colw=(CW-24)/2;rows=18
  for index,(num,p) in enumerate(entries):
   col=index//rows;row=index%rows;x=col*(colw+24);y=574-row*29
   st=ParagraphStyle('toc',fontName='Sans',fontSize=9,leading=11,textColor=NAVY)
   pr=Paragraph(markup(p['title']),st);_,h=pr.wrap(colw-26,30);pr.drawOn(c,x,y-h+10)
   c.setFont('SansB',10);c.setFillColor(TEAL);c.drawRightString(x+colw,y,str(num).zfill(2))
   c.setStrokeColor(LINE);c.setLineWidth(.3);c.line(x,y-14,x+colw,y-14)
   c.linkRect('',f'p{num}',(x,y-14,x+colw,y+13),relative=1,thickness=0)
  pr=Paragraph('Use the PDF bookmarks for sections, click a contents entry to jump to its page, or search for an error such as <b>401</b>, <b>ffmpeg_missing</b> or <b>Internal error</b>.',styles()['note']);_,h=pr.wrap(CW-28,100);c.setFillColor(LIGHT);c.roundRect(0,0,CW,57,6,stroke=0,fill=1);pr.drawOn(c,14,57-h-10)


def table(lines,st,scale):
 rows=[line.split('|') for line in lines]
 n=len(rows[0]);assert all(len(r)==n for r in rows),rows
 if n==2:widths=[CW*.30,CW*.70]
 else:widths=[CW*.25,CW*.245,CW*.505]
 vals=[[Paragraph(markup(v.strip()),st['headcell'] if i==0 else st['cell']) for v in row] for i,row in enumerate(rows)]
 t=Table(vals,colWidths=widths,hAlign='LEFT')
 t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),NAVY),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,LIGHT]),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),8),('RIGHTPADDING',(0,0),(-1,-1),8),('TOPPADDING',(0,0),(-1,-1),6*scale),('BOTTOMPADDING',(0,0),(-1,-1),6*scale),('LINEBELOW',(0,0),(-1,0),.6,TEAL),('LINEBELOW',(0,1),(-1,-1),.3,LINE)]))
 return t

def flowables(body,scale=1):
 st=styles(scale);lines=body.splitlines();items=[];i=0
 while i<len(lines):
  line=lines[i].strip();i+=1
  if not line:continue
  if line.startswith('## '):items.append(Paragraph(markup(line[3:]),st['h']));continue
  if line=='!toc':items.append(Contents());continue
  if line.startswith('!diagram|'):items.append(Diagram(line.split('|')[1]));continue
  if line.startswith('!image|'):
   _,file,cap,h=line.split('|');items.append(Figure(file,cap,float(h),scale));continue
  if line.startswith('!note|'):
   _,label,text=line.split('|',2)
   p=Paragraph('<font color="#087E74"><b>'+markup(label)+'</b></font><br/>'+markup(text),st['note'])
   t=Table([[p]],colWidths=[CW]);t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),LIGHT),('BOX',(0,0),(-1,-1),.5,LINE),('LINEBEFORE',(0,0),(0,-1),3,TEAL),('TOPPADDING',(0,0),(-1,-1),10),('BOTTOMPADDING',(0,0),(-1,-1),10),('LEFTPADDING',(0,0),(-1,-1),12),('RIGHTPADDING',(0,0),(-1,-1),12)]));items.append(Spacer(1,5*scale));items.append(t);continue
  if line=='!table':
   rows=[]
   while lines[i].strip()!='!endtable':rows.append(lines[i]);i+=1
   i+=1;items.append(table(rows,st,scale));items.append(Spacer(1,8*scale));continue
  if line.startswith('```'):
   rows=[]
   while not lines[i].startswith('```'):rows.append(lines[i]);i+=1
   i+=1
   text='<br/>'.join(html.escape(v).replace(' ','&#160;') or '&#160;' for v in rows)
   p=Paragraph(text,st['code']);t=Table([[p]],colWidths=[CW]);t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),LIGHT),('LEFTPADDING',(0,0),(-1,-1),11),('RIGHTPADDING',(0,0),(-1,-1),11),('TOPPADDING',(0,0),(-1,-1),10),('BOTTOMPADDING',(0,0),(-1,-1),10)]));items.append(t);items.append(Spacer(1,9*scale));continue
  if line.startswith('- '):
   text=line[2:];prefix='☐' if text.startswith('[ ] ') else '•'
   if prefix=='☐':text=text[4:]
   items.append(Paragraph(f'<font color="#087E74">{prefix}</font> '+markup(text),st['bullet']));continue
  if re.match(r'^\d+\. ',line):
   num,text=line.split('. ',1);items.append(Paragraph(f'<font color="#087E74"><b>{num}.</b></font> '+markup(text),st['bullet']));continue
  items.append(Paragraph(markup(line),st['p']))
 return items

def measure(items):
 total=0
 for f in items:
  _,h=f.wrap(CW,2000);total+=h+f.getSpaceBefore()+f.getSpaceAfter()
 return total

def cover(c):
 c.setFillColor(NAVY);c.rect(0,0,W,H,fill=1,stroke=0)
 c.setFillColor(TEAL);c.rect(0,H-18,W,18,fill=1,stroke=0)
 c.setFillColor(colors.HexColor('#69DFC2'));c.setFont('SansB',13);c.drawString(M,H-72,'S E N T I N E L')
 c.setFillColor(colors.white);c.setFont('SansB',39);c.drawString(M,H-142,'CCTV')
 c.setFont('SansB',29);c.drawString(M,H-184,'User Manual')
 c.setFillColor(colors.HexColor('#BFCDD3'));c.setFont('Sans',13);c.drawString(M,H-216,'A practical guide for operators and administrators')
 path=ROOT/'screens'/'native-grid.png';iw,ih=PILImage.open(path).size;hh=CW*ih/iw
 c.setFillColor(colors.HexColor('#274752'));c.roundRect(M-4,243,CW+8,hh+8,8,fill=1,stroke=0)
 c.drawImage(str(path),M,247,width=CW,height=hh)
 c.setFillColor(colors.HexColor('#BFCDD3'));c.setFont('Sans',8);c.drawString(M,231,'Actual 0.1.9 interface • stopped documentation camera • no active capture')
 c.setFillColor(colors.white);c.setFont('SansB',13);c.drawString(M,190,'Install. Connect. Verify. Maintain.')
 c.setFillColor(colors.HexColor('#BFCDD3'));c.setFont('Sans',10)
 for i,text in enumerate(['Windows • Linux • Raspberry Pi','Browser dashboard and PyQt6 desktop','38 pages • screenshots • settings reference • troubleshooting']):c.drawString(M,168-i*18,text)
 c.setStrokeColor(colors.HexColor('#43606B'));c.line(M,88,W-M,88)
 c.setFont('SansB',9);c.setFillColor(colors.HexColor('#69DFC2'));c.drawString(M,67,'SOFTWARE 0.1.9  /  MANUAL EDITION 1.0')
 c.setFont('Sans',9);c.setFillColor(colors.HexColor('#BFCDD3'));c.drawString(M,49,'Prepared 28 September 2026 • Reference implementation, not a certified NVR')

c=canvas.Canvas(str(OUT),pagesize=A4,pageCompression=1)
c.setTitle('Sentinel CCTV — User Manual v0.1.9')
c.setAuthor('Sentinel Documentation')
c.setSubject('Operator and administrator guide: setup, cameras, settings, recording and troubleshooting')
c.setKeywords('Sentinel CCTV, RTSP, PyQt6, recording, Windows, Linux, Raspberry Pi, user manual')
c.setViewerPreference('DisplayDocTitle','true')
layout=[];sections=set()
for index,page in enumerate(pages,1):
 c.bookmarkPage(f'p{index}')
 section=page['section']
 if section not in sections:
  c.bookmarkPage('section'+str(index));c.addOutlineEntry(section,'section'+str(index),0,closed=False);sections.add(section)
 c.addOutlineEntry(page['title'],f'p{index}',1,closed=False)
 if index==1:cover(c);c.showPage();continue
 c.setFillColor(colors.white);c.rect(0,0,W,H,fill=1,stroke=0)
 c.setFillColor(NAVY);c.rect(0,H-9,W,9,fill=1,stroke=0)
 c.setFont('SansB',8);c.setFillColor(MUTED);c.drawString(M,H-31,'SENTINEL  /  OPERATOR & ADMINISTRATOR MANUAL');c.drawRightString(W-M,H-31,'0.1.9')
 c.setFont('SansB',8);c.setFillColor(TEAL);c.drawString(M,H-62,section)
 title=Paragraph(html.escape(page['title']),ParagraphStyle('title',fontName='SansB',fontSize=23,leading=27,textColor=NAVY))
 _,th=title.wrap(CW,200);title.drawOn(c,M,H-77-th)
 subtitle=Paragraph(html.escape(page['subtitle']),ParagraphStyle('subtitle',fontName='Sans',fontSize=10,leading=14,textColor=MUTED))
 _,sh=subtitle.wrap(CW,80);subtitle.drawOn(c,M,H-85-th-sh)
 top=H-102-th-sh;available=top-57
 scale=1
 items=flowables(page['body'],scale);total=measure(items)
 if total>available:
  for scale in [.98,.96,.94]:
   items=flowables(page['body'],scale);total=measure(items)
   if total<=available:break
 if total>available:raise RuntimeError(f'Page {index} overflow: {total:.1f} > {available:.1f}: {page["title"]}')
 y=top
 for f in items:
  y-=f.getSpaceBefore();_,h=f.wrap(CW,2000);f.drawOn(c,M,y-h);y-=h+f.getSpaceAfter()
 c.setStrokeColor(LINE);c.setLineWidth(.5);c.line(M,43,W-M,43)
 c.setFont('Sans',7.5);c.setFillColor(MUTED);c.drawString(M,28,'Sentinel CCTV • User Manual • 28 September 2026')
 c.setFont('SansB',8);c.setFillColor(TEAL);c.drawRightString(W-M,28,f'{index:02d} / {len(pages)}')
 layout.append({'page':index,'title':page['title'],'scale':scale,'bottom':round(y,1),'used':round(total,1)})
 c.showPage()
c.save()
ROOT.joinpath('layout.json').write_text(json.dumps(layout,indent=2))
print(str(OUT));print('Pages:',len(pages));print('Minimum bottom:',min(v['bottom'] for v in layout));print('Scaled:',[v for v in layout if v['scale']!=1])
