"""Generate customer-facing PDF report from HTML using WeasyPrint."""
import pathlib
from weasyprint import HTML

REPORT_DIR = pathlib.Path(__file__).parent
OUTPUT_PATH = REPORT_DIR / "AI문서자동화_데모_완료보고서.pdf"
HTML_PATH = REPORT_DIR / "project-completion-report.html"

html_content = HTML_PATH.read_text(encoding="utf-8")
HTML(string=html_content).write_pdf(str(OUTPUT_PATH))
print(f"PDF generated: {OUTPUT_PATH}")
