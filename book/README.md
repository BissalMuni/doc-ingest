# 《트랜지스터에서 노자까지 — 질문으로 따라가는 AI》

한 사람의 학습 대화(딥러닝 → 노자·동학)를 책으로 엮은 교양 에세이. 7부 29장 + 사이장(間章) 5 + 부록 A·B·C.

## 산출물
- `트랜지스터에서_노자까지.md` — 전체 원고(마스터 마크다운)
- `트랜지스터에서_노자까지.pdf` — 인쇄용 PDF (49쪽, A4)

## 원고 구성(빌드 입력)
| 파일 | 내용 |
|------|------|
| `00_front_matter.md` | 표지·일러두기 |
| `10_front_part1.md` | 여는 글 · 1부(하드웨어) · 間章 ① |
| `20_part2.md` | 2부(구조) · 間章 ② |
| `30_part3.md` | 3부(학습) · 間章 ③ |
| `40_part4_5.md` | 4부(추론·에이전트) · 間章 ④ · 5부(스케일) · 間章 ⑤ |
| `part6_7_closing.md` | 6부(철학) · 7부(동학) · 닫는 글 |
| `90_appendix.md` | 부록 A 용어지도 · B 연표 · C doc-ingest 사례 |

## 빌드
```
py _assemble.py     # 위 파일들을 합쳐 master .md 와 book.html 생성(차례 자동)
# 이어서 Chrome 헤드리스로 PDF 변환:
chrome --headless --no-pdf-header-footer --print-to-pdf=book.pdf file:///.../book.html
```
