from pathlib import Path
from pypdf import PdfReader

pdf_path = Path(r'd:\Viraj MDM Project\RAG_New\RAG_PDF.pdf')
print('exists=', pdf_path.exists())
if pdf_path.exists():
    reader = PdfReader(str(pdf_path))
    print('pages=', len(reader.pages))
    for idx in range(min(3, len(reader.pages))):
        page = reader.pages[idx]
        text = page.extract_text() or ''
        print('--- PAGE', idx + 1, '---')
        print(text[:1500])
