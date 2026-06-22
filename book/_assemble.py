# -*- coding: utf-8 -*-
"""책 조립: 파트 MD들을 합쳐 master .md 와 인쇄용 .html 생성."""
import markdown, pathlib, io, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

base = pathlib.Path(__file__).parent
order = ['00_front_matter', '10_front_part1', '20_part2', '30_part3',
         '40_part4_5', 'part6_7_closing', '90_appendix']
sections = [(base / f'{n}.md').read_text(encoding='utf-8') for n in order]
front = sections[0]
body = '\n\n'.join(s.strip() for s in sections[1:])

# --- 차례 생성 (h1 / h2 만) ---
md_toc, html_toc = [], []
for line in body.splitlines():
    if line.startswith('# '):
        t = line[2:].strip()
        md_toc.append(f'- **{t}**')
        html_toc.append(f'<li class="t1">{t}</li>')
    elif line.startswith('## '):
        t = line[3:].strip()
        md_toc.append(f'  - {t}')
        html_toc.append(f'<li class="t2">{t}</li>')

# --- master markdown 저장 ---
master_md = front.strip() + '\n\n# 차례\n\n' + '\n'.join(md_toc) + '\n\n' + body + '\n'
(base / '트랜지스터에서_노자까지.md').write_text(master_md, encoding='utf-8')

# --- HTML 변환 ---
m = markdown.Markdown(extensions=['extra', 'sane_lists', 'md_in_html'])
front_html = m.convert(front)
m.reset()
body_html = m.convert(body)
toc_html = '<ul class="toc">' + '\n'.join(html_toc) + '</ul>'

CSS = """
@page { size: A4; margin: 20mm 18mm; }
* { box-sizing: border-box; }
body { font-family: "Malgun Gothic","맑은 고딕",sans-serif; font-size: 10.8pt;
       line-height: 1.9; color:#1b1b1b; margin:0; }
h1 { page-break-before: always; font-size: 19pt; font-weight:700; line-height:1.4;
     margin:0 0 .9em; padding-bottom:.35em; border-bottom:2px solid #2a2a2a; }
h2 { font-size: 14pt; font-weight:700; margin:1.7em 0 .55em; color:#111;
     page-break-after: avoid; }
h3 { font-size: 12pt; font-weight:700; margin:2em auto 1em; color:#5a4636;
     text-align:center; padding:.5em 0; border-top:1px solid #c9bda8;
     border-bottom:1px solid #c9bda8; page-break-after: avoid; }
p { margin:0 0 .85em; text-align: justify; word-break: keep-all; }
ul,ol { margin:0 0 .9em; padding-left:1.4em; }
li { margin:.18em 0; }
strong { font-weight:700; }
em { font-style: italic; }
hr { border:none; border-top:1px solid #d8d8d8; margin:1.8em 0; }
blockquote { margin:1em 0; padding:.2em 1em; border-left:3px solid #c9bda8;
             color:#444; background:#faf8f3; }

/* 표지 */
.titlepage { page-break-after: always; text-align:center; padding-top:32vh; }
.titlepage h1 { page-break-before: avoid; border:none; font-size:32pt; padding:0;
                margin:0 0 .3em; letter-spacing:.06em; }
.titlepage h3 { border:none; color:#333; font-weight:400; font-size:15pt;
                margin:.2em auto; text-align:center; }
.titlepage em { display:block; margin-top:2.2em; color:#666; font-size:11pt; }
.frontnote { page-break-before: always; font-size:10.2pt; color:#333; }
.frontnote h1 { page-break-before: avoid; }

/* 차례 */
.tocwrap h1 { page-break-before: always; }
ul.toc { list-style:none; padding:0; margin:.5em 0; }
ul.toc li.t1 { font-weight:700; font-size:11.5pt; margin:.9em 0 .25em; }
ul.toc li.t2 { font-weight:400; font-size:10.2pt; margin:.12em 0 .12em 1.4em; color:#333; }
"""

html = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<title>트랜지스터에서 노자까지</title><style>{CSS}</style></head><body>
<section class="front">{front_html}</section>
<section class="tocwrap"><h1>차례</h1>{toc_html}</section>
{body_html}
</body></html>"""
(base / 'book.html').write_text(html, encoding='utf-8')

print(f"master.md chars={len(master_md)}  toc_entries={len(md_toc)}  html chars={len(html)}")
