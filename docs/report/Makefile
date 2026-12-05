# Builds the technical report PDF (needs pdflatex with pgfplots, tcolorbox, charter) and copies it to the repo root.
../../Panky_Report.pdf: panky_report.tex panky-qr.png ../deliverables/assets/*
	pdflatex -interaction=nonstopmode -halt-on-error panky_report.tex
	pdflatex -interaction=nonstopmode -halt-on-error panky_report.tex
	cp panky_report.pdf ../../Panky_Report.pdf
