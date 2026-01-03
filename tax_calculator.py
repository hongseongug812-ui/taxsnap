"""
TaxSnap - 세금 계산 모듈
========================

한국 세법(2024년 기준)에 따른 예상 세금 계산 및 엑셀 리포트 생성.

주요 기능:
    1. 부가가치세(VAT) 계산 - 10%
    2. 종합소득세 계산 - 누진세율 적용
    3. 세금 계산서 엑셀 생성
    4. 영수증 정리 엑셀 생성

Author: TaxSnap Team
Version: 1.0.0
"""

# Standard library imports
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

# Third-party imports
try:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    OPENPYXL_AVAILABLE = True
except ImportError:
    OPENPYXL_AVAILABLE = False


# =============================================================================
# Tax Constants (2024년 기준)
# =============================================================================

# 부가가치세율
VAT_RATE = 0.10

# 종합소득세 누진세율 구간 (상한액, 세율, 누진공제액)
INCOME_TAX_BRACKETS = [
    (14_000_000, 0.06, 0),           # 1,400만원 이하: 6%
    (50_000_000, 0.15, 1_260_000),   # 5,000만원 이하: 15%
    (88_000_000, 0.24, 5_760_000),   # 8,800만원 이하: 24%
    (float("inf"), 0.35, 14_900_000), # 8,800만원 초과: 35%
]


# =============================================================================
# Tax Calculation Functions
# =============================================================================


def calculate_vat(revenue: int, expense: int) -> int:
    """
    부가가치세를 계산한다.

    계산식: (매출 × 10%) - (매입 × 10%)

    Args:
        revenue: 총 매출액
        expense: 총 매입(지출)액

    Returns:
        부가가치세 (음수인 경우 0 반환)
    """
    vat = int(revenue * VAT_RATE - expense * VAT_RATE)
    return max(0, vat)


def calculate_income_tax(net_profit: int) -> int:
    """
    종합소득세를 누진세율로 계산한다.

    2024년 기준 세율:
        - 1,400만원 이하: 6%
        - 5,000만원 이하: 15% (누진공제 126만원)
        - 8,800만원 이하: 24% (누진공제 576만원)
        - 8,800만원 초과: 35% (누진공제 1,490만원)

    Args:
        net_profit: 순이익 (매출 - 지출)

    Returns:
        종합소득세
    """
    if net_profit <= 0:
        return 0

    for upper_limit, rate, deduction in INCOME_TAX_BRACKETS:
        if net_profit <= upper_limit:
            return max(0, int(net_profit * rate - deduction))

    # 최고 구간 적용
    _, rate, deduction = INCOME_TAX_BRACKETS[-1]
    return max(0, int(net_profit * rate - deduction))


def calculate_tax_metrics(revenue: int, expense: int) -> Dict[str, Any]:
    """
    세금 관련 지표를 계산한다. (순수 계산 로직만)

    Args:
        revenue: 총 매출액
        expense: 총 지출액

    Returns:
        세금 지표 딕셔너리:
            - revenue: 매출
            - expense: 지출
            - net_profit: 순이익
            - vat: 부가가치세
            - income_tax: 종합소득세
            - total_tax: 총 예상 세금
    """
    net_profit = revenue - expense
    vat = calculate_vat(revenue, expense)
    income_tax = calculate_income_tax(net_profit)
    total_tax = vat + income_tax

    return {
        "revenue": revenue,
        "expense": expense,
        "net_profit": net_profit,
        "vat": vat,
        "income_tax": income_tax,
        "total_tax": total_tax,
    }


# =============================================================================
# Utility Functions
# =============================================================================


def format_currency(amount: int) -> str:
    """
    금액을 원화 형식으로 포맷팅한다.

    Args:
        amount: 금액 (정수)

    Returns:
        포맷팅된 문자열 (예: "₩1,234,567")
    """
    return f"₩{amount:,}"


def _get_downloads_dir() -> Path:
    """다운로드 디렉토리 경로를 반환한다."""
    downloads_dir = Path(__file__).parent / "downloads"
    downloads_dir.mkdir(exist_ok=True)
    return downloads_dir


def _get_excel_styles() -> Dict[str, Any]:
    """엑셀 스타일 객체를 반환한다."""
    return {
        "header_font": Font(name="맑은 고딕", size=12, bold=True, color="FFFFFF"),
        "header_fill": PatternFill(
            start_color="4169E1", end_color="4169E1", fill_type="solid"
        ),
        "content_font": Font(name="맑은 고딕", size=11),
        "total_font": Font(name="맑은 고딕", size=12, bold=True, color="1E3A8A"),
        "total_fill": PatternFill(
            start_color="FEF3C7", end_color="FEF3C7", fill_type="solid"
        ),
        "border": Border(
            left=Side(style="thin"),
            right=Side(style="thin"),
            top=Side(style="thin"),
            bottom=Side(style="thin"),
        ),
    }


# =============================================================================
# Excel Report Generation
# =============================================================================


def create_tax_report_file(tax_data: Dict[str, Any]) -> Optional[str]:
    """
    세금 계산 결과를 엑셀 파일로 저장한다.

    생성되는 엑셀 파일 구조:
        - A열: 항목명 (총 매출, 총 지출, 순이익, ...)
        - B열: 금액 (₩ 포맷)

    Args:
        tax_data: calculate_tax_metrics()의 반환값

    Returns:
        저장된 파일명, 실패 시 None
    """
    if not OPENPYXL_AVAILABLE:
        return None

    try:
        downloads_dir = _get_downloads_dir()
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"tax_report_{timestamp}.xlsx"
        filepath = downloads_dir / filename

        wb = Workbook()
        ws = wb.active
        ws.title = "세금 계산서"

        styles = _get_excel_styles()

        # 컬럼 너비 설정
        ws.column_dimensions["A"].width = 20
        ws.column_dimensions["B"].width = 20

        # 헤더
        headers = ["항목", "금액"]
        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = styles["header_font"]
            cell.fill = styles["header_fill"]
            cell.border = styles["border"]
            cell.alignment = Alignment(horizontal="center", vertical="center")

        # 데이터 행
        rows = [
            ("총 매출", tax_data["revenue"]),
            ("총 지출", tax_data["expense"]),
            ("순이익", tax_data["net_profit"]),
            ("부가가치세 (VAT)", tax_data["vat"]),
            ("종합소득세", tax_data["income_tax"]),
            ("총 예상 세금", tax_data["total_tax"]),
        ]

        for i, (label, value) in enumerate(rows, start=2):
            ws.cell(row=i, column=1, value=label).font = styles["content_font"]
            ws.cell(row=i, column=2, value=format_currency(value)).font = styles[
                "content_font"
            ]
            ws.cell(row=i, column=1).border = styles["border"]
            ws.cell(row=i, column=2).border = styles["border"]
            ws.cell(row=i, column=2).alignment = Alignment(horizontal="right")

            # 총 예상 세금 행 강조
            if "총 예상 세금" in label:
                ws.cell(row=i, column=1).font = styles["total_font"]
                ws.cell(row=i, column=1).fill = styles["total_fill"]
                ws.cell(row=i, column=2).font = styles["total_font"]
                ws.cell(row=i, column=2).fill = styles["total_fill"]

        # 안내 문구
        ws.cell(row=8, column=1, value="※ 본 계산은 추정치입니다.")
        ws.cell(row=8, column=1).font = Font(
            name="맑은 고딕", size=9, italic=True, color="999999"
        )
        ws.merge_cells("A8:B8")

        wb.save(str(filepath))
        return filename

    except Exception:
        return None


def create_receipt_report_file(ocr_data: Optional[Dict[str, Any]]) -> Optional[str]:
    """
    영수증 정리 엑셀 파일을 생성한다.

    생성되는 엑셀 파일 구조:
        - A열: 날짜
        - B열: 상호명
        - C열: 금액
        - D열: 비고

    Args:
        ocr_data: OCR 추출 데이터 (date, vendor, total)

    Returns:
        저장된 파일명, 실패 시 None
    """
    if not OPENPYXL_AVAILABLE:
        return None

    try:
        downloads_dir = _get_downloads_dir()
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"receipt_{timestamp}.xlsx"
        filepath = downloads_dir / filename

        wb = Workbook()
        ws = wb.active
        ws.title = "영수증 정리"

        # 스타일
        header_font = Font(name="맑은 고딕", size=11, bold=True, color="FFFFFF")
        header_fill = PatternFill(
            start_color="10B981", end_color="10B981", fill_type="solid"
        )
        content_font = Font(name="맑은 고딕", size=11)
        border = Border(
            left=Side(style="thin"),
            right=Side(style="thin"),
            top=Side(style="thin"),
            bottom=Side(style="thin"),
        )

        # 컬럼 너비
        ws.column_dimensions["A"].width = 15
        ws.column_dimensions["B"].width = 25
        ws.column_dimensions["C"].width = 18
        ws.column_dimensions["D"].width = 20

        # 헤더
        headers = ["날짜", "상호명", "금액", "비고"]
        for col, header in enumerate(headers, start=1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.border = border
            cell.alignment = Alignment(horizontal="center", vertical="center")

        # 데이터 행
        date_val = ocr_data.get("date", "-") if ocr_data else "-"
        vendor_val = ocr_data.get("vendor", "-") if ocr_data else "-"
        amount_val = ocr_data.get("total", 0) if ocr_data else 0
        is_mock = ocr_data.get("is_mock", False) if ocr_data else False

        ws.cell(row=2, column=1, value=date_val)
        ws.cell(row=2, column=2, value=vendor_val)
        ws.cell(row=2, column=3, value=format_currency(amount_val) if amount_val else "₩0")
        ws.cell(row=2, column=4, value="테스트 데이터" if is_mock else "")

        for col in range(1, 5):
            cell = ws.cell(row=2, column=col)
            cell.font = content_font
            cell.border = border
            if col == 3:
                cell.alignment = Alignment(horizontal="right", vertical="center")
            else:
                cell.alignment = Alignment(vertical="center")

        # 안내 문구
        ws.cell(
            row=4, column=1, value="※ OCR로 추출된 영수증 데이터입니다."
        )
        ws.cell(row=4, column=1).font = Font(
            name="맑은 고딕", size=9, italic=True, color="999999"
        )
        ws.merge_cells("A4:D4")

        wb.save(str(filepath))
        return filename

    except Exception:
        return None


# =============================================================================
# Entry Point (for testing)
# =============================================================================

if __name__ == "__main__":
    print("=" * 50)
    print("TaxSnap Tax Calculator Test")
    print("=" * 50)

    # 세금 계산 테스트
    result = calculate_tax_metrics(50_000_000, 20_000_000)
    print(f"\n[세금 계산]")
    print(f"  매출: {format_currency(result['revenue'])}")
    print(f"  지출: {format_currency(result['expense'])}")
    print(f"  순이익: {format_currency(result['net_profit'])}")
    print(f"  VAT: {format_currency(result['vat'])}")
    print(f"  소득세: {format_currency(result['income_tax'])}")
    print(f"  총 세금: {format_currency(result['total_tax'])}")

    # 엑셀 생성 테스트
    filename = create_tax_report_file(result)
    if filename:
        print(f"\n[엑셀] downloads/{filename}")
