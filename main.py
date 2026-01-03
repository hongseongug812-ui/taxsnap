"""
TaxSnap - FastAPI 세금 계산 웹 애플리케이션
==========================================

영수증 OCR 스캔 기반 간편 세금 계산 서비스의 메인 서버 모듈.

Endpoints:
    GET /                  : 메인 페이지 렌더링
    GET /favicon.ico       : 파비콘 (204 No Content)
    POST /calculate        : 세금 계산 또는 영수증 OCR API
    GET /download/{name}   : 엑셀 파일 다운로드
    GET /health            : 헬스 체크

Author: TaxSnap Team
Version: 1.0.0
"""

# Standard library imports
import os
import shutil
import uuid
from pathlib import Path
from typing import Optional

# Third-party imports
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

# Local module imports
from ocr_service import extract_receipt_data
from preprocessing import preprocess_receipt
from tax_calculator import (
    calculate_tax_metrics,
    create_receipt_report_file,
    create_tax_report_file,
    format_currency,
)

# =============================================================================
# Configuration
# =============================================================================

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
DOWNLOAD_DIR = BASE_DIR / "downloads"
REQUIRED_DIRS = ["static", "templates", "uploads", "downloads"]

# 필수 디렉토리 자동 생성
for dir_name in REQUIRED_DIRS:
    dir_path = BASE_DIR / dir_name
    dir_path.mkdir(parents=True, exist_ok=True)

# =============================================================================
# FastAPI Application
# =============================================================================

app = FastAPI(
    title="TaxSnap",
    description="영수증 스캔 기반 간편 세금 계산 서비스",
    version="1.0.0",
)

# Static files & Templates
static_dir = BASE_DIR / "static"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


# =============================================================================
# Helper Functions
# =============================================================================


def save_upload_file(upload_file: UploadFile) -> str:
    """
    업로드된 파일을 임시 저장한다.

    Args:
        upload_file: FastAPI UploadFile 객체

    Returns:
        저장된 파일의 절대 경로 문자열
    """
    file_ext = Path(upload_file.filename).suffix or ".jpg"
    unique_filename = f"{uuid.uuid4()}{file_ext}"
    file_path = UPLOAD_DIR / unique_filename

    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(upload_file.file, buffer)

    return str(file_path)


def cleanup_temp_file(file_path: str) -> None:
    """
    임시 파일을 안전하게 삭제한다.

    Args:
        file_path: 삭제할 파일 경로
    """
    try:
        if os.path.exists(file_path):
            os.remove(file_path)
    except OSError as e:
        print(f"[WARNING] 임시 파일 삭제 실패: {e}")


def process_receipt_image(image_path: str) -> tuple[str, dict]:
    """
    영수증 이미지를 전처리하고 OCR을 수행한다.

    Args:
        image_path: 원본 이미지 경로

    Returns:
        (OCR 대상 이미지 경로, OCR 추출 데이터) 튜플
    """
    try:
        warped, _ = preprocess_receipt(image_path, apply_threshold=True)
        if warped is not None:
            from preprocessing import save_image
            preprocessed_path = image_path.replace(".", "_processed.")
            save_image(warped, preprocessed_path)
            ocr_target = preprocessed_path
        else:
            ocr_target = image_path
    except Exception:
        ocr_target = image_path

    ocr_data = extract_receipt_data(ocr_target)
    return ocr_target, ocr_data


# =============================================================================
# Routes
# =============================================================================


@app.get("/favicon.ico")
async def favicon() -> Response:
    """파비콘 요청에 204 No Content를 반환한다."""
    return Response(status_code=204)


@app.get("/", response_class=HTMLResponse)
async def home(request: Request) -> HTMLResponse:
    """
    메인 페이지를 렌더링한다.

    Args:
        request: FastAPI Request 객체

    Returns:
        렌더링된 HTML 페이지
    """
    return templates.TemplateResponse("index.html", {"request": request})


@app.post("/calculate")
async def calculate_tax(
    request: Request,
    revenue: Optional[int] = Form(None),
    manual_expense: int = Form(0),
    receipt: Optional[UploadFile] = File(None),
) -> JSONResponse:
    """
    세금 계산 또는 영수증 OCR을 수행한다.

    두 가지 모드를 지원한다:
    1. receipt_only: 영수증만 업로드 (revenue 없음) → OCR 데이터만 반환
    2. tax_calculation: revenue 있음 → 세금 계산 수행

    Args:
        request: FastAPI Request 객체
        revenue: 총 매출액 (선택)
        manual_expense: 수동 입력 비용 (기본값 0)
        receipt: 영수증 이미지 파일 (선택)

    Returns:
        계산 결과 또는 OCR 데이터가 담긴 JSON 응답
    """
    expense = 0
    ocr_data = None
    temp_file_path = None

    try:
        # Case A: 영수증 모드 (revenue 없이 파일만 업로드)
        if revenue is None and receipt and receipt.filename:
            temp_file_path = save_upload_file(receipt)
            _, ocr_data = process_receipt_image(temp_file_path)

            receipt_filename = create_receipt_report_file(ocr_data)

            return JSONResponse(content={
                "success": True,
                "mode": "receipt_only",
                "data": {
                    "expense": ocr_data.get("total", 0) if ocr_data else 0,
                    "expense_formatted": format_currency(
                        ocr_data.get("total", 0) if ocr_data else 0
                    ),
                },
                "ocr": {
                    "vendor": ocr_data.get("vendor", "-") if ocr_data else "-",
                    "date": ocr_data.get("date", "-") if ocr_data else "-",
                    "is_mock": ocr_data.get("is_mock", False) if ocr_data else False,
                } if ocr_data else None,
                "download_url": f"/download/{receipt_filename}" if receipt_filename else None,
            })

        # Case B: 세금 계산 모드 (revenue 있음)
        if revenue is not None:
            if receipt and receipt.filename:
                temp_file_path = save_upload_file(receipt)
                _, ocr_data = process_receipt_image(temp_file_path)
                if ocr_data and "total" in ocr_data:
                    expense = ocr_data["total"]
            else:
                expense = manual_expense

            tax_data = calculate_tax_metrics(revenue, expense)
            filename = create_tax_report_file(tax_data)

            return JSONResponse(content={
                "success": True,
                "mode": "tax_calculation",
                "data": {
                    "revenue": tax_data["revenue"],
                    "revenue_formatted": format_currency(tax_data["revenue"]),
                    "expense": tax_data["expense"],
                    "expense_formatted": format_currency(tax_data["expense"]),
                    "net_profit": tax_data["net_profit"],
                    "net_profit_formatted": format_currency(tax_data["net_profit"]),
                    "vat": tax_data["vat"],
                    "vat_formatted": format_currency(tax_data["vat"]),
                    "income_tax": tax_data["income_tax"],
                    "income_tax_formatted": format_currency(tax_data["income_tax"]),
                    "total_tax": tax_data["total_tax"],
                    "total_tax_formatted": format_currency(tax_data["total_tax"]),
                },
                "download_url": f"/download/{filename}" if filename else None,
                "ocr": {
                    "vendor": ocr_data.get("vendor", "-") if ocr_data else "-",
                    "date": ocr_data.get("date", "-") if ocr_data else "-",
                    "is_mock": ocr_data.get("is_mock", False) if ocr_data else False,
                } if ocr_data else None,
            })

        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "매출 또는 영수증을 입력해주세요."},
        )

    except Exception as e:
        print(f"[ERROR] 세금 계산 실패: {e}")
        return JSONResponse(
            status_code=500,
            content={"success": False, "error": str(e)},
        )

    finally:
        if temp_file_path:
            cleanup_temp_file(temp_file_path)


@app.get("/download/{filename}")
async def download_file(filename: str) -> FileResponse:
    """
    생성된 엑셀 파일을 다운로드한다.

    Args:
        filename: 다운로드할 파일명

    Returns:
        엑셀 파일 첨부 응답

    Raises:
        HTTPException: 잘못된 파일명 또는 파일 없음
    """
    # 보안: 경로 조작 방지
    if ".." in filename or "/" in filename or "\\" in filename:
        raise HTTPException(status_code=400, detail="잘못된 파일명입니다.")

    file_path = DOWNLOAD_DIR / filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="파일을 찾을 수 없습니다.")

    return FileResponse(
        path=str(file_path),
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@app.get("/health")
async def health_check() -> dict:
    """
    서버 상태를 확인한다.

    Returns:
        서버 상태 정보
    """
    return {"status": "healthy", "service": "TaxSnap"}


# =============================================================================
# Entry Point
# =============================================================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
