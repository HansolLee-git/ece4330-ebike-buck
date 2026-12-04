# Project Report (LaTeX, for Overleaf)

IEEE conference format (`IEEEtran`), 6 pages maximum including figures and references.

```
docs/report/
├── main.tex              title, authors, abstract; \input of each section
├── sections/
│   ├── 01_introduction.tex
│   ├── 02_requirements.tex       R1-R5 table done; R6-R8, S1-S2 to do
│   ├── 03_hand_calculation.tex
│   ├── 04_plecs_modeling.tex
│   ├── 05_results_discussion.tex
│   └── 06_future_work.tex
├── figures/              put plots here (PDF or PNG work best in pdfLaTeX)
└── references.bib
```

## Open in Overleaf

1. Zip the `docs/report/` folder.
2. Overleaf → **New Project → Upload Project** → choose the zip.
3. Menu → Compiler: **pdfLaTeX**, Main document: **main.tex**.

`\todo{...}` prints red placeholder text. Search for `TODO` before submitting.

## Keeping Overleaf and the repo in sync

Overleaf is where we write. When a milestone is done, download the project
(Menu → Download → Source), replace `docs/report/` with it, and commit.
One file per section keeps edits by different people from colliding.
