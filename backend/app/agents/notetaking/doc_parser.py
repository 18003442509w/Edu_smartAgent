"""Doc Parser — parses PDF, DOCX, Markdown and images (OCR)."""
import os
from typing import Any


class DocParser:
    """Document parser supporting PDF, DOCX, Markdown, plain text, and image OCR."""

    async def parse(self, file_path: str, file_type: str) -> dict[str, Any]:
        """Parse a document file. Returns {text: str, file_type: str, file_path: str}.

        Args:
            file_path: Absolute or relative path to the document file.
            file_type: File extension or type string (e.g. "pdf", "docx", "md").

        Returns:
            dict with keys: text, file_type, file_path.
        """
        file_type = file_type.lower().lstrip(".")
        parsers: dict[str, Any] = {
            "pdf": self.parse_pdf,
            "docx": self.parse_docx,
            "doc": self.parse_docx,
            "md": self.parse_markdown,
            "markdown": self.parse_markdown,
            "txt": self._parse_txt,
            "png": self.ocr_image,
            "jpg": self.ocr_image,
            "jpeg": self.ocr_image,
        }
        parser = parsers.get(file_type, self._parse_txt)
        text = await parser(file_path)
        return {"text": text, "file_type": file_type, "file_path": file_path}

    async def parse_pdf(self, file_path: str) -> str:
        """Parse PDF using PyPDF2 or pdfplumber. Falls back to raw text read if
        libraries are unavailable.
        """
        try:
            from PyPDF2 import PdfReader

            reader = PdfReader(file_path)
            text_parts: list[str] = []
            for page in reader.pages:
                extracted = page.extract_text()
                if extracted:
                    text_parts.append(extracted)
            if text_parts:
                return "\n".join(text_parts)
            return ""
        except ImportError:
            try:
                import pdfplumber

                with pdfplumber.open(file_path) as pdf:
                    text_parts = []
                    for page in pdf.pages:
                        extracted = page.extract_text()
                        if extracted:
                            text_parts.append(extracted)
                    return "\n".join(text_parts)
            except ImportError:
                # Fallback: try to read as raw text
                try:
                    with open(file_path, "r", encoding="utf-8") as f:
                        return f.read()
                except Exception:
                    return f"[无法解析PDF文件: {file_path}，请安装PyPDF2或pdfplumber]"

    async def parse_docx(self, file_path: str) -> str:
        """Parse DOCX using python-docx. Falls back to raw text read."""
        try:
            from docx import Document

            doc = Document(file_path)
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            return "\n".join(paragraphs)
        except ImportError:
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    return f.read()
            except Exception:
                return f"[无法解析DOCX文件: {file_path}，请安装python-docx]"

    async def parse_markdown(self, file_path: str) -> str:
        """Read markdown file content."""
        encodings = ["utf-8", "gbk", "gb2312", "latin-1"]
        for enc in encodings:
            try:
                with open(file_path, "r", encoding=enc) as f:
                    return f.read()
            except (UnicodeDecodeError, UnicodeError):
                continue
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()

    async def _parse_txt(self, file_path: str) -> str:
        """Read plain text file with encoding fallback."""
        encodings = ["utf-8", "gbk", "gb2312", "latin-1"]
        for enc in encodings:
            try:
                with open(file_path, "r", encoding=enc) as f:
                    return f.read()
            except (UnicodeDecodeError, UnicodeError):
                continue
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            return f.read()

    async def ocr_image(self, file_path: str) -> str:
        """OCR an image file using pytesseract. Returns placeholder if unavailable."""
        try:
            from PIL import Image
            import pytesseract

            img = Image.open(file_path)
            text = pytesseract.image_to_string(img, lang="chi_sim+eng")
            return text.strip()
        except ImportError:
            return (
                f"[OCR不可用，文件: {file_path}。"
                f"请安装 pytesseract 和 Pillow]"
            )
        except Exception as exc:
            return f"[OCR处理失败: {file_path}, 错误: {exc}]"
