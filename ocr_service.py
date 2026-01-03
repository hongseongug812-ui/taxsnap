"""
TaxSnap - OCR 서비스 모듈 (Ubuntu EC2 최적화)
=============================================

Tesseract OCR을 사용한 영수증 텍스트 추출 및 파싱 모듈.

주요 기능:
    1. Tesseract OCR 연동 (Ubuntu 경로 지정)
    2. 이미지 전처리 (Grayscale + AutoContrast)
    3. 브랜드 키워드 기반 상호명 파싱
    4. 라인별 금액 추출
    5. Mock 데이터 fallback

Author: TaxSnap Team
Version: 1.0.0
"""

# Standard library imports
import os
import re
from datetime import datetime
from typing import Any, Dict, Optional

# Third-party imports (Tesseract OCR)
try:
    import pytesseract
    from PIL import Image, ImageOps

    # Ubuntu EC2 Tesseract 경로 (apt install 기본 위치)
    pytesseract.pytesseract.tesseract_cmd = "/usr/bin/tesseract"
    TESSERACT_AVAILABLE = True
except ImportError:
    TESSERACT_AVAILABLE = False

# =============================================================================
# Constants
# =============================================================================

# 브랜드 키워드 (상호명 우선 검색용)
BRAND_KEYWORDS = [
    "CU", "GS25", "세븐일레븐", "이마트", "홈플러스", "스타벅스", "다이소",
    "파리바게뜨", "이디야", "투썸플레이스", "배스킨라빈스", "던킨", "맥도날드",
    "KFC", "버거킹", "롯데리아", "올리브영", "롯데마트", "코스트코", "COSTCO",
]

# 상호명에서 제외할 헤더 단어
IGNORE_HEADER_WORDS = [
    "영수증", "RECEIPT", "CREDIT CARD", "매출전표", "전표",
    "TAX INVOICE", "INVOICE", "세금계산서",
]

# 금액 추출 키워드
AMOUNT_KEYWORDS = ["합계", "총액", "총", "결제", "Total", "TOTAL", "청구", "카드", "받을"]


# =============================================================================
# Mock Data
# =============================================================================


def get_mock_data() -> Dict[str, Any]:
    """
    Mock 데이터를 반환한다. (Tesseract 미설치 시 테스트용)

    Returns:
        테스트용 영수증 데이터 딕셔너리
    """
    return {
        "date": "2024-01-05",
        "total": 15000,
        "vendor": "스타벅스 (테스트)",
        "is_mock": True,
    }


# =============================================================================
# Image Preprocessing
# =============================================================================


def preprocess_image(image: Image.Image) -> Image.Image:
    """
    OCR 인식률 향상을 위해 이미지를 전처리한다.

    이진화 없이 Grayscale + AutoContrast만 적용하여
    글자가 지워지는 것을 방지한다.

    Args:
        image: PIL Image 객체

    Returns:
        전처리된 Grayscale 이미지
    """
    # Grayscale 변환
    gray_image = ImageOps.grayscale(image)

    # AutoContrast로 대비 강화 (cutoff=1%로 극단값 제거)
    enhanced_image = ImageOps.autocontrast(gray_image, cutoff=1)

    # 디버깅용 이미지 저장 (선택적)
    try:
        debug_path = os.path.join(
            os.path.dirname(__file__), "processed_last_attempt.jpg"
        )
        enhanced_image.save(debug_path, quality=95)
    except OSError:
        pass  # 저장 실패 무시

    return enhanced_image


# =============================================================================
# Text Parsing Functions
# =============================================================================


def parse_date(text: str) -> Optional[str]:
    """
    텍스트에서 날짜를 추출한다.

    YYYY-MM-DD, YYYY/MM/DD, YYYY.MM.DD 형식을 인식하며,
    '2026-01-04(일)' 같은 노이즈도 정제한다.

    Args:
        text: OCR로 추출된 원본 텍스트

    Returns:
        YYYY-MM-DD 형식 날짜 문자열, 없으면 None
    """
    # 4자리 연도 패턴
    patterns = [
        r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})",
        r"(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일",
    ]

    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            year, month, day = match.group(1), match.group(2), match.group(3)
            month, day = month.zfill(2), day.zfill(2)

            # 날짜 유효성 검사
            try:
                m, d = int(month), int(day)
                if 1 <= m <= 12 and 1 <= d <= 31:
                    return f"{year}-{month}-{day}"
            except ValueError:
                continue

    # 2자리 연도 패턴 (24-01-04 등)
    match = re.search(r"(\d{2})[-/.](\d{1,2})[-/.](\d{1,2})", text)
    if match:
        year = match.group(1)
        year = "20" + year if int(year) < 50 else "19" + year
        month, day = match.group(2).zfill(2), match.group(3).zfill(2)
        try:
            m, d = int(month), int(day)
            if 1 <= m <= 12 and 1 <= d <= 31:
                return f"{year}-{month}-{day}"
        except ValueError:
            pass

    return None


def parse_total(text: str) -> Optional[int]:
    """
    텍스트에서 결제 금액을 추출한다.

    전략:
        1. '합계', '결제' 등 키워드가 포함된 라인의 마지막 숫자 추출
        2. 키워드 없으면 전체에서 최대값 선택

    Args:
        text: OCR로 추출된 원본 텍스트

    Returns:
        추출된 금액 (정수), 없으면 None
    """
    lines = text.split("\n")

    # 1단계: 키워드 라인에서 마지막 숫자 추출
    for line in lines:
        line_upper = line.upper()
        if any(kw.upper() in line_upper for kw in AMOUNT_KEYWORDS):
            # 라인에서 모든 숫자 추출 (콤마 포함)
            numbers = re.findall(r"[\d,]+", line)
            if numbers:
                # 마지막 숫자 선택 ('수량 2 가격 3900' → 3900)
                clean_num = numbers[-1].replace(",", "")
                try:
                    amount = int(clean_num)
                    if amount >= 100:  # 최소 100원
                        return amount
                except ValueError:
                    continue

    # 2단계: Fallback - 전체에서 최대값
    all_numbers = re.findall(r"[\d,]{3,}", text)
    if all_numbers:
        amounts = []
        for num in all_numbers:
            try:
                clean = int(num.replace(",", ""))
                if 100 <= clean <= 10_000_000:  # 100원 ~ 1000만원
                    amounts.append(clean)
            except ValueError:
                continue
        if amounts:
            return max(amounts)

    return None


def is_noise_line(line: str) -> bool:
    """
    노이즈 라인인지 판별한다. (특수문자 50% 이상)

    Args:
        line: 검사할 텍스트 라인

    Returns:
        노이즈 여부
    """
    if not line:
        return True
    special_chars = sum(1 for c in line if c in "()[]|~!@#$%^&*=+<>?;:'\"")
    return (special_chars / len(line)) >= 0.5


def parse_vendor(text: str) -> Optional[str]:
    """
    텍스트에서 상호명을 추출한다.

    전략:
        1. 브랜드 키워드(CU, 스타벅스 등)가 있으면 즉시 반환
        2. 없으면 노이즈/헤더 라인을 건너뛰고 유효한 첫 라인 반환

    Args:
        text: OCR로 추출된 원본 텍스트

    Returns:
        추출된 상호명, 없으면 None
    """
    lines = text.strip().split("\n")

    # 1단계: 브랜드 키워드 우선 검색
    for line in lines:
        cleaned_upper = line.strip().upper()
        for brand in BRAND_KEYWORDS:
            if brand.upper() in cleaned_upper:
                return brand

    # 2단계: 유효한 첫 번째 라인 추출
    for line in lines:
        cleaned = line.strip()

        if not cleaned or len(cleaned) < 2:
            continue
        if is_noise_line(cleaned):
            continue
        if re.match(r"^\d{2,4}[-/.]", cleaned):
            continue  # 날짜로 시작
        if re.match(r"^[\d\-\(\)\s]+$", cleaned):
            continue  # 전화번호
        if any(hw.upper() in cleaned.upper() for hw in IGNORE_HEADER_WORDS):
            continue
        if re.match(r"^[\=\-\*\#\s]+$", cleaned):
            continue  # 구분선

        return cleaned

    return None


# =============================================================================
# Main OCR Function
# =============================================================================


def extract_text_from_image(image_path: str) -> str:
    """
    Tesseract OCR로 이미지에서 텍스트를 추출한다.

    Args:
        image_path: 이미지 파일 경로

    Returns:
        추출된 텍스트 문자열
    """
    image = Image.open(image_path)
    preprocessed = preprocess_image(image)

    # PSM 6: 단일 텍스트 블록으로 가정 (영수증에 최적)
    text = pytesseract.image_to_string(
        preprocessed,
        lang="kor+eng",
        config="--psm 6 --oem 3",
    )
    return text


def extract_receipt_data(image_path: str) -> Dict[str, Any]:
    """
    영수증 이미지에서 데이터를 추출한다. (메인 함수)

    Tesseract로 OCR을 수행하고, 정규표현식으로 날짜/금액/상호명을 파싱한다.
    Tesseract 미설치 또는 오류 시 Mock 데이터를 반환한다.

    Args:
        image_path: 영수증 이미지 파일 경로

    Returns:
        추출된 데이터 딕셔너리:
            - date: 날짜 (YYYY-MM-DD)
            - total: 금액 (int)
            - vendor: 상호명
            - raw_text: 원본 텍스트 (성공 시)
            - is_mock: Mock 데이터 여부
    """
    if not TESSERACT_AVAILABLE:
        return get_mock_data()

    try:
        raw_text = extract_text_from_image(image_path)

        if not raw_text or len(raw_text.strip()) < 5:
            print("[WARNING] 빈 텍스트 감지. Mock 데이터 반환.")
            return get_mock_data()

        date = parse_date(raw_text)
        total = parse_total(raw_text)
        vendor = parse_vendor(raw_text)

        return {
            "date": date or datetime.now().strftime("%Y-%m-%d"),
            "total": total or 0,
            "vendor": vendor or "알 수 없음",
            "raw_text": raw_text,
            "is_mock": False,
        }

    except pytesseract.TesseractNotFoundError:
        print("[ERROR] Tesseract 미설치. Mock 데이터 반환.")
        return get_mock_data()

    except Exception as e:
        print(f"[ERROR] OCR 처리 실패: {e}")
        return get_mock_data()


# =============================================================================
# Entry Point (for testing)
# =============================================================================

if __name__ == "__main__":
    import json
    import sys

    print("=" * 60)
    print("TaxSnap OCR Service (Ubuntu EC2 Optimized)")
    print("=" * 60)

    if len(sys.argv) < 2:
        print("\n사용법: python ocr_service.py <이미지_경로>")
        result = get_mock_data()
    else:
        result = extract_receipt_data(sys.argv[1])

    print(json.dumps(result, ensure_ascii=False, indent=2))
