"""
TaxSnap - 영수증 이미지 전처리 모듈
=====================================

OpenCV를 사용하여 찌그러진 영수증을 스캔한 것처럼 펴주는 알고리즘.

주요 기능:
    1. 한글 경로 지원 이미지 로딩/저장
    2. Canny Edge Detection
    3. Contour Finding & 사각형 검출
    4. Perspective Transformation (투영 변환)
    5. Adaptive Thresholding (이진화)

Author: TaxSnap Team
Version: 1.0.0
"""

# Standard library imports
from pathlib import Path
from typing import Optional, Tuple

# Third-party imports
import cv2
import numpy as np


# =============================================================================
# Image I/O (한글 경로 지원)
# =============================================================================


def load_image(image_path: str) -> Optional[np.ndarray]:
    """
    한글 경로를 지원하는 이미지 로딩 함수.

    cv2.imread는 한글 경로를 지원하지 않으므로
    np.fromfile + cv2.imdecode 조합을 사용한다.

    Args:
        image_path: 이미지 파일 경로 (한글 포함 가능)

    Returns:
        BGR 형식의 이미지 배열, 실패 시 None
    """
    try:
        image_array = np.fromfile(image_path, dtype=np.uint8)
        image = cv2.imdecode(image_array, cv2.IMREAD_COLOR)
        return image
    except Exception:
        return None


def save_image(image: np.ndarray, save_path: str) -> bool:
    """
    한글 경로를 지원하는 이미지 저장 함수.

    Args:
        image: 저장할 이미지 배열
        save_path: 저장 경로 (한글 포함 가능)

    Returns:
        저장 성공 여부
    """
    try:
        ext = Path(save_path).suffix
        result, encoded = cv2.imencode(ext, image)
        if result:
            encoded.tofile(save_path)
            return True
        return False
    except Exception:
        return False


# =============================================================================
# Edge Detection
# =============================================================================


def detect_edges(image: np.ndarray) -> np.ndarray:
    """
    Canny Edge Detection으로 외곽선을 검출한다.

    처리 단계:
        1. Grayscale 변환
        2. Gaussian Blur (5x5) - 고주파 노이즈 제거
        3. Canny Edge Detection (동적 임계값)

    Args:
        image: BGR 형식 이미지

    Returns:
        Edge가 검출된 이진 이미지
    """
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)

    # 동적 임계값: 이미지 밝기의 중앙값 기반
    median = np.median(blurred)
    lower = int(max(0, 0.7 * median))
    upper = int(min(255, 1.3 * median))
    edges = cv2.Canny(blurred, lower, upper)

    return edges


# =============================================================================
# Contour Detection
# =============================================================================


def find_receipt_contour(
    edges: np.ndarray, image_area: int
) -> Optional[np.ndarray]:
    """
    영수증(사각형) 외곽선을 찾는다.

    전체 이미지 면적의 10% 미만인 작은 영역은 무시하여
    잘못된 컨투어 선택을 방지한다.

    Args:
        edges: Edge Detection 결과 이미지
        image_area: 전체 이미지 면적 (width * height)

    Returns:
        4개의 꼭짓점 좌표 배열 (shape: 4x2), 찾지 못하면 None
    """
    contours, _ = cv2.findContours(
        edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )

    if not contours:
        return None

    # 최소 면적 조건: 전체 이미지의 10%
    min_area = image_area * 0.10
    valid_contours = [c for c in contours if cv2.contourArea(c) >= min_area]

    if not valid_contours:
        return None

    # 면적 기준 내림차순 정렬
    valid_contours = sorted(valid_contours, key=cv2.contourArea, reverse=True)

    # 상위 5개에서 사각형 찾기
    for contour in valid_contours[:5]:
        perimeter = cv2.arcLength(contour, closed=True)
        # 다각형 근사화 (epsilon: 둘레의 2%)
        approx = cv2.approxPolyDP(contour, 0.02 * perimeter, closed=True)

        if len(approx) == 4:  # 꼭짓점 4개 = 사각형
            return approx.reshape(4, 2)

    return None


# =============================================================================
# Perspective Transformation
# =============================================================================


def order_points(pts: np.ndarray) -> np.ndarray:
    """
    4개의 점을 (좌상, 우상, 우하, 좌하) 순서로 정렬한다.

    정렬 로직:
        - 좌상단: x+y 합이 최소
        - 우하단: x+y 합이 최대
        - 우상단: x-y 차이가 최소
        - 좌하단: x-y 차이가 최대

    Args:
        pts: 4개의 2D 좌표 배열 (shape: 4x2)

    Returns:
        정렬된 좌표 배열 [좌상, 우상, 우하, 좌하]
    """
    rect = np.zeros((4, 2), dtype=np.float32)

    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]  # 좌상단
    rect[2] = pts[np.argmax(s)]  # 우하단

    diff = np.diff(pts, axis=1)
    rect[1] = pts[np.argmin(diff)]  # 우상단
    rect[3] = pts[np.argmax(diff)]  # 좌하단

    return rect


def perspective_transform(image: np.ndarray, pts: np.ndarray) -> np.ndarray:
    """
    투영 변환(Perspective Transformation)으로 이미지를 정면 뷰로 변환한다.

    처리 단계:
        1. 4개의 점을 순서대로 정렬
        2. 출력 이미지 크기 계산 (가로/세로 최대 거리 기준)
        3. Homography Matrix 계산
        4. warpPerspective 적용

    Args:
        image: 원본 BGR 이미지
        pts: 영수증 4개 꼭짓점 좌표

    Returns:
        변환된 정면 뷰 이미지
    """
    rect = order_points(pts)
    (tl, tr, br, bl) = rect

    # 출력 이미지 크기 계산
    width_top = np.linalg.norm(tr - tl)
    width_bottom = np.linalg.norm(br - bl)
    max_width = int(max(width_top, width_bottom))

    height_left = np.linalg.norm(bl - tl)
    height_right = np.linalg.norm(br - tr)
    max_height = int(max(height_left, height_right))

    # 목표 좌표 (정사각형/직사각형)
    dst = np.array([
        [0, 0],
        [max_width - 1, 0],
        [max_width - 1, max_height - 1],
        [0, max_height - 1],
    ], dtype=np.float32)

    # Homography Matrix 계산 및 투영 변환
    matrix = cv2.getPerspectiveTransform(rect, dst)
    warped = cv2.warpPerspective(image, matrix, (max_width, max_height))

    return warped


# =============================================================================
# Adaptive Thresholding
# =============================================================================


def apply_adaptive_threshold(image: np.ndarray) -> np.ndarray:
    """
    Adaptive Gaussian Thresholding으로 이미지를 이진화한다.

    그림자를 제거하고 글자를 선명한 흑백으로 변환한다.

    Args:
        image: BGR 또는 Grayscale 이미지

    Returns:
        이진화된 이미지
    """
    if len(image.shape) == 3:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    else:
        gray = image.copy()

    binary = cv2.adaptiveThreshold(
        gray,
        maxValue=255,
        adaptiveMethod=cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        thresholdType=cv2.THRESH_BINARY,
        blockSize=11,
        C=2,
    )

    return binary


# =============================================================================
# Main Preprocessing Pipeline
# =============================================================================


def preprocess_receipt(
    image_path: str, apply_threshold: bool = True
) -> Tuple[Optional[np.ndarray], Optional[np.ndarray]]:
    """
    영수증 이미지 전처리 메인 함수.

    파이프라인:
        1. 이미지 로딩 (한글 경로 지원)
        2. Edge Detection
        3. 영수증 외곽선 찾기 (면적 10% 이상만)
        4. Perspective Transform (투영 변환)
        5. 크기 검증 (500px 미만 시 원본 사용)
        6. Adaptive Thresholding (선택)

    Args:
        image_path: 영수증 이미지 경로
        apply_threshold: 이진화 적용 여부

    Returns:
        (Tesseract용 전처리 이미지, 이진화 이미지) 튜플
        항상 유효한 이미지 반환 (보정 실패 시 원본)
    """
    MIN_SIZE = 500  # 최소 보정 이미지 크기

    # 1. 이미지 로딩
    image = load_image(image_path)
    if image is None:
        return None, None

    original_h, original_w = image.shape[:2]
    image_area = original_w * original_h

    # 2. Edge Detection
    edges = detect_edges(image)

    # 3. 영수증 외곽선 찾기
    contour = find_receipt_contour(edges, image_area)

    if contour is None:
        # 외곽선 못 찾음 → 원본 반환
        if apply_threshold:
            binary = apply_adaptive_threshold(image)
            return image, binary
        return image, None

    # 4. Perspective Transform
    warped = perspective_transform(image, contour)
    warped_h, warped_w = warped.shape[:2]

    # 5. 안전장치: 보정 이미지가 500px 미만이면 원본 사용
    if warped_w < MIN_SIZE or warped_h < MIN_SIZE:
        if apply_threshold:
            binary = apply_adaptive_threshold(image)
            return image, binary
        return image, None

    # 6. Adaptive Thresholding
    if apply_threshold:
        binary = apply_adaptive_threshold(warped)
        return warped, binary

    return warped, None


# =============================================================================
# Entry Point (for testing)
# =============================================================================

if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("사용법: python preprocessing.py <이미지_경로>")
        sys.exit(1)

    input_path = sys.argv[1]
    warped, binary = preprocess_receipt(input_path, apply_threshold=True)

    if warped is not None:
        output_dir = Path(input_path).parent
        base_name = Path(input_path).stem

        save_image(warped, str(output_dir / f"{base_name}_warped.jpg"))
        if binary is not None:
            save_image(binary, str(output_dir / f"{base_name}_binary.jpg"))

        print("전처리 완료!")
