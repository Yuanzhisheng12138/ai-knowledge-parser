from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePath
from typing import ClassVar, Optional

from app.schemas.models import ParsedDocument, ParseResult


def extract_extension(filename: str) -> str:
    """返回小写扩展名（不含点）；无扩展名时返回空字符串。"""

    suffix = PurePath((filename or "").strip()).suffix.lower()
    return suffix[1:] if suffix else ""


@dataclass(frozen=True)
class ParseContext:
    """一次解析所需的输入。"""

    filename: str
    file_type: str
    data: bytes

    @property
    def size_bytes(self) -> int:
        return len(self.data)


class BaseParser:
    """解析器基类：子类实现 ``parse``，产出统一 ``ParseResult``。"""

    name: ClassVar[str] = "base"
    extensions: ClassVar[tuple[str, ...]] = ()

    def parse(self, context: ParseContext) -> ParseResult:  # pragma: no cover - 抽象接口
        raise NotImplementedError

    def build_document(
        self,
        context: ParseContext,
        *,
        page_count: Optional[int] = None,
        warnings: Optional[list[str]] = None,
        parser_name: Optional[str] = None,
    ) -> ParsedDocument:
        return ParsedDocument(
            filename=context.filename,
            file_type=context.file_type,
            page_count=page_count,
            size_bytes=context.size_bytes,
            parser=parser_name or self.name,
            warnings=list(warnings or []),
        )


class ParserRegistry:
    """按扩展名分发解析器。"""

    def __init__(self) -> None:
        self._by_extension: dict[str, BaseParser] = {}

    def register(self, parser: BaseParser) -> None:
        for extension in parser.extensions:
            self._by_extension[extension.lower().lstrip(".")] = parser

    def register_class(self, parser_class: type[BaseParser]) -> None:
        self.register(parser_class())

    def get(self, extension: str) -> Optional[BaseParser]:
        return self._by_extension.get(extension.lower().lstrip("."))

    def supports(self, extension: str) -> bool:
        return self.get(extension) is not None

    @property
    def supported_extensions(self) -> tuple[str, ...]:
        return tuple(sorted(self._by_extension))

    def build_default(self) -> ParserRegistry:
        """在当前注册表上挂载内置解析器并返回自身。"""

        from app.parsers.csv import CsvParser
        from app.parsers.docx import DocxParser
        from app.parsers.markdown import MarkdownParser
        from app.parsers.pdf import PdfParser
        from app.parsers.text import TextParser
        from app.parsers.xlsx import XlsxParser

        parsers = (
            PdfParser(),
            DocxParser(),
            XlsxParser(),
            CsvParser(),
            MarkdownParser(),
            TextParser(),
        )
        for parser in parsers:
            self.register(parser)
        return self


def build_default_registry() -> ParserRegistry:
    return ParserRegistry().build_default()
