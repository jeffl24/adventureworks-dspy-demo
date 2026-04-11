"""
Document Loaders for Knowledge Base RAG System

This module provides loaders for different document formats:
- MarkdownLoader: Parses .md files with section structure
- PDFLoader: Extracts text and page info from PDFs using pdfplumber
- TextLoader: Simple text file loading with paragraph detection

Each loader returns a standardized LoadedDocument with:
- content: Full text content
- metadata: Document-level info (title, page_count, etc.)
- sections: Structural breakdown for hierarchical chunking

IMPORTANT: Use `load_async()` methods in async contexts to avoid blocking
the event loop. The sync `load()` methods are retained for backwards
compatibility but should not be called from async code.
"""

import asyncio
import logging
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class DocumentSection:
    """Represents a section within a document."""

    title: str
    content: str
    level: int  # Heading level (1-6 for markdown, 0 for no heading)
    start_page: Optional[int] = None
    end_page: Optional[int] = None
    subsections: list["DocumentSection"] = field(default_factory=list)


@dataclass
class LoadedDocument:
    """Standardized output from document loaders."""

    content: str  # Full text content
    metadata: dict  # title, page_count, file_type, etc.
    sections: list[DocumentSection]  # Structural breakdown
    raw_pages: Optional[list[str]] = None  # For PDFs: text per page


class DocumentLoader(ABC):
    """Abstract base class for document loaders."""

    @abstractmethod
    def load(self, file_path: Path) -> LoadedDocument:
        """Load a document and return structured content (synchronous)."""
        pass

    async def load_async(self, file_path: Path) -> LoadedDocument:
        """
        Load a document asynchronously without blocking the event loop.

        By default, runs the synchronous load() in a thread pool executor.
        Subclasses can override for more efficient async implementations.
        """
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self.load, file_path)

    @abstractmethod
    def supports(self, file_path: Path) -> bool:
        """Check if this loader supports the given file type."""
        pass


class MarkdownLoader(DocumentLoader):
    """
    Loader for Markdown (.md) files.

    Parses markdown structure to extract:
    - Hierarchical sections based on headings (#, ##, ###, etc.)
    - Document title from first H1 or filename
    - Section content between headings
    """

    SUPPORTED_EXTENSIONS = {".md", ".markdown"}

    def supports(self, file_path: Path) -> bool:
        return file_path.suffix.lower() in self.SUPPORTED_EXTENSIONS

    def load(self, file_path: Path) -> LoadedDocument:
        logger.info(f"Loading markdown file: {file_path}")

        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()

        # Extract title from first H1 or filename
        title = self._extract_title(content, file_path)

        # Parse sections from headings
        sections = self._parse_sections(content)

        metadata = {
            "title": title,
            "file_type": "md",
            "char_count": len(content),
            "section_count": len(sections),
        }

        logger.debug(f"Loaded markdown: {title}, {len(sections)} sections")

        return LoadedDocument(
            content=content,
            metadata=metadata,
            sections=sections,
        )

    def _extract_title(self, content: str, file_path: Path) -> str:
        """Extract title from first H1 heading or use filename."""
        # Look for first H1 (# Title)
        h1_match = re.search(r"^#\s+(.+)$", content, re.MULTILINE)
        if h1_match:
            return h1_match.group(1).strip()
        return file_path.stem.replace("_", " ").replace("-", " ").title()

    def _parse_sections(self, content: str) -> list[DocumentSection]:
        """Parse markdown into hierarchical sections based on headings."""
        sections = []
        current_section: Optional[DocumentSection] = None
        current_content_lines: list[str] = []

        # Split by lines and process
        lines = content.split("\n")

        for line in lines:
            # Check for heading
            heading_match = re.match(r"^(#{1,6})\s+(.+)$", line)

            if heading_match:
                # Save previous section if exists
                if current_section is not None:
                    current_section.content = "\n".join(current_content_lines).strip()
                    sections.append(current_section)
                elif current_content_lines:
                    # Content before first heading - create intro section
                    intro_content = "\n".join(current_content_lines).strip()
                    if intro_content:
                        sections.append(
                            DocumentSection(
                                title="Introduction",
                                content=intro_content,
                                level=0,
                            )
                        )

                # Start new section
                level = len(heading_match.group(1))
                title = heading_match.group(2).strip()
                current_section = DocumentSection(
                    title=title,
                    content="",
                    level=level,
                )
                current_content_lines = []
            else:
                current_content_lines.append(line)

        # Don't forget the last section
        if current_section is not None:
            current_section.content = "\n".join(current_content_lines).strip()
            sections.append(current_section)
        elif current_content_lines:
            # Document with no headings
            content_text = "\n".join(current_content_lines).strip()
            if content_text:
                sections.append(
                    DocumentSection(
                        title="Content",
                        content=content_text,
                        level=0,
                    )
                )

        return sections


class PDFLoader(DocumentLoader):
    """
    Loader for PDF files using pdfplumber.

    Extracts:
    - Text content from all pages
    - Page numbers for citation
    - Attempts to detect section structure from formatting
    """

    SUPPORTED_EXTENSIONS = {".pdf"}

    def supports(self, file_path: Path) -> bool:
        return file_path.suffix.lower() in self.SUPPORTED_EXTENSIONS

    def load(self, file_path: Path) -> LoadedDocument:
        logger.info(f"Loading PDF file: {file_path}")

        try:
            import pdfplumber
        except ImportError:
            logger.error("pdfplumber not installed. Install with: pip install pdfplumber")
            raise ImportError(
                "pdfplumber is required for PDF processing. "
                "Install with: pip install pdfplumber"
            )

        pages_text: list[str] = []
        all_content: list[str] = []

        with pdfplumber.open(file_path) as pdf:
            page_count = len(pdf.pages)
            logger.debug(f"PDF has {page_count} pages")

            for page_num, page in enumerate(pdf.pages, start=1):
                text = page.extract_text() or ""
                pages_text.append(text)
                all_content.append(f"[Page {page_num}]\n{text}")

        content = "\n\n".join(all_content)

        # Try to extract title from first page
        title = self._extract_title(pages_text[0] if pages_text else "", file_path)

        # Create sections from pages (simple approach for now)
        sections = self._create_page_sections(pages_text)

        metadata = {
            "title": title,
            "file_type": "pdf",
            "page_count": page_count,
            "char_count": len(content),
        }

        logger.debug(f"Loaded PDF: {title}, {page_count} pages")

        return LoadedDocument(
            content=content,
            metadata=metadata,
            sections=sections,
            raw_pages=pages_text,
        )

    def _extract_title(self, first_page: str, file_path: Path) -> str:
        """Extract title from first page or use filename."""
        if first_page:
            # Take first non-empty line as potential title
            lines = [l.strip() for l in first_page.split("\n") if l.strip()]
            if lines:
                # Use first line if it's reasonably short (likely a title)
                potential_title = lines[0]
                if len(potential_title) < 200:
                    return potential_title

        return file_path.stem.replace("_", " ").replace("-", " ").title()

    def _create_page_sections(self, pages_text: list[str]) -> list[DocumentSection]:
        """Create sections from PDF pages."""
        sections = []

        for page_num, page_text in enumerate(pages_text, start=1):
            if page_text.strip():
                sections.append(
                    DocumentSection(
                        title=f"Page {page_num}",
                        content=page_text.strip(),
                        level=1,
                        start_page=page_num,
                        end_page=page_num,
                    )
                )

        return sections


class TextLoader(DocumentLoader):
    """
    Loader for plain text (.txt) files.

    Simple approach:
    - Splits content by double newlines into paragraphs
    - Uses filename as title
    """

    SUPPORTED_EXTENSIONS = {".txt", ".text"}

    def supports(self, file_path: Path) -> bool:
        return file_path.suffix.lower() in self.SUPPORTED_EXTENSIONS

    def load(self, file_path: Path) -> LoadedDocument:
        logger.info(f"Loading text file: {file_path}")

        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()

        title = file_path.stem.replace("_", " ").replace("-", " ").title()

        # Split into paragraphs by double newlines
        sections = self._create_paragraph_sections(content)

        metadata = {
            "title": title,
            "file_type": "txt",
            "char_count": len(content),
            "paragraph_count": len(sections),
        }

        logger.debug(f"Loaded text: {title}, {len(sections)} paragraphs")

        return LoadedDocument(
            content=content,
            metadata=metadata,
            sections=sections,
        )

    def _create_paragraph_sections(self, content: str) -> list[DocumentSection]:
        """Split content into paragraph sections."""
        # Split by double newlines (paragraph breaks)
        paragraphs = re.split(r"\n\s*\n", content)
        sections = []

        for i, para in enumerate(paragraphs, start=1):
            para = para.strip()
            if para:
                # Use first few words as title
                words = para.split()[:5]
                title = " ".join(words)
                if len(title) > 50:
                    title = title[:47] + "..."

                sections.append(
                    DocumentSection(
                        title=f"Paragraph {i}: {title}",
                        content=para,
                        level=1,
                    )
                )

        return sections


class DocumentLoaderFactory:
    """
    Factory for creating appropriate document loader based on file type.

    Usage:
        factory = DocumentLoaderFactory()
        doc = factory.load(Path("document.pdf"))
    """

    def __init__(self):
        self.loaders: list[DocumentLoader] = [
            MarkdownLoader(),
            PDFLoader(),
            TextLoader(),
        ]

    def get_loader(self, file_path: Path) -> Optional[DocumentLoader]:
        """Get appropriate loader for file type."""
        for loader in self.loaders:
            if loader.supports(file_path):
                return loader
        return None

    def supports(self, file_path: Path) -> bool:
        """Check if any loader supports this file type."""
        return self.get_loader(file_path) is not None

    def load(self, file_path: Path) -> LoadedDocument:
        """Load document using appropriate loader (synchronous)."""
        loader = self.get_loader(file_path)
        if loader is None:
            raise ValueError(
                f"Unsupported file type: {file_path.suffix}. "
                f"Supported types: .md, .pdf, .txt"
            )
        return loader.load(file_path)

    async def load_async(self, file_path: Path) -> LoadedDocument:
        """
        Load document asynchronously without blocking the event loop.

        This is the preferred method for async contexts (FastAPI, etc.)
        as it runs the potentially slow document parsing in a thread pool.
        """
        loader = self.get_loader(file_path)
        if loader is None:
            raise ValueError(
                f"Unsupported file type: {file_path.suffix}. "
                f"Supported types: .md, .pdf, .txt"
            )
        return await loader.load_async(file_path)

    @property
    def supported_extensions(self) -> set[str]:
        """Get all supported file extensions."""
        extensions: set[str] = set()
        for loader in self.loaders:
            if hasattr(loader, "SUPPORTED_EXTENSIONS"):
                extensions.update(loader.SUPPORTED_EXTENSIONS)
        return extensions


# Convenience functions
def load_document(file_path: Path | str) -> LoadedDocument:
    """Load a document from file path (synchronous)."""
    if isinstance(file_path, str):
        file_path = Path(file_path)
    factory = DocumentLoaderFactory()
    return factory.load(file_path)


async def load_document_async(file_path: Path | str) -> LoadedDocument:
    """
    Load a document from file path asynchronously.

    Use this in async contexts (FastAPI endpoints, background tasks)
    to avoid blocking the event loop during file parsing.
    """
    if isinstance(file_path, str):
        file_path = Path(file_path)
    factory = DocumentLoaderFactory()
    return await factory.load_async(file_path)
